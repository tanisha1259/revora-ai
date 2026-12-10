"""Verify agent RLS against a development database without changing data.

The script seeds disposable Auth-user profiles, two organizations, hotels, and
agent rows inside a single transaction, exercises the API-relevant queries as an
owner and an analyst, verifies cross-tenant denial and approval immutability,
then rolls everything back and confirms the rows are gone. It never runs
migrations and never commits.

Required environment variables:
    REVORA_VERIFY_DATABASE_URL  Privileged migration URL for the development DB.
    REVORA_VERIFY_ENVIRONMENT   development or test.
    REVORA_VERIFY_CONFIRM       Must be 1.
    REVORA_VERIFY_PROJECT_REF   Required for remote Supabase pooler hosts.

Disposable users:
    --auth-user-a UUID  Owner user (or REVORA_VERIFY_AUTH_USER_A)
    --auth-user-b UUID  Analyst user (or REVORA_VERIFY_AUTH_USER_B)

Both users must already exist in Supabase Auth and must not have application
profiles or memberships. They can be deleted after the run.
"""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import normalize_database_url  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
APP_ROLE = "revora_app"


def _fail(message: str) -> None:
    print(f"REFUSED: {message}", file=sys.stderr)
    raise SystemExit(2)


def _sqlstate(exc: DBAPIError) -> str | None:
    return getattr(exc.orig, "sqlstate", None) or getattr(exc.orig, "pgcode", None)


def _validate_target(
    url: str, *, environment: str, confirm: str | None, project_ref: str | None
) -> str:
    if environment not in {"development", "test"}:
        _fail("REVORA_VERIFY_ENVIRONMENT must be development or test.")
    if confirm != "1":
        _fail("Set REVORA_VERIFY_CONFIRM=1 to run this non-destructive check.")
    try:
        normalized = normalize_database_url(url)
    except ValueError as exc:
        _fail(str(exc))
    parsed = make_url(normalized)
    if parsed.get_backend_name() != "postgresql":
        _fail("The verification URL must be PostgreSQL.")
    host = parsed.host or ""
    if host not in LOCAL_HOSTS:
        if "pooler.supabase.com" not in host:
            _fail("Remote verification must use a Supabase pooler host.")
        if not project_ref:
            _fail("Set REVORA_VERIFY_PROJECT_REF for a remote target.")
        username = parsed.username or ""
        if username != project_ref and not username.endswith(f".{project_ref}"):
            _fail("The target username does not match REVORA_VERIFY_PROJECT_REF.")
    return normalized


