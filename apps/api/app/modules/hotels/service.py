"""Hotel service."""

from __future__ import annotations

import uuid

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.bookings.models import Booking
from app.modules.hotels.models import Hotel
from app.modules.hotels.schemas import HotelSummary
from app.modules.tenancy.models import OrganizationMembership

MANAGEMENT_ROLES = ("owner", "admin")


def membership_role(
    session: Session, organization_id: uuid.UUID, profile_id: uuid.UUID
) -> str | None:
    return session.execute(
        select(OrganizationMembership.role).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.profile_id == profile_id,
        )
    ).scalar_one_or_none()


def require_member(session: Session, organization_id: uuid.UUID, profile_id: uuid.UUID) -> str:
    role = membership_role(session, organization_id, profile_id)
    if role is None:
        raise AppError("Organization not found.", code="organization_not_found", status_code=404)
    return role


def require_management(session: Session, organization_id: uuid.UUID, profile_id: uuid.UUID) -> str:
    role = require_member(session, organization_id, profile_id)
    if role not in MANAGEMENT_ROLES:
        raise AppError(
            "Only organization owners and admins can manage hotels.",
            code="forbidden",
            status_code=403,
        )
    return role


def get_hotel(session: Session, hotel_id: uuid.UUID) -> Hotel:
    hotel = session.execute(select(Hotel).where(Hotel.id == hotel_id)).scalar_one_or_none()
    if hotel is None:
        raise AppError("Hotel not found.", code="hotel_not_found", status_code=404)
    return hotel


def summary(hotel: Hotel, role: str) -> HotelSummary:
    return HotelSummary(
        id=hotel.id,
        organization_id=hotel.organization_id,
        name=hotel.name,
        location=hotel.location,
        timezone=hotel.timezone,
        currency=hotel.currency,
        room_capacity=hotel.room_capacity,
        is_active=hotel.is_active,
        can_manage=role in MANAGEMENT_ROLES,
        created_at=hotel.created_at,
        updated_at=hotel.updated_at,
    )


def list_hotels(
    session: Session,
    organization_id: uuid.UUID,
    profile_id: uuid.UUID,
    include_inactive: bool = True,
) -> list[HotelSummary]:
    role = require_member(session, organization_id, profile_id)
    statement = select(Hotel).where(Hotel.organization_id == organization_id)
    if not include_inactive:
        statement = statement.where(Hotel.is_active.is_(True))
    hotels = session.execute(statement.order_by(Hotel.name)).scalars().all()
    return [summary(hotel, role) for hotel in hotels]


def create_hotel(
    session: Session,
    organization_id: uuid.UUID,
    profile_id: uuid.UUID,
    values: dict[str, object],
) -> HotelSummary:
    role = require_management(session, organization_id, profile_id)
    hotel_id = uuid.uuid4()
    session.execute(
        insert(Hotel).values(
            id=hotel_id,
            organization_id=organization_id,
            created_by=profile_id,
            **values,
        )
    )
    hotel = session.execute(select(Hotel).where(Hotel.id == hotel_id)).scalar_one()
    return summary(hotel, role)


def update_hotel(
    session: Session,
    hotel_id: uuid.UUID,
    profile_id: uuid.UUID,
    changes: dict[str, object],
) -> HotelSummary:
    hotel = get_hotel(session, hotel_id)
    role = require_management(session, hotel.organization_id, profile_id)

    new_currency = changes.get("currency")
    if new_currency and new_currency != hotel.currency:
        has_bookings = session.execute(
            select(Booking.id).where(Booking.hotel_id == hotel.id).limit(1)
        ).scalar_one_or_none()
        if has_bookings is not None:
            raise AppError(
                "Currency cannot change after bookings have been imported.",
                code="currency_locked",
                status_code=409,
            )

    if changes:
        session.execute(update(Hotel).where(Hotel.id == hotel.id).values(**changes))
    updated = session.execute(select(Hotel).where(Hotel.id == hotel.id)).scalar_one()
    return summary(updated, role)
