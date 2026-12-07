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

from alembic import command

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
