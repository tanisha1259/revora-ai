from __future__ import annotations

import uuid

from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.modules.auth.jwt import AuthenticatedUser
from app.modules.auth.schemas import (
    MembershipSummary,
    OrganizationSummary,
    ProfileSummary,
)
from app.modules.tenancy.models import Organization, OrganizationMembership, Profile


class OrganizationNotFoundError(Exception):
    """The organization does not exist or is not visible to the current user."""


def ensure_profile(session: Session, user: AuthenticatedUser) -> Profile:
    """Create the caller's profile if missing, then return it.

    The identity always comes from the verified JWT. ``ON CONFLICT DO NOTHING``
    makes concurrent first requests safe without trusting client input.
    """

    statement = (
        pg_insert(Profile)
        .values(id=user.id, full_name=user.full_name)
        .on_conflict_do_nothing(index_elements=[Profile.id])
    )
    session.execute(statement)
    return session.execute(select(Profile).where(Profile.id == user.id)).scalar_one()


def profile_summary(profile: Profile) -> ProfileSummary:
    return ProfileSummary(
        id=profile.id,
        full_name=profile.full_name,
        avatar_url=profile.avatar_url,
    )


def list_organizations(session: Session, profile_id: uuid.UUID) -> list[OrganizationSummary]:
    """Return the caller's organizations and roles through RLS-scoped queries."""

    rows = session.execute(
        select(
            Organization.id,
            Organization.name,
            OrganizationMembership.role,
            Organization.created_at,
        )
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(OrganizationMembership.profile_id == profile_id)
        .order_by(Organization.name)
    ).all()

    return [
        OrganizationSummary(
            id=row.id,
            name=row.name,
            role=row.role,
            created_at=row.created_at,
        )
        for row in rows
    ]


def create_organization(
    session: Session,
    profile_id: uuid.UUID,
    name: str,
) -> OrganizationSummary:
    """Create an organization and its first owner membership in one transaction.

    The UUID is generated in Python and the insert deliberately omits
    ``RETURNING``. The runtime role has column-level INSERT grants only, and the
    organization is read back after the owner membership exists.
    """

    organization_id = uuid.uuid4()
    session.execute(
        insert(Organization).values(
            id=organization_id,
            name=name.strip(),
            created_by=profile_id,
        )
    )
    session.execute(
        insert(OrganizationMembership).values(
            organization_id=organization_id,
            profile_id=profile_id,
            role="owner",
        )
    )
    organization = session.execute(
        select(Organization).where(Organization.id == organization_id)
    ).scalar_one()
    return OrganizationSummary(
        id=organization.id,
        name=organization.name,
        role="owner",
        created_at=organization.created_at,
    )


def list_members(
    session: Session,
    organization_id: uuid.UUID,
    current_user_id: uuid.UUID,
) -> list[MembershipSummary]:
    """List members after validating the caller's membership.

    RLS would hide cross-tenant organizations anyway; the explicit check also
    returns a safe 404 instead of an empty list.
    """

    membership = session.execute(
        select(OrganizationMembership.id).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.profile_id == current_user_id,
        )
    ).scalar_one_or_none()
    if membership is None:
        raise OrganizationNotFoundError("Organization not found.")

    rows = session.execute(
        select(
            OrganizationMembership.profile_id,
            Profile.full_name,
            OrganizationMembership.role,
            OrganizationMembership.created_at,
        )
        .join(Profile, Profile.id == OrganizationMembership.profile_id)
        .where(OrganizationMembership.organization_id == organization_id)
        .order_by(OrganizationMembership.created_at)
    ).all()

    return [
        MembershipSummary(
            profile_id=row.profile_id,
            full_name=row.full_name,
            role=row.role,
            created_at=row.created_at,
        )
        for row in rows
    ]
