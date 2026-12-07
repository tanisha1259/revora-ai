from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

from sqlalchemy import insert
from sqlalchemy.dialects import postgresql

from app.modules.tenancy import service
from app.modules.tenancy.models import Organization, OrganizationMembership

PROFILE_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


class FakeResult:
    def __init__(self, value=None) -> None:
        self.value = value

    def scalar_one(self):
        return self.value


class FakeSession:
    def __init__(self) -> None:
        self.inserted: list[dict[str, object]] = []

    def execute(self, statement):
        compiled = statement.compile()
        sql = str(compiled)
        if sql.lstrip().startswith("INSERT"):
            self.inserted.append(dict(compiled.params))
            return FakeResult()
        return FakeResult(
            SimpleNamespace(
                id=PROFILE_ID,
                name="Harbor Hotel Group",
                created_at=datetime.now(UTC),
            )
        )


def _compiled(statement) -> str:
    return str(statement.compile(dialect=postgresql.dialect())).upper()


def test_bootstrap_inserts_do_not_use_returning():
    organization_sql = _compiled(
        insert(Organization).values(
            id=uuid.uuid4(),
            name="Harbor Hotel Group",
            created_by=PROFILE_ID,
        )
    )
    membership_sql = _compiled(
        insert(OrganizationMembership).values(
            organization_id=uuid.uuid4(),
            profile_id=PROFILE_ID,
            role="owner",
        )
    )

    assert "RETURNING" not in organization_sql
    assert "RETURNING" not in membership_sql


def test_create_organization_generates_uuid_and_owner_membership():
    session = FakeSession()

    result = service.create_organization(session, PROFILE_ID, "Harbor Hotel Group")

    assert result.role == "owner"
    assert result.name == "Harbor Hotel Group"
    assert len(session.inserted) == 2

    organization, membership = session.inserted
    assert isinstance(organization["id"], uuid.UUID)
    assert organization["created_by"] == PROFILE_ID
    assert membership["organization_id"] == organization["id"]
    assert membership["profile_id"] == PROFILE_ID
    assert membership["role"] == "owner"
