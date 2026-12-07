from __future__ import annotations

from fastapi import APIRouter

from app.api.deps import CurrentUser, TenantDb
from app.modules.auth.schemas import MeResponse, UserSummary
from app.modules.tenancy import service
from app.modules.tenancy.models import Profile

router = APIRouter(tags=["authentication"])


@router.get("/me", response_model=MeResponse, summary="Current user and memberships")
def me(user: CurrentUser, session: TenantDb) -> MeResponse:
    profile: Profile = service.ensure_profile(session, user)
    # Persist a first-time profile before the client makes another request.
    session.commit()
    return MeResponse(
        user=UserSummary(id=user.id, email=user.email, full_name=user.full_name),
        profile=service.profile_summary(profile),
        organizations=service.list_organizations(session, user.id),
    )
