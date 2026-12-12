"""PostgreSQL integration tests for tenancy constraints and RLS.

These tests are skipped unless all of the following are true:

- ``REVORA_RUN_DB_INTEGRATION_TESTS=1``
- ``REVORA_TEST_DATABASE_URL`` points at a PostgreSQL database
- the database host is local (``localhost``, ``127.0.0.1``, or ``::1``)

This prevents an accidental test run from modifying a cloud database.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from alembic import command
from app.modules.agent import service as agent_service
from app.modules.hotels.models import Hotel

API_ROOT = Path(__file__).resolve().parents[2]
TEST_DATABASE_URL = os.getenv("REVORA_TEST_DATABASE_URL")
RUN_INTEGRATION = os.getenv("REVORA_RUN_DB_INTEGRATION_TESTS") == "1"


def _is_local_database(url: str | None) -> bool:
    if not url:
        return False
    try:
        host = make_url(url).host
    except Exception:
        return False
    return host in {"localhost", "127.0.0.1", "::1"}


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not TEST_DATABASE_URL,
        reason="REVORA_TEST_DATABASE_URL is not configured.",
    ),
    pytest.mark.skipif(
        not RUN_INTEGRATION,
        reason="Set REVORA_RUN_DB_INTEGRATION_TESTS=1 to run database tests.",
    ),
    pytest.mark.skipif(
        not _is_local_database(TEST_DATABASE_URL),
        reason="Database integration tests only run against a local PostgreSQL host.",
    ),
]

ORG_A = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa")
ORG_B = uuid.UUID("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")
OWNER = uuid.UUID("11111111-1111-4111-8111-111111111111")
ADMIN = uuid.UUID("22222222-2222-4222-8222-222222222222")
ANALYST = uuid.UUID("33333333-3333-4333-8333-333333333333")
VIEWER = uuid.UUID("44444444-4444-4444-8444-444444444444")
OUTSIDER = uuid.UUID("55555555-5555-4555-8555-555555555555")
NEW_MEMBER = uuid.UUID("66666666-6666-4666-8666-666666666666")
PROFILES = (OWNER, ADMIN, ANALYST, VIEWER, OUTSIDER, NEW_MEMBER)


@contextmanager
def _as_user(engine: Engine, user_id: uuid.UUID) -> Iterator[object]:
    with engine.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE revora_app")
        connection.execute(
            text("SELECT set_config('app.current_user_id', :user_id, true)"),
            {"user_id": str(user_id)},
        )
        yield connection


def _bootstrap_organization(connection, profile_id: uuid.UUID, name: str) -> uuid.UUID:
    """Create a profile's first organization using the corrected bootstrap flow.

    The UUID is generated in Python and passed explicitly. The insert must not
    use ``RETURNING`` because the application grants column-level INSERT access
    rather than table-level access.
    """

    organization_id = uuid.uuid4()
    connection.execute(
        text(
            "INSERT INTO public.organizations (id, name, created_by) "
            "VALUES (:id, :name, :created_by)"
        ),
        {"id": organization_id, "name": name, "created_by": profile_id},
    )
    connection.execute(
        text(
            "INSERT INTO public.organization_memberships "
            "(organization_id, profile_id, role) "
            "VALUES (:organization_id, :profile_id, 'owner')"
        ),
        {"organization_id": organization_id, "profile_id": profile_id},
    )
    visible = connection.execute(
        text("SELECT id FROM public.organizations WHERE id = :id"),
        {"id": organization_id},
    ).scalar_one_or_none()
    assert visible == organization_id
    return organization_id


@pytest.fixture(scope="module")
def database() -> Iterator[Engine]:
    if not TEST_DATABASE_URL:
        pytest.skip("REVORA_TEST_DATABASE_URL is not configured.")

    engine = create_engine(TEST_DATABASE_URL, future=True)
    config: Config | None = None
    try:
        with engine.begin() as connection:
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
            connection.execute(text("CREATE TABLE IF NOT EXISTS auth.users (id uuid PRIMARY KEY)"))

        config = Config(str(API_ROOT / "alembic.ini"))
        config.attributes["database_url"] = TEST_DATABASE_URL
        command.upgrade(config, "head")
        yield engine
    except Exception as exc:  # pragma: no cover - depends on local environment
        pytest.skip(f"Local PostgreSQL integration database is unavailable: {exc}")
    finally:
        if config is not None:
            try:
                command.downgrade(config, "base")
            except Exception:  # pragma: no cover - best-effort teardown
                pass
        try:
            with engine.begin() as connection:
                connection.execute(text("DROP SCHEMA IF EXISTS auth CASCADE"))
        except Exception:  # pragma: no cover - best-effort teardown
            pass
        engine.dispose()


@pytest.fixture
def seeded(database: Engine) -> Iterator[Engine]:
    with database.begin() as connection:
        for profile_id in PROFILES:
            connection.execute(
                text("INSERT INTO auth.users (id) VALUES (:id)"),
                {"id": profile_id},
            )
            connection.execute(
                text("INSERT INTO public.profiles (id, full_name) VALUES (:id, :name)"),
                {"id": profile_id, "name": f"User {profile_id}"},
            )

        connection.execute(
            text(
                "INSERT INTO public.organizations (id, name, created_by) "
                "VALUES (:id, :name, :created_by)"
            ),
            {"id": ORG_A, "name": "Organization A", "created_by": OWNER},
        )
        connection.execute(
            text(
                "INSERT INTO public.organizations (id, name, created_by) "
                "VALUES (:id, :name, :created_by)"
            ),
            {"id": ORG_B, "name": "Organization B", "created_by": OUTSIDER},
        )

        memberships = (
            (ORG_A, OWNER, "owner"),
            (ORG_A, ADMIN, "admin"),
            (ORG_A, ANALYST, "analyst"),
            (ORG_A, VIEWER, "viewer"),
            (ORG_B, OUTSIDER, "owner"),
        )
        for organization_id, profile_id, role in memberships:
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

    yield database

    with database.begin() as connection:
        connection.execute(text("DELETE FROM public.organization_memberships"))
        connection.execute(text("DELETE FROM public.organizations"))
        connection.execute(text("DELETE FROM public.profiles"))
        connection.execute(text("DELETE FROM auth.users"))


def test_duplicate_membership_is_rejected(database: Engine, seeded: Engine):
    with pytest.raises(IntegrityError):
        with database.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO public.organization_memberships "
                    "(organization_id, profile_id, role) "
                    "VALUES (:organization_id, :profile_id, 'viewer')"
                ),
                {"organization_id": ORG_A, "profile_id": OWNER},
            )


def test_invalid_role_is_rejected(database: Engine, seeded: Engine):
    with pytest.raises(IntegrityError):
        with database.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO public.organization_memberships "
                    "(organization_id, profile_id, role) "
                    "VALUES (:organization_id, :profile_id, 'superadmin')"
                ),
                {"organization_id": ORG_A, "profile_id": NEW_MEMBER},
            )


def test_rls_hides_other_organizations(database: Engine, seeded: Engine):
    with _as_user(database, OWNER) as connection:
        organization_ids = connection.execute(
            text("SELECT id FROM public.organizations ORDER BY id")
        ).scalars()

        assert set(organization_ids) == {ORG_A}


def test_rls_hides_profiles_from_other_tenants(database: Engine, seeded: Engine):
    with _as_user(database, OWNER) as connection:
        visible_profile_ids = list(
            connection.execute(text("SELECT id FROM public.profiles ORDER BY id")).scalars()
        )

    assert OWNER in visible_profile_ids
    assert ANALYST in visible_profile_ids
    assert OUTSIDER not in visible_profile_ids


def test_rls_prevents_cross_tenant_membership_insert(database: Engine, seeded: Engine):
    with pytest.raises(DBAPIError):
        with _as_user(database, OWNER) as connection:
            connection.execute(
                text(
                    "INSERT INTO public.organization_memberships "
                    "(organization_id, profile_id, role) "
                    "VALUES (:organization_id, :profile_id, 'viewer')"
                ),
                {"organization_id": ORG_B, "profile_id": OWNER},
            )


def test_rls_prevents_self_role_elevation(database: Engine, seeded: Engine):
    with _as_user(database, ANALYST) as connection:
        result = connection.execute(
            text(
                "UPDATE public.organization_memberships "
                "SET role = 'owner' "
                "WHERE organization_id = :organization_id AND profile_id = :profile_id"
            ),
            {"organization_id": ORG_A, "profile_id": ANALYST},
        )

    assert result.rowcount == 0

    with database.connect() as connection:
        role = connection.execute(
            text(
                "SELECT role FROM public.organization_memberships "
                "WHERE organization_id = :organization_id AND profile_id = :profile_id"
            ),
            {"organization_id": ORG_A, "profile_id": ANALYST},
        ).scalar_one()

    assert role == "analyst"


def test_admin_cannot_assign_owner_role(database: Engine, seeded: Engine):
    with pytest.raises(DBAPIError):
        with _as_user(database, ADMIN) as connection:
            connection.execute(
                text(
                    "INSERT INTO public.organization_memberships "
                    "(organization_id, profile_id, role) "
                    "VALUES (:organization_id, :profile_id, 'owner')"
                ),
                {"organization_id": ORG_A, "profile_id": NEW_MEMBER},
            )


def test_admin_can_add_viewer(database: Engine, seeded: Engine):
    with _as_user(database, ADMIN) as connection:
        connection.execute(
            text(
                "INSERT INTO public.organization_memberships "
                "(organization_id, profile_id, role) "
                "VALUES (:organization_id, :profile_id, 'viewer')"
            ),
            {"organization_id": ORG_A, "profile_id": NEW_MEMBER},
        )

    with database.connect() as connection:
        role = connection.execute(
            text(
                "SELECT role FROM public.organization_memberships "
                "WHERE organization_id = :organization_id AND profile_id = :profile_id"
            ),
            {"organization_id": ORG_A, "profile_id": NEW_MEMBER},
        ).scalar_one()

    assert role == "viewer"


def test_bootstrap_flow_creates_first_owner_and_visible_organization(
    database: Engine, seeded: Engine
):
    with _as_user(database, NEW_MEMBER) as connection:
        organization_id = _bootstrap_organization(connection, NEW_MEMBER, "Bootstrap Organization")

        organization = connection.execute(
            text("SELECT created_by FROM public.organizations WHERE id = :id"),
            {"id": organization_id},
        ).one()
        membership_role = connection.execute(
            text(
                "SELECT role FROM public.organization_memberships "
                "WHERE organization_id = :organization_id AND profile_id = :profile_id"
            ),
            {"organization_id": organization_id, "profile_id": NEW_MEMBER},
        ).scalar_one()

    assert organization.created_by == NEW_MEMBER
    assert membership_role == "owner"


def test_bootstrap_flow_isolated_from_other_tenants(database: Engine, seeded: Engine):
    with _as_user(database, NEW_MEMBER) as connection:
        organization_id = _bootstrap_organization(
            connection, NEW_MEMBER, "Bootstrap Isolation Organization"
        )

    with _as_user(database, OUTSIDER) as connection:
        visible = connection.execute(
            text("SELECT id FROM public.organizations WHERE id = :id"),
            {"id": organization_id},
        ).scalar_one_or_none()

    assert visible is None


@pytest.fixture
def agent_seeded(database: Engine, seeded: Engine) -> Iterator[dict[str, uuid.UUID]]:
    ids = {
        "hotel": uuid.uuid4(),
        "conversation": uuid.uuid4(),
        "owner_conversation": uuid.uuid4(),
        "run": uuid.uuid4(),
        "workflow": uuid.uuid4(),
        "approval": uuid.uuid4(),
        "message": uuid.uuid4(),
    }
    with database.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO public.hotels "
                "(id, organization_id, name, location, timezone, currency, "
                "room_capacity, created_by) "
                "VALUES (:id, :organization_id, 'Agent Hotel', 'Test', 'UTC', "
                "'USD', 10, :created_by)"
            ),
            {"id": ids["hotel"], "organization_id": ORG_A, "created_by": ANALYST},
        )
        connection.execute(
            text(
                "INSERT INTO public.agent_conversations "
                "(id, organization_id, hotel_id, created_by, title) "
                "VALUES (:id, :organization_id, :hotel_id, :created_by, 'Test')"
            ),
            {
                "id": ids["conversation"],
                "organization_id": ORG_A,
                "hotel_id": ids["hotel"],
                "created_by": ANALYST,
            },
        )
        connection.execute(
            text(
                "INSERT INTO public.agent_conversations "
                "(id, organization_id, hotel_id, created_by, title) "
                "VALUES (:id, :organization_id, :hotel_id, :created_by, 'Owner check')"
            ),
            {
                "id": ids["owner_conversation"],
                "organization_id": ORG_A,
                "hotel_id": ids["hotel"],
                "created_by": OWNER,
            },
        )
        connection.execute(
            text(
                "INSERT INTO public.agent_runs "
                "(id, organization_id, hotel_id, conversation_id, run_by, mode, "
                "status, prompt_version) "
                "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                ":run_by, 'guided', 'awaiting_approval', 'm7.agent.v1')"
            ),
            {
                "id": ids["run"],
                "organization_id": ORG_A,
                "hotel_id": ids["hotel"],
                "conversation_id": ids["conversation"],
                "run_by": ANALYST,
            },
        )
        connection.execute(
            text(
                "INSERT INTO public.agent_messages "
                "(id, organization_id, hotel_id, conversation_id, run_id, role, "
                "content, created_by) "
                "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                ":run_id, 'user', 'hello', :created_by)"
            ),
            {
                "id": ids["message"],
                "organization_id": ORG_A,
                "hotel_id": ids["hotel"],
                "conversation_id": ids["conversation"],
                "run_id": ids["run"],
                "created_by": ANALYST,
            },
        )
        connection.execute(
            text(
                "INSERT INTO public.agent_workflow_states "
                "(id, organization_id, hotel_id, conversation_id, run_id, stage, state) "
                "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                ":run_id, 'awaiting_approval', '{}'::jsonb)"
            ),
            {
                "id": ids["workflow"],
                "organization_id": ORG_A,
                "hotel_id": ids["hotel"],
                "conversation_id": ids["conversation"],
                "run_id": ids["run"],
            },
        )
        connection.execute(
            text(
                "INSERT INTO public.agent_approvals "
                "(id, organization_id, hotel_id, conversation_id, run_id, "
                "action_kind, action_title, action_description, action_params, "
                "parameter_hash, status, requested_by, expires_at) "
                "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                ":run_id, 'pricing_recommendation_generation', 'Generate', "
                "'Proposal', '{}'::jsonb, :parameter_hash, 'pending', :requested_by, "
                "now() + interval '30 minutes')"
            ),
            {
                "id": ids["approval"],
                "organization_id": ORG_A,
                "hotel_id": ids["hotel"],
                "conversation_id": ids["conversation"],
                "run_id": ids["run"],
                "parameter_hash": "a" * 64,
                "requested_by": ANALYST,
            },
        )
    yield ids


def _count_agent_rows(connection) -> dict[str, int]:
    return {
        table: connection.execute(text(f"SELECT count(*) FROM public.{table}")).scalar_one()
        for table in (
            "agent_conversations",
            "agent_messages",
            "agent_runs",
            "agent_workflow_states",
            "agent_approvals",
        )
    }


def test_agent_tables_are_visible_to_the_creating_member_only(
    database: Engine, agent_seeded: dict[str, uuid.UUID]
):
    with _as_user(database, ANALYST) as connection:
        assert _count_agent_rows(connection) == {
            "agent_conversations": 1,
            "agent_messages": 1,
            "agent_runs": 1,
            "agent_workflow_states": 1,
            "agent_approvals": 1,
        }

    with _as_user(database, VIEWER) as connection:
        assert set(_count_agent_rows(connection).values()) == {0}

    with _as_user(database, OUTSIDER) as connection:
        assert set(_count_agent_rows(connection).values()) == {0}


def test_owner_and_admin_can_read_approved_runs_without_conversation_access(
    database: Engine, agent_seeded: dict[str, uuid.UUID]
):
    for profile_id in (OWNER, ADMIN):
        with _as_user(database, profile_id) as connection:
            counts = _count_agent_rows(connection)
            assert counts["agent_conversations"] == 1
            assert counts["agent_messages"] == 0
            assert counts["agent_runs"] == 1
            assert counts["agent_workflow_states"] == 1
            assert counts["agent_approvals"] == 1


def test_agent_approval_management_is_limited_to_management_roles(
    database: Engine, agent_seeded: dict[str, uuid.UUID]
):
    with _as_user(database, ANALYST) as connection:
        denied = connection.execute(
            text(
                "UPDATE public.agent_approvals SET status = 'approved', "
                "decided_by = :decided_by, decided_at = now() WHERE id = :id"
            ),
            {"decided_by": ANALYST, "id": agent_seeded["approval"]},
        )

    assert denied.rowcount == 0

    with _as_user(database, OWNER) as connection:
        allowed = connection.execute(
            text(
                "UPDATE public.agent_approvals SET status = 'approved', "
                "decided_by = :decided_by, decided_at = now() WHERE id = :id"
            ),
            {"decided_by": OWNER, "id": agent_seeded["approval"]},
        )

    assert allowed.rowcount == 1


def test_agent_message_insert_is_limited_to_creator_or_management(
    database: Engine, agent_seeded: dict[str, uuid.UUID]
):
    with pytest.raises(DBAPIError):
        with _as_user(database, ANALYST) as connection:
            connection.execute(
                text(
                    "INSERT INTO public.agent_messages "
                    "(id, organization_id, hotel_id, conversation_id, role, content, created_by) "
                    "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                    "'user', 'denied', :created_by)"
                ),
                {
                    "id": uuid.uuid4(),
                    "organization_id": ORG_A,
                    "hotel_id": agent_seeded["hotel"],
                    "conversation_id": agent_seeded["owner_conversation"],
                    "created_by": ANALYST,
                },
            )

    with _as_user(database, OWNER) as connection:
        inserted = connection.execute(
            text(
                "INSERT INTO public.agent_messages "
                "(id, organization_id, hotel_id, conversation_id, role, content, created_by) "
                "VALUES (:id, :organization_id, :hotel_id, :conversation_id, "
                "'assistant', 'approved', :created_by)"
            ),
            {
                "id": uuid.uuid4(),
                "organization_id": ORG_A,
                "hotel_id": agent_seeded["hotel"],
                "conversation_id": agent_seeded["conversation"],
                "created_by": OWNER,
            },
        )

    assert inserted.rowcount == 1


def test_agent_service_queries_do_not_recurse_for_management(
    database: Engine, agent_seeded: dict[str, uuid.UUID]
):
    with _as_user(database, OWNER) as connection:
        with Session(bind=connection) as session:
            hotel = session.get(Hotel, agent_seeded["hotel"])
            assert hotel is not None
            approvals = agent_service.list_approvals(session, hotel, OWNER)
            assert [approval.id for approval in approvals] == [agent_seeded["approval"]]

    with _as_user(database, ANALYST) as connection:
        with Session(bind=connection) as session:
            hotel = session.get(Hotel, agent_seeded["hotel"])
            assert hotel is not None
            conversations = agent_service.list_conversations(session, hotel, ANALYST)
            assert [item.id for item in conversations] == [agent_seeded["conversation"]]
            detail = agent_service.get_conversation(
                session, hotel, ANALYST, agent_seeded["conversation"]
            )
            assert detail.pending_approval is not None


@contextmanager
def _as_credential(engine: Engine, credential_id: uuid.UUID) -> Iterator[object]:
    with engine.begin() as connection:
        connection.exec_driver_sql("SET LOCAL ROLE revora_app")
        connection.execute(
            text("SELECT set_config('app.integration_credential_id', :credential_id, true)"),
            {"credential_id": str(credential_id)},
        )
        yield connection


def _refused(connection, statement, parameters) -> None:
    savepoint = connection.begin_nested()
    with pytest.raises(DBAPIError):
        connection.execute(statement, parameters)
    savepoint.rollback()


@pytest.fixture
def integration_seeded(database: Engine, seeded: Engine) -> Iterator[dict[str, uuid.UUID]]:
    ids = {
        "hotel": uuid.uuid4(),
        "active": uuid.uuid4(),
        "revoked": uuid.uuid4(),
    }
    active_hash = "a" * 64
    revoked_hash = "b" * 64
    with database.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO public.hotels "
                "(id, organization_id, name, location, timezone, currency, "
                "room_capacity, created_by) "
                "VALUES (:id, :organization_id, 'Integration Hotel', 'Test', 'UTC', "
                "'USD', 10, :created_by)"
            ),
            {"id": ids["hotel"], "organization_id": ORG_A, "created_by": OWNER},
        )
        for credential_id, name, key_hash, revoked_at, revoked_by in (
            (ids["active"], "Active PMS", active_hash, None, None),
            (ids["revoked"], "Revoked PMS", revoked_hash, "now()", OWNER),
        ):
            connection.execute(
                text(
                    "INSERT INTO public.integration_credentials "
                    "(id, organization_id, hotel_id, name, key_prefix, key_hash, "
                    "created_by, revoked_at, revoked_by) "
                    "VALUES (:id, :organization_id, :hotel_id, :name, 'rvr_test', "
                    ":key_hash, :created_by, "
                    + ("now()" if revoked_at else "NULL")
                    + ", :revoked_by)"
                ),
                {
                    "id": credential_id,
                    "organization_id": ORG_A,
                    "hotel_id": ids["hotel"],
                    "name": name,
                    "key_hash": key_hash,
                    "created_by": OWNER,
                    "revoked_by": revoked_by,
                },
            )
    yield ids


def test_credential_tracks_last_used_only_for_its_own_row(
    database: Engine, integration_seeded: dict[str, uuid.UUID]
):
    with _as_credential(database, integration_seeded["active"]) as connection:
        updated = connection.execute(
            text("UPDATE public.integration_credentials SET last_used_at = now() WHERE id = :id"),
            {"id": integration_seeded["active"]},
        )
        assert updated.rowcount == 1
        sibling = connection.execute(
            text("UPDATE public.integration_credentials SET last_used_at = now() WHERE id = :id"),
            {"id": integration_seeded["revoked"]},
        )
        assert sibling.rowcount == 0

    with database.connect() as connection:
        active = connection.execute(
            text("SELECT last_used_at FROM public.integration_credentials WHERE id = :id"),
            {"id": integration_seeded["active"]},
        ).scalar_one()
        sibling = connection.execute(
            text("SELECT last_used_at FROM public.integration_credentials WHERE id = :id"),
            {"id": integration_seeded["revoked"]},
        ).scalar_one()

    assert active is not None
    assert sibling is None


def test_credential_cannot_revoke_itself_or_change_protected_fields(
    database: Engine, integration_seeded: dict[str, uuid.UUID]
):
    active = integration_seeded["active"]
    with _as_credential(database, active) as connection:
        _refused(
            connection,
            text("UPDATE public.integration_credentials SET revoked_at = now() WHERE id = :id"),
            {"id": active},
        )
        _refused(
            connection,
            text("UPDATE public.integration_credentials SET key_hash = :hash WHERE id = :id"),
            {"hash": "c" * 64, "id": active},
        )
        _refused(
            connection,
            text("UPDATE public.integration_credentials SET hotel_id = :hotel_id WHERE id = :id"),
            {"hotel_id": uuid.uuid4(), "id": active},
        )

    with database.connect() as connection:
        row = connection.execute(
            text(
                "SELECT revoked_at, revoked_by, key_hash, hotel_id "
                "FROM public.integration_credentials WHERE id = :id"
            ),
            {"id": active},
        ).one()

    assert row.revoked_at is None
    assert row.revoked_by is None
    assert row.key_hash == "a" * 64
    assert row.hotel_id == integration_seeded["hotel"]


def test_revoked_credential_cannot_unrevoke_itself_or_read_the_hotel(
    database: Engine, integration_seeded: dict[str, uuid.UUID]
):
    revoked = integration_seeded["revoked"]
    with _as_credential(database, revoked) as connection:
        restored = connection.execute(
            text(
                "UPDATE public.integration_credentials "
                "SET revoked_at = NULL, revoked_by = NULL WHERE id = :id"
            ),
            {"id": revoked},
        )
        assert restored.rowcount == 0
        visible_hotels = connection.execute(text("SELECT count(*) FROM public.hotels")).scalar_one()
        assert visible_hotels == 0

    with database.connect() as connection:
        row = connection.execute(
            text(
                "SELECT revoked_at, revoked_by FROM public.integration_credentials WHERE id = :id"
            ),
            {"id": revoked},
        ).one()

    assert row.revoked_at is not None
    assert row.revoked_by == OWNER
    with database.connect() as connection:
        resolved = connection.execute(
            text("SELECT count(*) FROM app.resolve_integration_credential(:key_hash)"),
            {"key_hash": "b" * 64},
        ).scalar_one()
    assert resolved == 0


def test_owner_can_revoke_and_resolution_stops(
    database: Engine, integration_seeded: dict[str, uuid.UUID]
):
    active = integration_seeded["active"]
    with _as_user(database, OWNER) as connection:
        revoked = connection.execute(
            text(
                "UPDATE public.integration_credentials "
                "SET revoked_at = now(), revoked_by = :revoked_by "
                "WHERE id = :id AND revoked_at IS NULL"
            ),
            {"revoked_by": OWNER, "id": active},
        )
        assert revoked.rowcount == 1

    with database.connect() as connection:
        row = connection.execute(
            text(
                "SELECT revoked_at, revoked_by FROM public.integration_credentials WHERE id = :id"
            ),
            {"id": active},
        ).one()
        resolved = connection.execute(
            text("SELECT count(*) FROM app.resolve_integration_credential(:key_hash)"),
            {"key_hash": "a" * 64},
        ).scalar_one()

    assert row.revoked_at is not None
    assert row.revoked_by == OWNER
    assert resolved == 0
