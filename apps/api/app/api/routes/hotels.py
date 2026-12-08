"""Hotel API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, TenantDb
from app.modules.hotels import service
from app.modules.hotels.schemas import HotelCreate, HotelSummary, HotelUpdate

router = APIRouter(prefix="/hotels", tags=["hotels"])


@router.get("", response_model=list[HotelSummary], summary="List hotels")
def list_hotels(
    organization_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    include_inactive: bool = True,
) -> list[HotelSummary]:
    return service.list_hotels(session, organization_id, user.id, include_inactive)


@router.post(
    "",
    response_model=HotelSummary,
    status_code=status.HTTP_201_CREATED,
    summary="Create a hotel",
)
def create_hotel(
    payload: HotelCreate,
    user: CurrentUser,
    session: TenantDb,
) -> HotelSummary:
    hotel = service.create_hotel(
        session,
        payload.organization_id,
        user.id,
        payload.model_dump(exclude={"organization_id"}),
    )
    session.commit()
    return hotel


@router.get("/{hotel_id}", response_model=HotelSummary, summary="Get a hotel")
def get_hotel(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> HotelSummary:
    hotel = service.get_hotel(session, hotel_id)
    role = service.require_member(session, hotel.organization_id, user.id)
    return service.summary(hotel, role)


@router.patch("/{hotel_id}", response_model=HotelSummary, summary="Update a hotel")
def update_hotel(
    hotel_id: uuid.UUID,
    payload: HotelUpdate,
    user: CurrentUser,
    session: TenantDb,
) -> HotelSummary:
    hotel = service.update_hotel(
        session,
        hotel_id,
        user.id,
        payload.model_dump(exclude_unset=True, exclude_none=True),
    )
    session.commit()
    return hotel
