from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, TenantDb
from app.core.errors import AppError
from app.modules.auth.schemas import (
    MembershipSummary,
    OrganizationCreate,
    OrganizationSummary,
)
from app.modules.tenancy import service

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=list[OrganizationSummary], summary="List my organizations")
def list_organizations(
    user: CurrentUser,
    session: TenantDb,
) -> list[OrganizationSummary]:
    return service.list_organizations(session, user.id)


@router.post(
    "",
    response_model=OrganizationSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create an organization and first owner membership",
)
def create_organization(
    payload: OrganizationCreate,
    user: CurrentUser,
    session: TenantDb,
) -> OrganizationSummary:
    service.ensure_profile(session, user)
    organization = service.create_organization(session, user.id, payload.name)
    # Commit before responding so the dashboard's follow-up request sees the
    # organization instead of racing the dependency teardown.
    session.commit()
    return organization


@router.get(
    "/{organization_id}/memberships",
    response_model=list[MembershipSummary],
    summary="List organization members",
)
def list_members(
    organization_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> list[MembershipSummary]:
    try:
        return service.list_members(session, organization_id, user.id)
    except service.OrganizationNotFoundError as exc:
        raise AppError(
            "Organization not found.",
            code="organization_not_found",
            status_code=404,
        ) from exc
