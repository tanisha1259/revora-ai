"""Verify M8 reservation/integration RLS against a development database.

Seeds disposable profiles, two organizations, hotels, bookings, imports,
integration credentials, and an agent conversation inside a single transaction.
It then exercises owner, analyst, and API-key identities: credential hotel
scoping, cross-tenant denial, reservation/event inserts, duplicate events,
revocation, and rollback. It never runs migrations, never commits, and leaves no
rows behind.

Required environment variables:
    REVORA_VERIFY_DATABASE_URL  Privileged migration URL for the development DB.
    REVORA_VERIFY_ENVIRONMENT   development or test.
    REVORA_VERIFY_CONFIRM       Must be 1.
    REVORA_VERIFY_PROJECT_REF   Required for remote Supabase pooler hosts.

Disposable users:
    --auth-user-a UUID  Owner of organization A (or REVORA_VERIFY_AUTH_USER_A)
    --auth-user-b UUID  Analyst in A and owner of B (or REVORA_VERIFY_AUTH_USER_B)

Both users must already exist in Supabase Auth and must not have application
profiles or memberships. They can be deleted after the run.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

API_ROOT = Path(__file__).resolve().parents[1]
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import normalize_database_url  # noqa: E402
from app.modules.integrations.service import event_decision  # noqa: E402

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
APP_ROLE = "revora_app"
NOW = datetime.now(UTC)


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


def _apply_identity(
    connection, *, user_id: uuid.UUID | None, credential_id: uuid.UUID | None
) -> None:
    connection.execute(
        text("SELECT set_config('app.current_user_id', :value, true)"),
        {"value": str(user_id) if user_id else ""},
    )
    connection.execute(
        text("SELECT set_config('app.integration_credential_id', :value, true)"),
        {"value": str(credential_id) if credential_id else ""},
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


def _expect_refused(
    connection,
    statement,
    parameters,
    expected: set[str],
    label: str,
    *,
    allow_zero_rows: bool = False,
) -> str:
    """Assert a write is rejected or filtered before changing any row.

    RLS can turn an unauthorized UPDATE into a successful zero-row statement
    because the row is invisible. That is safe, but it is not the same as a
    permission error, so callers must distinguish the two outcomes and verify
    persisted state separately.
    """

    savepoint = connection.begin_nested()
    try:
        result = connection.execute(statement, parameters)
    except DBAPIError as exc:
        state = _sqlstate(exc)
        savepoint.rollback()
        if state not in expected:
            raise AssertionError(f"{label} failed with SQLSTATE {state}") from exc
        return "denied"
    rowcount = result.rowcount
    savepoint.rollback()
    if allow_zero_rows and rowcount == 0:
        return "no_rows"
    raise AssertionError(f"{label} unexpectedly changed {rowcount} row(s)")


def _credential_snapshot(connection, credential_id: uuid.UUID) -> dict:
    """Read persisted credential state as an owner/admin identity."""

    row = (
        connection.execute(
            text(
                "SELECT revoked_at, revoked_by, key_hash, key_prefix, name, hotel_id, "
                "organization_id, created_by, last_used_at "
                "FROM public.integration_credentials WHERE id = :id"
            ),
            {"id": credential_id},
        )
        .mappings()
        .one()
    )
    return dict(row)


def _count(connection, table: str, row_id: uuid.UUID) -> int:
    return connection.execute(
        text(f"SELECT count(*) FROM public.{table} WHERE id = :id"), {"id": row_id}
    ).scalar_one()


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _seed(
    connection, ids: dict[str, uuid.UUID], owner_id: uuid.UUID, analyst_id: uuid.UUID
) -> None:
    for profile_id, name in ((owner_id, "M8 Owner"), (analyst_id, "M8 Analyst")):
        connection.execute(
            text("INSERT INTO public.profiles (id, full_name) VALUES (:id, :name)"),
            {"id": profile_id, "name": name},
        )
    for organization_id, name, creator in (
        (ids["org_a"], "M8 Org A", owner_id),
        (ids["org_b"], "M8 Org B", analyst_id),
    ):
        connection.execute(
            text(
                "INSERT INTO public.organizations (id, name, created_by) "
                "VALUES (:id, :name, :created_by)"
            ),
            {"id": organization_id, "name": name, "created_by": creator},
        )
    for profile_id, organization_id, role in (
        (owner_id, ids["org_a"], "owner"),
        (analyst_id, ids["org_a"], "analyst"),
        (analyst_id, ids["org_b"], "owner"),
    ):
        connection.execute(
            text(
                "INSERT INTO public.organization_memberships "
                "(organization_id, profile_id, role) VALUES (:organization_id, :profile_id, :role)"
            ),
            {"organization_id": organization_id, "profile_id": profile_id, "role": role},
        )
    for hotel_id, organization_id, creator in (
        (ids["hotel_a"], ids["org_a"], owner_id),
        (ids["hotel_b"], ids["org_b"], analyst_id),
    ):
        connection.execute(
            text(
                "INSERT INTO public.hotels "
                "(id, organization_id, name, location, timezone, currency, "
                "room_capacity, created_by) "
                "VALUES (:id, :organization_id, 'M8 Hotel', 'Test', 'UTC', 'USD', 10, :created_by)"
            ),
            {"id": hotel_id, "organization_id": organization_id, "created_by": creator},
        )
    connection.execute(
        text(
            "INSERT INTO public.booking_imports "
            "(id, organization_id, hotel_id, filename, source, data_label, file_sha256, "
            "row_count, imported_count, duplicate_count, imported_by) "
            "VALUES (:id, :organization_id, :hotel_id, 'm8.csv', 'csv_upload', 'uploaded', "
            ":sha, 1, 1, 0, :imported_by)"
        ),
        {
            "id": ids["import"],
            "organization_id": ids["org_a"],
            "hotel_id": ids["hotel_a"],
            "sha": "a" * 64,
            "imported_by": owner_id,
        },
    )
    for booking_id, organization_id, hotel_id, external_id, source, label, import_id in (
        (
            ids["booking_int"],
            ids["org_a"],
            ids["hotel_a"],
            "M8-INT",
            "integration",
            "uploaded",
            None,
        ),
        (
            ids["booking_csv"],
            ids["org_a"],
            ids["hotel_a"],
            "M8-CSV",
            "csv_upload",
            "uploaded",
            ids["import"],
        ),
        (
            ids["booking_other"],
            ids["org_b"],
            ids["hotel_b"],
            "M8-OTHER",
            "manual",
            "uploaded",
            None,
        ),
    ):
        connection.execute(
            text(
                "INSERT INTO public.bookings "
                "(id, organization_id, hotel_id, import_id, external_booking_id, source, "
                "data_label, booking_date, arrival_date, departure_date, status, room_quantity, "
                "adr, currency, market_segment, room_type, channel) "
                "VALUES (:id, :organization_id, :hotel_id, :import_id, :external_id, :source, "
                ":label, '2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 2, 150.00, "
                "'USD', 'Leisure', 'Deluxe', 'Direct')"
            ),
            {
                "id": booking_id,
                "organization_id": organization_id,
                "hotel_id": hotel_id,
                "import_id": import_id,
                "external_id": external_id,
                "source": source,
                "label": label,
            },
        )
    for credential_id, name, raw_key, revoked in (
        (ids["credential"], "M8 Active", "rvr_m8_active_secret", False),
        (ids["credential_revoked"], "M8 Revoked", "rvr_m8_revoked_secret", True),
    ):
        connection.execute(
            text(
                "INSERT INTO public.integration_credentials "
                "(id, organization_id, hotel_id, name, key_prefix, key_hash, "
                "created_by, revoked_at, revoked_by) "
                "VALUES (:id, :organization_id, :hotel_id, :name, :prefix, :key_hash, "
                ":created_by, :revoked_at, :revoked_by)"
            ),
            {
                "id": credential_id,
                "organization_id": ids["org_a"],
                "hotel_id": ids["hotel_a"],
                "name": name,
                "prefix": "rvr_m8",
                "key_hash": _hash(raw_key),
                "created_by": owner_id,
                "revoked_at": NOW if revoked else None,
                "revoked_by": owner_id if revoked else None,
            },
        )
    connection.execute(
        text(
            "INSERT INTO public.agent_conversations "
            "(id, organization_id, hotel_id, created_by, title) "
            "VALUES (:id, :organization_id, :hotel_id, :created_by, 'M8 isolation')"
        ),
        {
            "id": ids["conversation"],
            "organization_id": ids["org_a"],
            "hotel_id": ids["hotel_a"],
            "created_by": owner_id,
        },
    )


def _booking_values(
    ids: dict[str, uuid.UUID], hotel: str, org: str, external_id: str, source: str
) -> dict:
    return {
        "id": uuid.uuid4(),
        "organization_id": ids[org],
        "hotel_id": ids[hotel],
        "import_id": None,
        "external_id": external_id,
        "source": source,
        "label": "uploaded",
    }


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
            "import",
            "booking_int",
            "booking_csv",
            "booking_other",
            "credential",
            "credential_revoked",
            "conversation",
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

                stage = "seed disposable tenants"
                _seed(connection, ids, owner_id, analyst_id)

                stage = "temporary role grant"
                _grant_temporary_set_role(connection)
                connection.exec_driver_sql(f"SET LOCAL ROLE {APP_ROLE}")

                stage = "owner tenant reads"
                _apply_identity(connection, user_id=owner_id, credential_id=None)
                if _count(connection, "hotels", ids["hotel_a"]) != 1:
                    raise AssertionError("owner cannot read their hotel")
                if _count(connection, "bookings", ids["booking_csv"]) != 1:
                    raise AssertionError("owner cannot read imported bookings")
                if _count(connection, "booking_imports", ids["import"]) != 1:
                    raise AssertionError("owner cannot read booking imports")
                if (
                    connection.execute(
                        text("SELECT count(*) FROM public.integration_credentials")
                    ).scalar_one()
                    != 2
                ):
                    raise AssertionError("owner cannot read hotel credentials")
                if _count(connection, "hotels", ids["hotel_b"]) != 0:
                    raise AssertionError("owner can read another tenant's hotel")
                if _count(connection, "bookings", ids["booking_other"]) != 0:
                    raise AssertionError("owner can read another tenant's booking")
                if (
                    connection.execute(
                        text("SELECT app.integration_credential_matches(:hotel, :org)"),
                        {"hotel": ids["hotel_a"], "org": ids["org_a"]},
                    ).scalar_one()
                    is not False
                ):
                    raise AssertionError("user identity satisfied the integration matcher")

                stage = "cross-tenant writes"
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, external_booking_id, source, data_label, "
                        "booking_date, arrival_date, departure_date, status, room_quantity, adr, "
                        "currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, 'M8-CROSS', "
                        "'manual', 'uploaded', "
                        "'2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 1, 100.00, 'USD', "
                        "'Leisure', 'Standard', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_b", "org_b", "M8-CROSS", "manual"),
                    {"42501"},
                    "owner manual insert into another tenant",
                )

                stage = "analyst reservation denial"
                _apply_identity(connection, user_id=analyst_id, credential_id=None)
                if _count(connection, "bookings", ids["booking_int"]) != 1:
                    raise AssertionError("analyst cannot read reservations")
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, external_booking_id, source, data_label, "
                        "booking_date, arrival_date, departure_date, status, room_quantity, adr, "
                        "currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, :external_id, :source, :label, "
                        "'2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 1, 100.00, 'USD', "
                        "'Leisure', 'Standard', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_a", "org_a", "M8-ANALYST", "manual"),
                    {"42501"},
                    "analyst manual reservation insert",
                )
                denied_credentials = connection.execute(
                    text(
                        "UPDATE public.integration_credentials SET revoked_at = now() "
                        "WHERE hotel_id = :hotel_id"
                    ),
                    {"hotel_id": ids["hotel_a"]},
                )
                if denied_credentials.rowcount != 0:
                    raise AssertionError("analyst was able to change a credential")
                if (
                    connection.execute(
                        text("SELECT count(*) FROM public.integration_credentials")
                    ).scalar_one()
                    != 0
                ):
                    raise AssertionError("analyst can read hotel credentials")

                stage = "owner reservation and audit"
                _apply_identity(connection, user_id=owner_id, credential_id=None)
                connection.execute(
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, external_booking_id, source, data_label, "
                        "booking_date, arrival_date, departure_date, status, room_quantity, adr, "
                        "currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, :external_id, :source, :label, "
                        "'2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 2, 150.00, 'USD', "
                        "'Leisure', 'Deluxe', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_a", "org_a", "M8-MANUAL", "manual"),
                )
                connection.execute(
                    text(
                        "INSERT INTO public.booking_audit_log "
                        "(organization_id, hotel_id, booking_id, event_type, actor_type, actor_id, "
                        "summary) VALUES (:organization_id, :hotel_id, :booking_id, 'created', "
                        "'user', :actor_id, 'Manual reservation created.')"
                    ),
                    {
                        "organization_id": ids["org_a"],
                        "hotel_id": ids["hotel_a"],
                        "booking_id": ids["booking_int"],
                        "actor_id": owner_id,
                    },
                )

                stage = "credential scoping"
                _apply_identity(connection, user_id=None, credential_id=ids["credential"])
                if _count(connection, "hotels", ids["hotel_a"]) != 1:
                    raise AssertionError("credential cannot read its hotel")
                if _count(connection, "bookings", ids["booking_csv"]) != 1:
                    raise AssertionError("credential cannot read its hotel's bookings")
                if _count(connection, "hotels", ids["hotel_b"]) != 0:
                    raise AssertionError("credential can read another hotel")
                if _count(connection, "bookings", ids["booking_other"]) != 0:
                    raise AssertionError("credential can read another hotel's booking")
                for table in ("booking_imports", "profiles"):
                    row_id = {"booking_imports": ids["import"], "profiles": owner_id}[table]
                    if _count(connection, table, row_id) != 0:
                        raise AssertionError(f"credential can read {table}")
                if (
                    connection.execute(
                        text(
                            "SELECT count(*) FROM public.organization_memberships "
                            "WHERE organization_id = :organization_id"
                        ),
                        {"organization_id": ids["org_a"]},
                    ).scalar_one()
                    != 0
                ):
                    raise AssertionError("credential can read memberships")
                if _count(connection, "integration_credentials", ids["credential"]) != 1:
                    raise AssertionError("credential cannot read its own row")
                if _count(connection, "integration_credentials", ids["credential_revoked"]) != 0:
                    raise AssertionError("credential can read a sibling credential")
                if _count(connection, "agent_conversations", ids["conversation"]) != 0:
                    raise AssertionError("credential can read agent conversations")

                stage = "credential policy self-protection"
                _apply_identity(connection, user_id=owner_id, credential_id=None)
                active_before = _credential_snapshot(connection, ids["credential"])
                revoked_before = _credential_snapshot(connection, ids["credential_revoked"])

                _apply_identity(connection, user_id=None, credential_id=ids["credential"])
                if (
                    _expect_refused(
                        connection,
                        text(
                            "UPDATE public.integration_credentials SET revoked_at = now() "
                            "WHERE id = :id"
                        ),
                        {"id": ids["credential"]},
                        {"42501"},
                        "credential self-revocation",
                    )
                    != "denied"
                ):
                    raise AssertionError("self-revocation was not rejected by the guard")

                last_used = NOW - timedelta(seconds=1)
                updated = connection.execute(
                    text(
                        "UPDATE public.integration_credentials SET last_used_at = :last_used "
                        "WHERE id = :id"
                    ),
                    {"last_used": last_used, "id": ids["credential"]},
                )
                if updated.rowcount != 1:
                    raise AssertionError("credential could not track its own last_used_at")

                for field, value in (
                    ("key_hash", "b" * 64),
                    ("key_prefix", "rvr_evil"),
                    ("name", "Renamed"),
                    ("hotel_id", ids["hotel_b"]),
                    ("organization_id", ids["org_b"]),
                    ("created_by", analyst_id),
                ):
                    _expect_refused(
                        connection,
                        text(
                            f"UPDATE public.integration_credentials SET {field} = :value "
                            "WHERE id = :id"
                        ),
                        {"value": value, "id": ids["credential"]},
                        {"42501"},
                        f"credential changed {field}",
                    )

                if (
                    _expect_refused(
                        connection,
                        text(
                            "UPDATE public.integration_credentials SET last_used_at = now() "
                            "WHERE id = :id"
                        ),
                        {"id": ids["credential_revoked"]},
                        {"42501"},
                        "credential touched a sibling credential",
                        allow_zero_rows=True,
                    )
                    != "no_rows"
                ):
                    raise AssertionError("sibling credential update was not filtered")

                _apply_identity(connection, user_id=None, credential_id=ids["credential_revoked"])
                if (
                    _expect_refused(
                        connection,
                        text(
                            "UPDATE public.integration_credentials "
                            "SET revoked_at = NULL, revoked_by = NULL WHERE id = :id"
                        ),
                        {"id": ids["credential_revoked"]},
                        {"42501"},
                        "revoked credential restored itself",
                        allow_zero_rows=True,
                    )
                    != "no_rows"
                ):
                    raise AssertionError("revoked credential was able to target its row")

                _apply_identity(connection, user_id=owner_id, credential_id=None)
                active_after = _credential_snapshot(connection, ids["credential"])
                revoked_after = _credential_snapshot(connection, ids["credential_revoked"])
                for field in (
                    "revoked_at",
                    "revoked_by",
                    "key_hash",
                    "key_prefix",
                    "name",
                    "hotel_id",
                    "organization_id",
                    "created_by",
                ):
                    if active_after[field] != active_before[field]:
                        raise AssertionError(f"self-protection changed {field}")
                if active_after["last_used_at"] != last_used:
                    raise AssertionError("last_used_at was not persisted")
                if revoked_after != revoked_before:
                    raise AssertionError("revoked credential was modified")

                stage = "credential reservation writes"
                _apply_identity(connection, user_id=None, credential_id=ids["credential"])
                connection.execute(
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, import_id, external_booking_id, source, "
                        "data_label, booking_date, arrival_date, departure_date, status, "
                        "room_quantity, "
                        "adr, currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, :import_id, "
                        ":external_id, :source, "
                        ":label, '2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 2, 150.00, "
                        "'USD', 'Leisure', 'Deluxe', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_a", "org_a", "M8-KEY-1", "integration"),
                )
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, import_id, external_booking_id, source, "
                        "data_label, booking_date, arrival_date, departure_date, status, "
                        "room_quantity, "
                        "adr, currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, :import_id, "
                        ":external_id, :source, "
                        ":label, '2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 2, 150.00, "
                        "'USD', 'Leisure', 'Deluxe', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_b", "org_b", "M8-KEY-CROSS", "integration"),
                    {"42501"},
                    "credential insert into another hotel",
                )
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, import_id, external_booking_id, source, "
                        "data_label, booking_date, arrival_date, departure_date, status, "
                        "room_quantity, "
                        "adr, currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, :import_id, "
                        ":external_id, :source, "
                        ":label, '2026-06-01', '2026-06-10', '2026-06-12', 'confirmed', 2, 150.00, "
                        "'USD', 'Leisure', 'Deluxe', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_a", "org_a", "M8-KEY-CSV", "csv_upload"),
                    {"42501"},
                    "credential insert as csv_upload",
                )

                stage = "credential audit and events"
                connection.execute(
                    text(
                        "INSERT INTO public.booking_audit_log "
                        "(organization_id, hotel_id, booking_id, event_type, actor_type, "
                        "actor_label, summary) VALUES (:organization_id, :hotel_id, :booking_id, "
                        "'updated', 'api_key', 'M8 PMS', 'API key updated reservation.')"
                    ),
                    {
                        "organization_id": ids["org_a"],
                        "hotel_id": ids["hotel_a"],
                        "booking_id": ids["booking_int"],
                    },
                )
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.booking_audit_log "
                        "(organization_id, hotel_id, booking_id, event_type, actor_type, "
                        "actor_label, summary) VALUES (:organization_id, :hotel_id, :booking_id, "
                        "'updated', 'api_key', 'M8 PMS', 'Cross-tenant audit.')"
                    ),
                    {
                        "organization_id": ids["org_b"],
                        "hotel_id": ids["hotel_b"],
                        "booking_id": ids["booking_other"],
                    },
                    {"42501"},
                    "credential audit into another hotel",
                )
                event_params = {
                    "organization_id": ids["org_a"],
                    "hotel_id": ids["hotel_a"],
                    "credential_id": ids["credential"],
                    "event_id": "m8-event-1",
                }
                event_sql = text(
                    "INSERT INTO public.integration_events "
                    "(organization_id, hotel_id, credential_id, event_id, event_type, "
                    "event_timestamp, source, external_booking_id, status, payload, processed_at) "
                    "VALUES (:organization_id, :hotel_id, :credential_id, :event_id, "
                    "'booking.created', now(), 'M8 PMS', 'M8-KEY-1', "
                    "'processed', '{}'::jsonb, now())"
                )
                connection.execute(event_sql, event_params)
                _expect_denied(connection, event_sql, event_params, {"23505"}, "duplicate event")
                _expect_denied(
                    connection,
                    event_sql,
                    {
                        **event_params,
                        "organization_id": ids["org_b"],
                        "hotel_id": ids["hotel_b"],
                        "event_id": "m8-event-cross",
                    },
                    {"42501"},
                    "credential event into another hotel",
                )

                stage = "credential resolution and revocation"
                resolved = connection.execute(
                    text("SELECT count(*) FROM app.resolve_integration_credential(:key_hash)"),
                    {"key_hash": _hash("rvr_m8_active_secret")},
                ).scalar_one()
                if resolved != 1:
                    raise AssertionError("active credential did not resolve")
                revoked = connection.execute(
                    text("SELECT count(*) FROM app.resolve_integration_credential(:key_hash)"),
                    {"key_hash": _hash("rvr_m8_revoked_secret")},
                ).scalar_one()
                if revoked != 0:
                    raise AssertionError("revoked credential resolved")
                _apply_identity(connection, user_id=None, credential_id=ids["credential_revoked"])
                if _count(connection, "hotels", ids["hotel_a"]) != 0:
                    raise AssertionError("revoked credential can still read its hotel")
                _apply_identity(connection, user_id=owner_id, credential_id=None)
                revoked_row = connection.execute(
                    text(
                        "UPDATE public.integration_credentials SET revoked_at = now(), "
                        "revoked_by = :revoked_by WHERE id = :id AND revoked_at IS NULL"
                    ),
                    {"revoked_by": owner_id, "id": ids["credential"]},
                )
                if revoked_row.rowcount != 1:
                    raise AssertionError("owner could not revoke the active credential")
                revoked_state = _credential_snapshot(connection, ids["credential"])
                if revoked_state["revoked_at"] is None:
                    raise AssertionError("owner revocation did not persist revoked_at")
                if revoked_state["revoked_by"] != owner_id:
                    raise AssertionError("owner revocation did not persist revoked_by")
                if (
                    connection.execute(
                        text("SELECT count(*) FROM app.resolve_integration_credential(:key_hash)"),
                        {"key_hash": _hash("rvr_m8_active_secret")},
                    ).scalar_one()
                    != 0
                ):
                    raise AssertionError("revocation did not stop credential resolution")

                _apply_identity(connection, user_id=None, credential_id=ids["credential"])
                if _count(connection, "hotels", ids["hotel_a"]) != 0:
                    raise AssertionError("revoked credential can still read its hotel")
                if _count(connection, "bookings", ids["booking_int"]) != 0:
                    raise AssertionError("revoked credential can still read reservations")
                _expect_denied(
                    connection,
                    text(
                        "INSERT INTO public.bookings "
                        "(id, organization_id, hotel_id, import_id, external_booking_id, source, "
                        "data_label, booking_date, arrival_date, departure_date, status, "
                        "room_quantity, adr, currency, market_segment, room_type, channel) "
                        "VALUES (:id, :organization_id, :hotel_id, :import_id, "
                        ":external_id, :source, :label, '2026-06-01', '2026-06-10', "
                        "'2026-06-12', 'confirmed', 1, 100.00, 'USD', 'Leisure', "
                        "'Standard', 'Direct')"
                    ),
                    _booking_values(ids, "hotel_a", "org_a", "M8-REVOKED", "integration"),
                    {"42501"},
                    "revoked credential inserted a reservation",
                )
                _apply_identity(connection, user_id=owner_id, credential_id=None)

                stage = "event decision rules"
                if (
                    event_decision(
                        event_exists=True,
                        booking_exists=True,
                        booking_source="integration",
                        event_timestamp=NOW,
                        last_event_timestamp=NOW - timedelta(minutes=5),
                        event_type="booking.updated",
                    )
                    != "duplicate"
                ):
                    raise AssertionError("duplicate decision changed")
                if (
                    event_decision(
                        event_exists=False,
                        booking_exists=True,
                        booking_source="integration",
                        event_timestamp=NOW - timedelta(minutes=5),
                        last_event_timestamp=NOW,
                        event_type="booking.updated",
                    )
                    != "stale"
                ):
                    raise AssertionError("stale decision changed")
                if (
                    event_decision(
                        event_exists=False,
                        booking_exists=True,
                        booking_source="csv_upload",
                        event_timestamp=NOW,
                        last_event_timestamp=None,
                        event_type="booking.updated",
                    )
                    != "source_conflict"
                ):
                    raise AssertionError("source conflict decision changed")

                stage = "rollback"
                transaction.rollback()
            except Exception:
                transaction.rollback()
                raise

        stage = "verify rollback"
        with engine.connect() as verify:
            for table, row_id in (
                ("organizations", ids["org_a"]),
                ("hotels", ids["hotel_a"]),
                ("bookings", ids["booking_int"]),
                ("booking_imports", ids["import"]),
                ("integration_credentials", ids["credential"]),
                ("agent_conversations", ids["conversation"]),
                ("profiles", owner_id),
            ):
                if _count(verify, table, row_id) != 0:
                    raise AssertionError(f"rollback left a row in {table}")
        print(
            "OK: M8 credential scoping, cross-tenant, reservation, event, "
            "revocation, and rollback checks passed."
        )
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
