"""Integration credentials, event history, and inbound booking events."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, IntegrationDb, TenantDb
from app.modules.bookings.schemas import (
    BookingEventResult,
    BookingEventV1,
    IntegrationCredentialCreate,
    IntegrationCredentialCreated,
    IntegrationCredentialSummary,
    IntegrationEventSummary,
    IntegrationStatus,
)
from app.modules.hotels import service as hotel_service
from app.modules.integrations import service

router = APIRouter(prefix="/hotels/{hotel_id}/integrations", tags=["integrations"])
events_router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get(
    "/credentials",
    response_model=list[IntegrationCredentialSummary],
    summary="List hotel integration credentials",
)
def list_credentials(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> list[IntegrationCredentialSummary]:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.list_credentials(session, hotel, user.id)


@router.post(
    "/credentials",
    response_model=IntegrationCredentialCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Create a hotel integration credential",
)
def create_credential(
    hotel_id: uuid.UUID,
    payload: IntegrationCredentialCreate,
    user: CurrentUser,
    session: TenantDb,
) -> IntegrationCredentialCreated:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.create_credential(session, hotel, user.id, payload.name)
    session.commit()
    return result


@router.post(
    "/credentials/{credential_id}/revoke",
    response_model=IntegrationCredentialSummary,
    summary="Revoke a hotel integration credential",
)
def revoke_credential(
    hotel_id: uuid.UUID,
    credential_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
) -> IntegrationCredentialSummary:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.revoke_credential(session, hotel, user.id, credential_id)
    session.commit()
    return result


@router.get("/events", response_model=IntegrationStatus, summary="Integration event history")
def integration_events(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    limit: int = Query(default=50, ge=1, le=200),
) -> IntegrationStatus:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.integration_status(session, hotel, user.id, limit)


@router.get(
    "/events/mine",
    response_model=list[IntegrationEventSummary],
    summary="Recent inbound events for my hotel",
)
def integration_events_mine(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    limit: int = Query(default=20, ge=1, le=100),
) -> list[IntegrationEventSummary]:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.integration_status(session, hotel, user.id, limit).events


@events_router.post(
    "/bookings/events",
    response_model=BookingEventResult,
    summary="Ingest a versioned booking event (API key authentication)",
)
def ingest_booking_event(
    payload: BookingEventV1,
    context: IntegrationDb,
) -> BookingEventResult:
    hotel = hotel_service.get_hotel(context.session, context.hotel_id)
    credential = SimpleNamespace(
        id=context.credential_id,
        name=context.credential_name,
        hotel_id=context.hotel_id,
        organization_id=context.organization_id,
    )
    return service.process_event(context.session, hotel, credential, payload)
