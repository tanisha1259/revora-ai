"""Reservation management API routes."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, TenantDb
from app.modules.bookings import service
from app.modules.bookings.freshness import data_freshness
from app.modules.bookings.schemas import (
    DataFreshnessResponse,
    ReservationDetail,
    ReservationListResponse,
    ReservationUpdate,
    ReservationWrite,
)
from app.modules.hotels import service as hotel_service

router = APIRouter(prefix="/hotels/{hotel_id}/reservations", tags=["reservations"])
freshness_router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("", response_model=ReservationListResponse, summary="List reservations")
def list_reservations(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    search: str | None = Query(default=None, max_length=120),
    status_filter: str | None = Query(default=None, alias="status"),
    arrival_from: date | None = None,
    arrival_to: date | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> ReservationListResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.list_reservations(
        session,
        hotel,
        user.id,
        search=search,
        status=status_filter,
        arrival_from=arrival_from,
        arrival_to=arrival_to,
        page=page,
        page_size=page_size,
    )


@router.post(
    "",
    response_model=ReservationDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Create a reservation manually",
)
def create_reservation(
    hotel_id: uuid.UUID,
    payload: ReservationWrite,
    user: CurrentUser,
    session: TenantDb,
) -> ReservationDetail:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.create_reservation(session, hotel, user.id, payload)
    session.commit()
    return result


@router.get("/{reservation_id}", response_model=ReservationDetail, summary="Reservation detail")
def get_reservation(
    hotel_id: uuid.UUID,
    reservation_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> ReservationDetail:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.get_reservation(session, hotel, user.id, reservation_id)


@router.patch("/{reservation_id}", response_model=ReservationDetail, summary="Edit a reservation")
def update_reservation(
    hotel_id: uuid.UUID,
    reservation_id: uuid.UUID,
    payload: ReservationUpdate,
    user: CurrentUser,
    session: TenantDb,
) -> ReservationDetail:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.update_reservation(session, hotel, user.id, reservation_id, payload)
    session.commit()
    return result


@router.post(
    "/{reservation_id}/cancel",
    response_model=ReservationDetail,
    summary="Cancel a reservation",
)
def cancel_reservation(
    hotel_id: uuid.UUID,
    reservation_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> ReservationDetail:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.cancel_reservation(session, hotel, user.id, reservation_id)
    session.commit()
    return result


@freshness_router.get(
    "/freshness",
    response_model=DataFreshnessResponse,
    summary="Compare booking data with stored model runs",
)
def analytics_freshness(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> DataFreshnessResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    hotel_service.require_member(session, hotel.organization_id, user.id)
    return data_freshness(session, hotel)
