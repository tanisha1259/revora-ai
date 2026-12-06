"""Safely verify tenancy RLS against a development Supabase database.

This script never runs migrations and never commits data. It seeds isolated
test rows in a single transaction, exercises the RLS policies as different
users, and rolls the transaction back.

Required environment variables:
    REVORA_VERIFY_DATABASE_URL  Privileged migration URL for the development DB.
    REVORA_VERIFY_ENVIRONMENT   development or test.
    REVORA_VERIFY_CONFIRM       Must be 1.
    REVORA_VERIFY_PROJECT_REF   Required for remote Supabase pooler hosts.

Optional:
    REVORA_VERIFY_RUNTIME_URL   Runtime URL for least-privilege verification.

Existing Auth user mode:
    Pass ``--auth-user-a UUID --auth-user-b UUID`` (or set
    ``REVORA_VERIFY_AUTH_USER_A``/``REVORA_VERIFY_AUTH_USER_B``) to use two
    disposable Supabase Auth users created manually in the dashboard. In this
    mode the script never inserts into ``auth.users``; it validates both users,
    their distinctness, and that neither has an application profile or
    membership before seeding temporary rows.

Run from apps/api:
    ./.venv/Scripts/python.exe scripts/verify_tenant_isolation.py
    ./.venv/Scripts/python.exe scripts/verify_tenant_isolation.py \\
        --auth-user-a <uuid> --auth-user-b <uuid>

The script temporarily grants the verifier a transaction-scoped SET option on
``revora_app`` so it can exercise the policies. The grant and all test rows are
rolled back.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import normalize_database_url  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
APP_ROLE = "revora_app"
RUNTIME_ROLE = "revora_runtime"


class VerificationStageError(RuntimeError):
    """A privileged verification stage failed with a sanitized diagnostic."""

    def __init__(
        self,
        stage: str,
        sqlstate: str | None,
        classification: str | None = None,
    ) -> None:
        super().__init__(stage)
        self.stage = stage
        self.sqlstate = sqlstate
        self.classification = classification


@dataclass(frozen=True)
class Target:
    url: str
    host: str
    database: str


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Safely verify tenancy RLS against a development database."
    )
    parser.add_argument(
        "--auth-user-a",
        metavar="UUID",
        help="Existing disposable Supabase Auth user UUID (requires --auth-user-b).",
    )
    parser.add_argument(
        "--auth-user-b",
        metavar="UUID",
        help="Second existing disposable Supabase Auth user UUID (requires --auth-user-a).",
    )
    return parser.parse_args(argv)


def _parse_uuid(value: str, option: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError, TypeError) as exc:
        raise SystemExit(f"Refusing to run: {option} must be a valid UUID.") from exc


def resolve_auth_users(args: argparse.Namespace) -> tuple[uuid.UUID, uuid.UUID] | None:
    if args.auth_user_a is not None or args.auth_user_b is not None:
        raw_a, raw_b = args.auth_user_a, args.auth_user_b
    else:
        raw_a = os.environ.get("REVORA_VERIFY_AUTH_USER_A")
        raw_b = os.environ.get("REVORA_VERIFY_AUTH_USER_B")
    if raw_a is None and raw_b is None:
        return None
    if raw_a is None or raw_b is None:
        raise SystemExit(
            "Refusing to run: provide both --auth-user-a/--auth-user-b "
            "or both REVORA_VERIFY_AUTH_USER_A/REVORA_VERIFY_AUTH_USER_B."
        )
    auth_user_a = _parse_uuid(raw_a, "--auth-user-a")
    auth_user_b = _parse_uuid(raw_b, "--auth-user-b")
    if auth_user_a == auth_user_b:
        raise SystemExit("Refusing to run: --auth-user-a and --auth-user-b must be distinct.")
    return auth_user_a, auth_user_b


def validate_target(
    url: str,
    *,
    environment: str,
    confirm: str | None,
    project_ref: str | None,
) -> Target:
    """Reject production or ambiguous targets before opening a connection."""

    if environment not in {"development", "test"}:
        raise SystemExit("Refusing to run: REVORA_VERIFY_ENVIRONMENT must be development or test.")
    if confirm != "1":
        raise SystemExit("Refusing to run: set REVORA_VERIFY_CONFIRM=1 after reviewing the target.")

    try:
        normalized = normalize_database_url(url)
    except ValueError as exc:
        raise SystemExit(f"Refusing to run: {exc}") from exc

    parsed = make_url(normalized)
    if parsed.get_backend_name() != "postgresql":
        raise SystemExit("Refusing to run: the verification URL must be PostgreSQL.")

    host = parsed.host or ""
    if host not in LOCAL_HOSTS:
        if "pooler.supabase.com" not in host:
            raise SystemExit("Refusing to run: remote targets must use a Supabase pooler host.")
        if not project_ref:
            raise SystemExit("Refusing to run: set REVORA_VERIFY_PROJECT_REF for a remote target.")
        username = parsed.username or ""
        if username != project_ref and not username.endswith(f".{project_ref}"):
            raise SystemExit(
                "Refusing to run: the target does not match REVORA_VERIFY_PROJECT_REF."
            )

    return Target(url=normalized, host=host, database=parsed.database or "")


def validate_runtime_url(url: str, target: Target) -> str:
    """Reject a runtime URL that does not target the same database."""

    try:
        normalized = normalize_database_url(url)
    except ValueError as exc:
        raise SystemExit(f"Refusing to run: {exc}") from exc

    parsed = make_url(normalized)
    if parsed.get_backend_name() != "postgresql":
        raise SystemExit("Refusing to run: the runtime URL must be PostgreSQL.")
    if parsed.host != target.host or (parsed.database or "") != target.database:
        raise SystemExit("Refusing to run: the runtime URL must target the same host and database.")
    username = parsed.username or ""
    if username != RUNTIME_ROLE and not username.startswith(f"{RUNTIME_ROLE}."):
        raise SystemExit(
            f"Refusing to run: the runtime URL must use the {RUNTIME_ROLE} login role."
        )
    return normalized


def _engine(url: str) -> Engine:
    return create_engine(url, poolclass=NullPool)


def _sqlstate(exc: DBAPIError) -> str | None:
    """Return the PostgreSQL SQLSTATE from a wrapped DBAPI error, if present."""

    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


def _primary_error_message(exc: DBAPIError) -> str:
    """Return the lower-cased primary server message, never the full error."""

    diag = getattr(exc.orig, "diag", None)
    message = getattr(diag, "message_primary", None) or ""
    return str(message).lower()


def _classify_denial(exc: DBAPIError) -> str | None:
    """Classify a SQLSTATE 42501 denial without echoing query text or values."""

    if _sqlstate(exc) != "42501":
        return None
    message = _primary_error_message(exc)
    if "row-level security" in message:
        return "row-level security policy denial"
    if "permission denied for column" in message:
        return "column privilege denial"
    if "permission denied for table" in message or "permission denied for relation" in message:
        return "table privilege denial"
    if "permission denied for function" in message or "permission denied for procedure" in message:
        return "function privilege denial"
    if "permission denied for schema" in message:
        return "schema privilege denial"
    if "must be owner of" in message:
        return "ownership requirement"
    return "insufficient privilege denial"


def _run_statement(connection, stage: str, statement, parameters=None):
    """Execute one stage-listed SQLAlchemy statement with a sanitized failure."""

    try:
        if parameters is None:
            return connection.execute(statement)
        return connection.execute(statement, parameters)
    except DBAPIError as exc:
        raise VerificationStageError(stage, _sqlstate(exc), _classify_denial(exc)) from exc


def _run_driver_statement(connection, stage: str, statement: str):
    """Execute one stage-listed driver statement with a sanitized failure."""

    try:
        return connection.exec_driver_sql(statement)
    except DBAPIError as exc:
        raise VerificationStageError(stage, _sqlstate(exc), _classify_denial(exc)) from exc


def _grant_set_role_to_verifier(connection) -> None:
    """Temporarily allow the verifier to switch to the RLS role.

    PostgreSQL 16+ records the creator's automatic membership with
    INHERIT FALSE and SET FALSE. This grant is part of the verification
    transaction and is rolled back with the test rows.
    """

    _run_driver_statement(
        connection,
        "temporary role grant",
        """
        DO $$
        BEGIN
            IF current_setting('server_version_num')::int >= 160000 THEN
                EXECUTE 'GRANT revora_app TO CURRENT_USER WITH INHERIT FALSE, SET TRUE';
            ELSE
                EXECUTE 'GRANT revora_app TO CURRENT_USER';
            END IF;
        END
        $$;
        """,
    )


def _as_user(connection, user_id: uuid.UUID, *, stage: str = "tenant context") -> None:
    _run_driver_statement(connection, f"{stage}: reset role", "RESET ROLE")
    _run_driver_statement(
        connection,
        f"{stage}: set role to {APP_ROLE}",
        f"SET LOCAL ROLE {APP_ROLE}",
    )
    _run_statement(
        connection,
        f"{stage}: set app.current_user_id",
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


def _validate_existing_auth_user_selection(
    auth_user_a: uuid.UUID,
    auth_user_b: uuid.UUID,
    found_auth_users: set[uuid.UUID],
    existing_profile_ids: set[uuid.UUID],
    has_existing_membership: bool,
) -> None:
    """Reject unsafe existing Auth user selections before seeding test data."""

    if auth_user_a == auth_user_b:
        raise SystemExit("Refusing to run: --auth-user-a and --auth-user-b must be distinct.")
    if found_auth_users != {auth_user_a, auth_user_b}:
        raise SystemExit("Refusing to run: both selected Auth users must exist in auth.users.")
    if existing_profile_ids:
        raise SystemExit(
            "Refusing to run: the selected Auth users already have application profiles."
        )
    if has_existing_membership:
        raise SystemExit(
            "Refusing to run: the selected Auth users already have organization memberships."
        )


def _validate_existing_auth_users(
    connection,
    auth_user_a: uuid.UUID,
    auth_user_b: uuid.UUID,
) -> None:
    if auth_user_a == auth_user_b:
        raise SystemExit("Refusing to run: --auth-user-a and --auth-user-b must be distinct.")

    found_auth_users = set(
        connection.execute(
            text("SELECT id FROM auth.users WHERE id IN (:auth_user_a, :auth_user_b)"),
            {"auth_user_a": auth_user_a, "auth_user_b": auth_user_b},
        ).scalars()
    )
    existing_profile_ids = set(
        connection.execute(
            text("SELECT id FROM public.profiles WHERE id IN (:auth_user_a, :auth_user_b)"),
            {"auth_user_a": auth_user_a, "auth_user_b": auth_user_b},
        ).scalars()
    )
    has_existing_membership = (
        connection.execute(
            text(
                "SELECT 1 FROM public.organization_memberships "
                "WHERE profile_id IN (:auth_user_a, :auth_user_b) LIMIT 1"
            ),
            {"auth_user_a": auth_user_a, "auth_user_b": auth_user_b},
        ).scalar_one_or_none()
        is not None
    )

    _validate_existing_auth_user_selection(
        auth_user_a,
        auth_user_b,
        found_auth_users,
        existing_profile_ids,
        has_existing_membership,
    )


def _unexpected_error(label: str, exc: DBAPIError) -> str:
    classification = _classify_denial(exc)
    detail = f", {classification}" if classification else ""
    return (
        f"{label} raised an unexpected database error{detail} "
        f"(SQLSTATE {_sqlstate(exc) or 'unknown'})"
    )


def _expect_failure(
    connection,
    statement,
    parameters,
    label,
    failures,
    *,
    expected_sqlstates: set[str],
) -> None:
    savepoint = connection.begin_nested()
    try:
        connection.execute(statement, parameters)
    except DBAPIError as exc:
        savepoint.rollback()
        if _sqlstate(exc) not in expected_sqlstates:
            failures.append(_unexpected_error(label, exc))
        return
    savepoint.rollback()
    failures.append(f"{label} was allowed")


def _expect_blocked(
    connection,
    statement,
    parameters,
    label,
    failures,
    *,
    expected_sqlstates: set[str],
) -> None:
    """Pass only on an expected denial or zero affected rows."""

    savepoint = connection.begin_nested()
    try:
        result = connection.execute(statement, parameters)
        rowcount = result.rowcount
    except DBAPIError as exc:
        savepoint.rollback()
        if _sqlstate(exc) not in expected_sqlstates:
            failures.append(_unexpected_error(label, exc))
        return
    savepoint.rollback()
    if rowcount != 0:
        failures.append(f"{label} was allowed")


def _run_runtime_checks(runtime_url: str, failures: list[str]) -> None:
    """Verify the runtime login role and its lack of direct table access."""

    runtime_engine = _engine(runtime_url)
    stage = "runtime connection check"
    try:
        with runtime_engine.connect() as connection:
            current_user = connection.execute(text("SELECT current_user")).scalar_one()
            if current_user != RUNTIME_ROLE:
                failures.append(f"runtime connection uses {current_user}, not {RUNTIME_ROLE}")
            connection.execute(text("SELECT 1"))
            stage = "runtime least-privilege check"
            _expect_failure(
                connection,
                text("SELECT id FROM public.profiles"),
                {},
                "runtime direct table access",
                failures,
                expected_sqlstates={"42501"},
            )
            connection.rollback()
    except DBAPIError as exc:
        raise VerificationStageError(stage, _sqlstate(exc), _classify_denial(exc)) from exc
    finally:
        runtime_engine.dispose()


def _run_synthetic_checks(engine: Engine) -> list[str]:
    failures: list[str] = []
    owner = uuid.uuid4()
    admin = uuid.uuid4()
    analyst = uuid.uuid4()
    outsider = uuid.uuid4()
    new_member = uuid.uuid4()
    bootstrap = uuid.uuid4()
    org_a = uuid.uuid4()
    org_b = uuid.uuid4()

    stage = "starting privileged verification transaction"
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                stage = "temporary role grant"
                _grant_set_role_to_verifier(connection)

                stage = "seeding temporary auth users"
                for user_id in (owner, admin, analyst, outsider, new_member, bootstrap):
                    connection.execute(
                        text(
                            "INSERT INTO auth.users (id) VALUES (:id) ON CONFLICT (id) DO NOTHING"
                        ),
                        {"id": user_id},
                    )

                stage = "seeding temporary profiles"
                for user_id in (owner, admin, analyst, outsider, new_member):
                    connection.execute(
                        text(
                            "INSERT INTO public.profiles (id, full_name) "
                            "VALUES (:id, :full_name) ON CONFLICT (id) DO NOTHING"
                        ),
                        {"id": user_id, "full_name": f"Verification {user_id}"},
                    )

                stage = "seeding organizations"
                connection.execute(
                    text(
                        "INSERT INTO public.organizations (id, name, created_by) "
                        "VALUES (:id, :name, :created_by)"
                    ),
                    {"id": org_a, "name": "Verification Org A", "created_by": owner},
                )
                connection.execute(
                    text(
                        "INSERT INTO public.organizations (id, name, created_by) "
                        "VALUES (:id, :name, :created_by)"
                    ),
                    {"id": org_b, "name": "Verification Org B", "created_by": outsider},
                )

                stage = "seeding memberships"
                for organization_id, profile_id, role in (
                    (org_a, owner, "owner"),
                    (org_a, admin, "admin"),
                    (org_a, analyst, "analyst"),
                    (org_b, outsider, "owner"),
                ):
                    connection.execute(
                        text(
                            "INSERT INTO public.organization_memberships "
                            "(organization_id, profile_id, role) "
                            "VALUES (:organization_id, :profile_id, :role)"
                        ),
                        {
                            "organization_id": organization_id,
                            "profile_id": profile_id,
                            "role": role,
                        },
                    )

                # Bootstrap flow: profile, organization, and first owner membership.
                stage = "bootstrap flow"
                _as_user(connection, bootstrap, stage="bootstrap (synthetic)")
                _run_statement(
                    connection,
                    "bootstrap (synthetic): insert own profile",
                    text(
                        "INSERT INTO public.profiles (id, full_name) "
                        "VALUES (:id, :full_name) ON CONFLICT (id) DO NOTHING"
                    ),
                    {"id": bootstrap, "full_name": "Bootstrap User"},
                )
                bootstrap_org = uuid.uuid4()

                _run_statement(
                    connection,
                    "bootstrap (synthetic): insert organization",
                    text(
                        "INSERT INTO public.organizations (id, name, created_by) "
                        "VALUES (:id, :name, :created_by)"
                    ),
                    {
                        "id": bootstrap_org,
                        "name": "Bootstrap Org",
                        "created_by": bootstrap,
                    },
                )
                _run_statement(
                    connection,
                    "bootstrap (synthetic): insert first owner membership",
                    text(
                        "INSERT INTO public.organization_memberships "
                        "(organization_id, profile_id, role) "
                        "VALUES (:organization_id, :profile_id, 'owner')"
                    ),
                    {"organization_id": bootstrap_org, "profile_id": bootstrap},
                )
                visible_bootstrap_org = _run_statement(
                    connection,
                    "bootstrap (synthetic): select new organization",
                    text("SELECT id FROM public.organizations WHERE id = :id"),
                    {"id": bootstrap_org},
                ).scalar_one_or_none()
                if visible_bootstrap_org != bootstrap_org:
                    failures.append("bootstrap owner flow did not expose the new organization")

                # Cross-tenant reads.
                stage = "cross-tenant organization read"
                _as_user(connection, owner)
                visible_orgs = set(
                    connection.execute(text("SELECT id FROM public.organizations")).scalars()
                )
                if visible_orgs != {org_a}:
                    failures.append(f"cross-tenant organization read: {visible_orgs}")

                stage = "cross-tenant profile read"
                visible_profiles = set(
                    connection.execute(text("SELECT id FROM public.profiles")).scalars()
                )
                if outsider in visible_profiles or bootstrap in visible_profiles:
                    failures.append("cross-tenant profile read was allowed")
                if not {owner, admin, analyst}.issubset(visible_profiles):
                    failures.append("same-tenant profile read was denied")

                # Cross-tenant write.
                stage = "cross-tenant membership insert"
                _expect_failure(
                    connection,
                    text(
                        "INSERT INTO public.organization_memberships "
                        "(organization_id, profile_id, role) "
                        "VALUES (:organization_id, :profile_id, 'viewer')"
                    ),
                    {"organization_id": org_b, "profile_id": owner},
                    "cross-tenant membership insert",
                    failures,
                    expected_sqlstates={"42501"},
                )

                # Self-elevation.
                stage = "self role elevation"
                _as_user(connection, analyst)
                _expect_blocked(
                    connection,
                    text(
                        "UPDATE public.organization_memberships SET role = 'owner' "
                        "WHERE organization_id = :organization_id "
                        "AND profile_id = :profile_id"
                    ),
                    {"organization_id": org_a, "profile_id": analyst},
                    "self role elevation",
                    failures,
                    expected_sqlstates={"42501"},
                )

                # Admin cannot assign owner.
                stage = "admin-to-owner escalation"
                _as_user(connection, admin)
                _expect_failure(
                    connection,
                    text(
                        "INSERT INTO public.organization_memberships "
                        "(organization_id, profile_id, role) "
                        "VALUES (:organization_id, :profile_id, 'owner')"
                    ),
                    {"organization_id": org_a, "profile_id": new_member},
                    "admin-to-owner escalation",
                    failures,
                    expected_sqlstates={"42501"},
                )

                # Admin can add a viewer.
                stage = "admin viewer membership"
                connection.execute(
                    text(
                        "INSERT INTO public.organization_memberships "
                        "(organization_id, profile_id, role) "
                        "VALUES (:organization_id, :profile_id, 'viewer')"
                    ),
                    {"organization_id": org_a, "profile_id": new_member},
                )

                # Owner cannot demote themselves.
                stage = "owner self-demotion"
                _as_user(connection, owner)
                _expect_blocked(
                    connection,
                    text(
                        "UPDATE public.organization_memberships SET role = 'viewer' "
                        "WHERE organization_id = :organization_id "
                        "AND profile_id = :profile_id"
                    ),
                    {"organization_id": org_a, "profile_id": owner},
                    "owner self-demotion",
                    failures,
                    expected_sqlstates={"42501", "23514"},
                )

                # The last-owner guard must block removing the only owner. RLS
                # already blocks the normal paths, so disable it inside a
                # savepoint to exercise the trigger directly as the app role.
                stage = "last-owner guard"
                guard_savepoint = connection.begin_nested()
                try:
                    # The previous block left the session switched to revora_app.
                    # Only the table owner can disable RLS, so reset first.
                    connection.exec_driver_sql("RESET ROLE")
                    connection.exec_driver_sql(
                        "ALTER TABLE public.organization_memberships DISABLE ROW LEVEL SECURITY"
                    )
                    _as_user(connection, owner)
                    _expect_blocked(
                        connection,
                        text(
                            "DELETE FROM public.organization_memberships "
                            "WHERE organization_id = :organization_id "
                            "AND profile_id = :profile_id"
                        ),
                        {"organization_id": org_a, "profile_id": owner},
                        "last-owner removal",
                        failures,
                        expected_sqlstates={"23514"},
                    )
                finally:
                    guard_savepoint.rollback()
                    connection.exec_driver_sql("RESET ROLE")

                # Ownerless organization check for the seeded tenants. Run as the
                # privileged role so RLS cannot hide a broken organization.
                stage = "ownerless organization check"
                connection.exec_driver_sql("RESET ROLE")
                ownerless = connection.execute(
                    text(
                        "SELECT o.id FROM public.organizations AS o "
                        "WHERE o.id IN (:org_a, :org_b, :bootstrap_org) "
                        "AND NOT EXISTS ("
                        "  SELECT 1 FROM public.organization_memberships AS m "
                        "  WHERE m.organization_id = o.id AND m.role = 'owner'"
                        ")"
                    ),
                    {"org_a": org_a, "org_b": org_b, "bootstrap_org": bootstrap_org},
                ).scalars()
                for organization_id in ownerless:
                    failures.append(f"organization {organization_id} has no owner")
            finally:
                transaction.rollback()
    except DBAPIError as exc:
        raise VerificationStageError(stage, _sqlstate(exc), _classify_denial(exc)) from exc

    return failures


def _reset_privileged(connection) -> None:
    connection.exec_driver_sql("RESET ROLE")
    connection.execute(text("SELECT set_config('app.current_user_id', '', true)"))


def _insert_seed_profile(connection, profile_id: uuid.UUID, full_name: str) -> None:
    connection.execute(
        text(
            "INSERT INTO public.profiles (id, full_name) "
            "VALUES (:id, :full_name) ON CONFLICT (id) DO NOTHING"
        ),
        {"id": profile_id, "full_name": full_name},
    )


def _insert_seed_organization(connection, name: str, created_by: uuid.UUID) -> uuid.UUID:
    organization_id = uuid.uuid4()

    connection.execute(
        text(
            "INSERT INTO public.organizations (id, name, created_by) "
            "VALUES (:id, :name, :created_by)"
        ),
        {
            "id": organization_id,
            "name": name,
            "created_by": created_by,
        },
    )

    return organization_id


def _insert_seed_membership(connection, organization_id, profile_id, role: str) -> None:
    connection.execute(
        text(
            "INSERT INTO public.organization_memberships "
            "(organization_id, profile_id, role) "
            "VALUES (:organization_id, :profile_id, :role)"
        ),
        {
            "organization_id": organization_id,
            "profile_id": profile_id,
            "role": role,
        },
    )


def _run_existing_user_checks(
    engine: Engine,
    auth_users: tuple[uuid.UUID, uuid.UUID],
) -> list[str]:
    """Verify the policies using two operator-created disposable Auth users.

    The application schema allows one profile per ``auth.users`` row, so two
    users cannot cover every synthetic-role permutation. These scenarios still
    exercise the bootstrap flow, cross-tenant reads and writes, self-elevation,
    owner self-demotion, the admin assignment rules, and the last-owner guard.
    """

    auth_user_a, auth_user_b = auth_users
    failures: list[str] = []
    stage = "starting existing-user verification transaction"
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                stage = "temporary role grant"
                _grant_set_role_to_verifier(connection)

                stage = "validating existing auth users"
                _validate_existing_auth_users(connection, auth_user_a, auth_user_b)

                # Scenario 1: bootstrap profile, organization, and first owner.
                stage = "bootstrap flow (existing users)"
                savepoint = connection.begin_nested()

                try:
                    _as_user(connection, auth_user_a, stage="bootstrap")

                    _run_statement(
                        connection,
                        "bootstrap: insert own profile",
                        text(
                            "INSERT INTO public.profiles (id, full_name) VALUES (:id, :full_name)"
                        ),
                        {"id": auth_user_a, "full_name": "Verification Bootstrap"},
                    )

                    bootstrap_org = uuid.uuid4()

                    _run_statement(
                        connection,
                        "bootstrap: insert organization",
                        text(
                            "INSERT INTO public.organizations (id, name, created_by) "
                            "VALUES (:id, :name, :created_by)"
                        ),
                        {
                            "id": bootstrap_org,
                            "name": "Verification Bootstrap Org",
                            "created_by": auth_user_a,
                        },
                    )

                    _run_statement(
                        connection,
                        "bootstrap: insert first owner membership",
                        text(
                            "INSERT INTO public.organization_memberships "
                            "(organization_id, profile_id, role) "
                            "VALUES (:organization_id, :profile_id, 'owner')"
                        ),
                        {"organization_id": bootstrap_org, "profile_id": auth_user_a},
                    )

                    visible_bootstrap_org = _run_statement(
                        connection,
                        "bootstrap: select new organization",
                        text("SELECT id FROM public.organizations WHERE id = :id"),
                        {"id": bootstrap_org},
                    ).scalar_one_or_none()

                    if visible_bootstrap_org != bootstrap_org:
                        failures.append("bootstrap owner flow did not expose the new organization")

                finally:
                    savepoint.rollback()
                    _reset_privileged(connection)

                # Scenario 2: two separate tenants.
                stage = "separate-tenant seeding (existing users)"
                savepoint = connection.begin_nested()
                try:
                    _reset_privileged(connection)
                    _insert_seed_profile(connection, auth_user_a, "Verification User A")
                    _insert_seed_profile(connection, auth_user_b, "Verification User B")
                    org_a = _insert_seed_organization(connection, "Verification Org A", auth_user_a)
                    org_b = _insert_seed_organization(connection, "Verification Org B", auth_user_b)
                    _insert_seed_membership(connection, org_a, auth_user_a, "owner")
                    _insert_seed_membership(connection, org_b, auth_user_b, "owner")

                    stage = "cross-tenant organization read (existing users)"
                    _as_user(connection, auth_user_a)
                    visible_orgs = set(
                        connection.execute(text("SELECT id FROM public.organizations")).scalars()
                    )
                    if visible_orgs != {org_a}:
                        failures.append(f"cross-tenant organization read: {visible_orgs}")

                    stage = "cross-tenant profile read (existing users)"
                    visible_profiles = set(
                        connection.execute(text("SELECT id FROM public.profiles")).scalars()
                    )
                    if auth_user_b in visible_profiles:
                        failures.append("cross-tenant profile read was allowed")
                    if auth_user_a not in visible_profiles:
                        failures.append("own profile read was denied")

                    stage = "cross-tenant membership insert (existing users)"
                    _expect_failure(
                        connection,
                        text(
                            "INSERT INTO public.organization_memberships "
                            "(organization_id, profile_id, role) "
                            "VALUES (:organization_id, :profile_id, 'viewer')"
                        ),
                        {"organization_id": org_b, "profile_id": auth_user_a},
                        "cross-tenant membership insert",
                        failures,
                        expected_sqlstates={"42501"},
                    )

                    stage = "owner self-demotion (existing users)"
                    _as_user(connection, auth_user_a)
                    _expect_blocked(
                        connection,
                        text(
                            "UPDATE public.organization_memberships SET role = 'viewer' "
                            "WHERE organization_id = :organization_id "
                            "AND profile_id = :profile_id"
                        ),
                        {"organization_id": org_a, "profile_id": auth_user_a},
                        "owner self-demotion",
                        failures,
                        expected_sqlstates={"42501", "23514"},
                    )

                    stage = "last-owner guard (existing users)"
                    guard_savepoint = connection.begin_nested()
                    try:
                        connection.exec_driver_sql("RESET ROLE")
                        connection.exec_driver_sql(
                            "ALTER TABLE public.organization_memberships DISABLE ROW LEVEL SECURITY"
                        )
                        _as_user(connection, auth_user_a)
                        _expect_blocked(
                            connection,
                            text(
                                "DELETE FROM public.organization_memberships "
                                "WHERE organization_id = :organization_id "
                                "AND profile_id = :profile_id"
                            ),
                            {"organization_id": org_a, "profile_id": auth_user_a},
                            "last-owner removal",
                            failures,
                            expected_sqlstates={"23514"},
                        )
                    finally:
                        guard_savepoint.rollback()
                        _reset_privileged(connection)
                finally:
                    savepoint.rollback()
                    _reset_privileged(connection)

                # Scenario 3: shared tenant with one owner and one admin.
                stage = "shared-tenant seeding (existing users)"
                savepoint = connection.begin_nested()
                try:
                    _reset_privileged(connection)
                    _insert_seed_profile(connection, auth_user_a, "Verification Owner")
                    _insert_seed_profile(connection, auth_user_b, "Verification Admin")
                    shared_org = _insert_seed_organization(
                        connection, "Verification Shared Org", auth_user_a
                    )
                    _insert_seed_membership(connection, shared_org, auth_user_a, "owner")
                    _insert_seed_membership(connection, shared_org, auth_user_b, "admin")

                    stage = "same-tenant profile read (existing users)"
                    _as_user(connection, auth_user_a)
                    visible_profiles = set(
                        connection.execute(text("SELECT id FROM public.profiles")).scalars()
                    )
                    if not {auth_user_a, auth_user_b}.issubset(visible_profiles):
                        failures.append("same-tenant profile read was denied")

                    stage = "self role elevation (existing users)"
                    _as_user(connection, auth_user_b)
                    _expect_blocked(
                        connection,
                        text(
                            "UPDATE public.organization_memberships SET role = 'owner' "
                            "WHERE organization_id = :organization_id "
                            "AND profile_id = :profile_id"
                        ),
                        {"organization_id": shared_org, "profile_id": auth_user_b},
                        "self role elevation",
                        failures,
                        expected_sqlstates={"42501"},
                    )

                    stage = "admin owner-membership update (existing users)"
                    _expect_blocked(
                        connection,
                        text(
                            "UPDATE public.organization_memberships SET role = 'analyst' "
                            "WHERE organization_id = :organization_id "
                            "AND profile_id = :profile_id"
                        ),
                        {"organization_id": shared_org, "profile_id": auth_user_a},
                        "admin modification of the owner membership",
                        failures,
                        expected_sqlstates={"42501"},
                    )

                    # The synthetic role matrix is unavailable with two users.
                    # Temporarily remove the owner membership as the privileged
                    # role so the admin assignment policy can be exercised for a
                    # non-member profile, then roll the savepoint back.
                    stage = "admin viewer assignment (existing users)"
                    assignment_savepoint = connection.begin_nested()
                    try:
                        _reset_privileged(connection)
                        connection.execute(
                            text(
                                "DELETE FROM public.organization_memberships "
                                "WHERE organization_id = :organization_id "
                                "AND profile_id = :profile_id"
                            ),
                            {"organization_id": shared_org, "profile_id": auth_user_a},
                        )
                        _as_user(connection, auth_user_b)
                        _insert_seed_membership(connection, shared_org, auth_user_a, "viewer")
                        assigned = connection.execute(
                            text(
                                "SELECT role FROM public.organization_memberships "
                                "WHERE organization_id = :organization_id "
                                "AND profile_id = :profile_id"
                            ),
                            {"organization_id": shared_org, "profile_id": auth_user_a},
                        ).scalar_one_or_none()
                        if assigned != "viewer":
                            failures.append(
                                "admin could not add a viewer membership to a non-member"
                            )
                    finally:
                        assignment_savepoint.rollback()
                        _reset_privileged(connection)

                    stage = "admin-to-owner escalation (existing users)"
                    escalation_savepoint = connection.begin_nested()
                    try:
                        _reset_privileged(connection)
                        connection.execute(
                            text(
                                "DELETE FROM public.organization_memberships "
                                "WHERE organization_id = :organization_id "
                                "AND profile_id = :profile_id"
                            ),
                            {"organization_id": shared_org, "profile_id": auth_user_a},
                        )
                        _as_user(connection, auth_user_b)
                        _expect_failure(
                            connection,
                            text(
                                "INSERT INTO public.organization_memberships "
                                "(organization_id, profile_id, role) "
                                "VALUES (:organization_id, :profile_id, 'owner')"
                            ),
                            {"organization_id": shared_org, "profile_id": auth_user_a},
                            "admin-to-owner escalation",
                            failures,
                            expected_sqlstates={"42501"},
                        )
                    finally:
                        escalation_savepoint.rollback()
                        _reset_privileged(connection)
                finally:
                    savepoint.rollback()
                    _reset_privileged(connection)
            finally:
                transaction.rollback()
    except DBAPIError as exc:
        raise VerificationStageError(stage, _sqlstate(exc), _classify_denial(exc)) from exc

    return failures


def _run_checks(
    engine: Engine,
    runtime_url: str | None,
    auth_users: tuple[uuid.UUID, uuid.UUID] | None = None,
) -> list[str]:
    if auth_users is None:
        failures = _run_synthetic_checks(engine)
    else:
        failures = _run_existing_user_checks(engine, auth_users)

    if runtime_url:
        _run_runtime_checks(runtime_url, failures)

    return failures


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    auth_users = resolve_auth_users(args)

    url = os.environ.get("REVORA_VERIFY_DATABASE_URL", "")
    if not url:
        print("REVORA_VERIFY_DATABASE_URL is not configured.", file=sys.stderr)
        return 2

    target = validate_target(
        url,
        environment=os.environ.get("REVORA_VERIFY_ENVIRONMENT", ""),
        confirm=os.environ.get("REVORA_VERIFY_CONFIRM"),
        project_ref=os.environ.get("REVORA_VERIFY_PROJECT_REF"),
    )
    runtime_url = os.environ.get("REVORA_VERIFY_RUNTIME_URL") or None
    if runtime_url:
        runtime_url = validate_runtime_url(runtime_url, target)

    print(f"Verification target: host={target.host} database={target.database}")
    print("The script runs in a single transaction and rolls back all test rows.")
    if auth_users is not None:
        print(
            "Using two existing disposable Auth users; the script will not insert into auth.users."
        )

    engine = _engine(target.url)
    try:
        failures = _run_checks(engine, runtime_url, auth_users)
    except VerificationStageError as exc:
        sqlstate = exc.sqlstate or "unknown"
        classification = f"{exc.classification}, " if exc.classification else ""
        print(
            f"FAIL: privileged verification stage '{exc.stage}' failed "
            f"({classification}SQLSTATE {sqlstate}).",
            file=sys.stderr,
        )
        if exc.stage == "seeding temporary auth users":
            print(
                "This project does not allow the privileged role to insert into "
                "auth.users. Create two disposable users under Authentication -> "
                "Users and rerun with --auth-user-a/--auth-user-b or "
                "REVORA_VERIFY_AUTH_USER_A/REVORA_VERIFY_AUTH_USER_B.",
                file=sys.stderr,
            )
        print(
            "No test data was committed; the transaction was rolled back. "
            "Fix the reported stage before rerunning. Errors are sanitized and "
            "never include the connection string or credentials.",
            file=sys.stderr,
        )
        return 1
    except DBAPIError as exc:
        print(
            f"FAIL: database check could not run ({type(exc).__name__}).",
            file=sys.stderr,
        )
        print(
            "The privileged role must be able to insert temporary auth.users rows. "
            "If the project blocks that, create two disposable users in the Supabase "
            "dashboard and rerun with --auth-user-a/--auth-user-b; do not weaken "
            "auth.users privileges.",
            file=sys.stderr,
        )
        return 1
    finally:
        engine.dispose()

    if failures:
        for failure in failures:
            print(f"FAIL: {failure}", file=sys.stderr)
        return 1

    print("PASS: tenant isolation and least-privilege checks succeeded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