def _set_user(connection, user_id: uuid.UUID) -> None:
    connection.execute(
        text("SELECT set_config('app.current_user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


def _grant_temporary_set_role(connection) -> None:
    connection.exec_driver_sql(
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
        """
    )


def _expect_denied(connection, statement, parameters, expected: set[str], label: str) -> None:
    savepoint = connection.begin_nested()
    try:
        connection.execute(statement, parameters)
    except DBAPIError as exc:
        if _sqlstate(exc) not in expected:
            savepoint.rollback()
            raise AssertionError(f"{label} failed with SQLSTATE {_sqlstate(exc)}") from exc
        savepoint.rollback()
        return
    savepoint.rollback()
    raise AssertionError(f"{label} unexpectedly succeeded")


def _seed_rows(
    connection, ids: dict[str, uuid.UUID], owner_id: uuid.UUID, analyst_id: uuid.UUID
) -> None:
    for profile_id, name in ((owner_id, "RLS Owner B"), (analyst_id, "RLS Analyst B")):
        connection.execute(
            text("INSERT INTO public.profiles (id, full_name) VALUES (:id, :name)"),
            {"id": profile_id, "name": name},
        )
    for organization_id, name in (
        (ids["org_a"], "RLS Agent A"),
        (ids["org_b"], "RLS Agent B"),
    ):
        connection.execute(
            text(
                "INSERT INTO public.organizations (id, name, created_by) "
                "VALUES (:id, :name, :created_by)"
            ),
            {"id": organization_id, "name": name, "created_by": owner_id},
        )
    for profile_id, organization_id, role in (
        (owner_id, ids["org_a"], "owner"),
        (analyst_id, ids["org_a"], "analyst"),
        (owner_id, ids["org_b"], "owner"),
    ):
        connection.execute(
            text(
                "INSERT INTO public.organization_memberships "
                "(organization_id, profile_id, role) VALUES (:organization_id, :profile_id, :role)"
            ),
            {
                "organization_id": organization_id,
                "profile_id": profile_id,
                "role": role,
            },
        )
    for hotel_id, organization_id in (
        (ids["hotel_a"], ids["org_a"]),
        (ids["hotel_b"], ids["org_b"]),
    ):
        connection.execute(
            text(
                "INSERT INTO public.hotels "
                "(id, organization_id, name, location, timezone, currency, "
                "room_capacity, created_by) "
                "VALUES (:id, :organization_id, 'RLS Agent Hotel', 'Test', 'UTC', "
                "'USD', 10, :created_by)"
            ),
            {"id": hotel_id, "organization_id": organization_id, "created_by": owner_id},
        )
    for conversation_id, organization_id, hotel_id, created_by in (
        (ids["conversation_b"], ids["org_a"], ids["hotel_a"], analyst_id),
        (ids["conversation_a"], ids["org_a"], ids["hotel_a"], owner_id),
        (ids["conversation_b_org"], ids["org_b"], ids["hotel_b"], owner_id),
    ):
        connection.execute(
            text(
                "INSERT INTO public.agent_conversations "
                "(id, organization_id, hotel_id, created_by, title) "
                "VALUES (:id, :organization_id, :hotel_id, :created_by, 'Check')"
            ),
            {
                "id": conversation_id,
                "organization_id": organization_id,
                "hotel_id": hotel_id,
                "created_by": created_by,
            },
        )
    connection.execute(
        text(
            "INSERT INTO public.agent_runs "
            "(id, organization_id, hotel_id, conversation_id, run_by, mode, "
            "status, prompt_version) "
            "VALUES (:id, :organization_id, :hotel_id, :conversation_id, :run_by, "
            "'guided', 'awaiting_approval', 'm7.agent.v1')"
        ),
        {
            "id": ids["run"],
            "organization_id": ids["org_a"],
            "hotel_id": ids["hotel_a"],
            "conversation_id": ids["conversation_b"],
            "run_by": analyst_id,
        },
    )
    connection.execute(
        text(
            "INSERT INTO public.agent_messages "
            "(id, organization_id, hotel_id, conversation_id, run_id, role, content, created_by) "
            "VALUES (:id, :organization_id, :hotel_id, :conversation_id, :run_id, "
            "'user', 'hello', :created_by)"
        ),
        {
            "id": ids["message"],
            "organization_id": ids["org_a"],
            "hotel_id": ids["hotel_a"],
            "conversation_id": ids["conversation_b"],
            "run_id": ids["run"],
            "created_by": analyst_id,
        },
    )
    connection.execute(
        text(
            "INSERT INTO public.agent_workflow_states "
            "(id, organization_id, hotel_id, conversation_id, run_id, stage, state) "
            "VALUES (:id, :organization_id, :hotel_id, :conversation_id, :run_id, "
            "'awaiting_approval', '{}'::jsonb)"
        ),
        {
            "id": ids["workflow"],
            "organization_id": ids["org_a"],
            "hotel_id": ids["hotel_a"],
            "conversation_id": ids["conversation_b"],
            "run_id": ids["run"],
        },
    )
    connection.execute(
        text(
            "INSERT INTO public.agent_approvals "
            "(id, organization_id, hotel_id, conversation_id, run_id, action_kind, "
            "action_title, action_description, action_params, parameter_hash, status, "
            "requested_by, expires_at) "
            "VALUES (:id, :organization_id, :hotel_id, :conversation_id, :run_id, "
            "'pricing_recommendation_generation', 'Generate', 'Proposal', '{}'::jsonb, "
            ":parameter_hash, 'pending', :requested_by, now() + interval '30 minutes')"
        ),
        {
            "id": ids["approval"],
            "organization_id": ids["org_a"],
            "hotel_id": ids["hotel_a"],
            "conversation_id": ids["conversation_b"],
            "run_id": ids["run"],
            "parameter_hash": "b" * 64,
            "requested_by": analyst_id,
        },
    )


def _count(connection, table: str, row_id: uuid.UUID) -> int:
    return connection.execute(
        text(f"SELECT count(*) FROM public.{table} WHERE id = :id"), {"id": row_id}
    ).scalar_one()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--auth-user-a", default=os.getenv("REVORA_VERIFY_AUTH_USER_A"))
    parser.add_argument("--auth-user-b", default=os.getenv("REVORA_VERIFY_AUTH_USER_B"))
    args = parser.parse_args()

    url = os.getenv("REVORA_VERIFY_DATABASE_URL")
    if not url:
        _fail("REVORA_VERIFY_DATABASE_URL is required.")
    normalized = _validate_target(
        url,
        environment=os.getenv("REVORA_VERIFY_ENVIRONMENT", ""),
        confirm=os.getenv("REVORA_VERIFY_CONFIRM"),
        project_ref=os.getenv("REVORA_VERIFY_PROJECT_REF"),
    )
    if not args.auth_user_a or not args.auth_user_b:
        _fail("Pass --auth-user-a and --auth-user-b (disposable Auth users).")
    try:
        owner_id = uuid.UUID(args.auth_user_a)
        analyst_id = uuid.UUID(args.auth_user_b)
    except ValueError:
        _fail("Auth user IDs must be UUIDs.")
    if owner_id == analyst_id:
        _fail("Disposable Auth users must be distinct.")

    ids = {
        name: uuid.uuid4()
        for name in (
            "org_a",
            "org_b",
            "hotel_a",
            "hotel_b",
            "conversation_a",
            "conversation_b",
            "conversation_b_org",
            "run",
            "workflow",
            "approval",
            "message",
        )
    }
    stage = "connect"
    engine = create_engine(normalized, poolclass=NullPool)
    try:
        with engine.connect() as connection:
            transaction = connection.begin()
            try:
                stage = "validate disposable users"
                users = (
                    connection.execute(
                        text("SELECT id FROM auth.users WHERE id IN (:a, :b)"),
                        {"a": owner_id, "b": analyst_id},
                    )
                    .scalars()
                    .all()
                )
                if set(users) != {owner_id, analyst_id}:
                    _fail("Both disposable Auth users must exist in auth.users.")
                existing = connection.execute(
                    text("SELECT count(*) FROM public.profiles WHERE id IN (:a, :b)"),
                    {"a": owner_id, "b": analyst_id},
                ).scalar_one()
                if existing:
                    _fail("Disposable users already have application profiles.")

                stage = "seed disposable tenant"
                _seed_rows(connection, ids, owner_id, analyst_id)

                stage = "temporary role grant"
                _grant_temporary_set_role(connection)
                connection.exec_driver_sql(f"SET LOCAL ROLE {APP_ROLE}")

                stage = "creator visibility"
                _set_user(connection, analyst_id)
                for table, row_id in (
                    ("agent_conversations", ids["conversation_b"]),
                    ("agent_messages", ids["message"]),
                    ("agent_runs", ids["run"]),
                    ("agent_workflow_states", ids["workflow"]),
                    ("agent_approvals", ids["approval"]),
                ):
                    if _count(connection, table, row_id) != 1:
                        raise AssertionError(f"creator cannot read {table}")

                stage = "cross-tenant isolation"
                if _count(connection, "agent_conversations", ids["conversation_b_org"]) != 0:
                    raise AssertionError("analyst can read another tenant's conversation")
                _set_user(connection, owner_id)
                if _count(connection, "agent_conversations", ids["conversation_b_org"]) != 1:
                    raise AssertionError("owner cannot read their own second-tenant conversation")
                if _count(connection, "agent_messages", ids["message"]) != 0:
                    raise AssertionError("owner can read another creator's message")

                stage = "unauthorized message insertion"
                _set_user(connection, analyst_id)
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.agent_messages "
                        "(id, organization_id, hotel_id, conversation_id, role, "
                        "content, created_by) "
                        "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                        "'user', 'denied', :created_by)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "organization_id": ids["org_a"],
                        "hotel_id": ids["hotel_a"],
                        "conversation_id": ids["conversation_a"],
                        "created_by": analyst_id,
                    },
                    {"42501"},
                    "analyst message insert into another conversation",
                )

                stage = "approval permissions"
                denied = connection.execute(
                    text(
                        "UPDATE public.agent_approvals SET status = 'approved', "
                        "decided_by = :decided_by, decided_at = now() WHERE id = :id"
                    ),
                    {"decided_by": analyst_id, "id": ids["approval"]},
                )
                if denied.rowcount != 0:
                    raise AssertionError("analyst was able to decide an approval")

                _set_user(connection, owner_id)
                allowed = connection.execute(
                    text(
                        "UPDATE public.agent_approvals SET status = 'approved', "
                        "decided_by = :decided_by, decided_at = now() WHERE id = :id"
                    ),
                    {"decided_by": owner_id, "id": ids["approval"]},
                )
                if allowed.rowcount != 1:
                    raise AssertionError("owner could not decide the approval")
                owner_message = connection.execute(
                    text(
                        "INSERT INTO public.agent_messages "
                        "(id, organization_id, hotel_id, conversation_id, role, "
                        "content, created_by) "
                        "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                        "'assistant', 'approved', :created_by)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "organization_id": ids["org_a"],
                        "hotel_id": ids["hotel_a"],
                        "conversation_id": ids["conversation_b"],
                        "created_by": owner_id,
                    },
                )
                if owner_message.rowcount != 1:
                    raise AssertionError("owner approval reply was not inserted")

                stage = "terminal approval immutability"
                completed = connection.execute(
                    text("UPDATE public.agent_approvals SET status = 'completed' WHERE id = :id"),
                    {"id": ids["approval"]},
                )
                if completed.rowcount != 1:
                    raise AssertionError("owner could not complete the approval")
                _expect_denied(
                    connection,
                    text("UPDATE public.agent_approvals SET status = 'failed' WHERE id = :id"),
                    {"id": ids["approval"]},
                    {"23514"},
                    "terminal approval rewrite",
                )

                stage = "rollback"
                transaction.rollback()
            except Exception:
                transaction.rollback()
                raise

        stage = "verify rollback"
        with engine.connect() as verify:
            for table, row_id in (
                ("organizations", ids["org_a"]),
                ("organizations", ids["org_b"]),
                ("profiles", owner_id),
                ("profiles", analyst_id),
                ("agent_conversations", ids["conversation_b"]),
                ("agent_approvals", ids["approval"]),
            ):
                if _count(verify, table, row_id) != 0:
                    raise AssertionError(f"rollback left a row in {table}")
        print("OK: agent RLS, cross-tenant, approval, and rollback checks passed.")
    except DBAPIError as exc:
        print(
            f"FAILED during {stage}: SQLSTATE={_sqlstate(exc)} type={type(exc).__name__}",
            file=sys.stderr,
        )
        raise SystemExit(1) from None
    except AssertionError as exc:
        print(f"FAILED during {stage}: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
