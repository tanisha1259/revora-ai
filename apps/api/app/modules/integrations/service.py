"""Hotel-scoped integration credentials and inbound booking events."""

from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.bookings.csv_import import validate_booking_values
from app.modules.bookings.models import Booking, IntegrationCredential, IntegrationEvent
from app.modules.bookings.schemas import (
    BookingEventResult,
    BookingEventV1,
    IntegrationCredentialCreated,
    IntegrationCredentialSummary,
    IntegrationEventSummary,
    IntegrationStatus,
    ReservationSummary,
)
from app.modules.bookings.service import (
    STATUS_TRANSITIONS,
    _reservation_summary,
)
from app.modules.hotels import service as hotel_service
from app.modules.hotels.models import Hotel

KEY_PREFIX = "rvr"
EVENT_TYPES = ("booking.created", "booking.updated", "booking.cancelled")


def hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def event_decision(
    *,
    event_exists: bool,
    booking_exists: bool,
    booking_source: str | None,
    event_timestamp: datetime,
    last_event_timestamp: datetime | None,
    event_type: str,
) -> str:
    """Classify an inbound event before any write.

    Returns ``duplicate``, ``source_conflict``, ``stale``, ``cancel_missing``,
    or ``process``. The API applies the same ordering under an advisory lock and
    a row lock, so concurrent retries converge on the same outcome.
    """

    if event_exists:
        return "duplicate"
    if booking_source in ("csv_upload", "synthetic_sample"):
        return "source_conflict"
    if (
        booking_exists
        and last_event_timestamp is not None
        and event_timestamp < last_event_timestamp
    ):
        return "stale"
    if event_type == "booking.cancelled" and not booking_exists:
        return "cancel_missing"
    return "process"


def _credential_summary(row: IntegrationCredential) -> IntegrationCredentialSummary:
    return IntegrationCredentialSummary(
        id=row.id,
        name=row.name,
        key_prefix=row.key_prefix,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        revoked_at=row.revoked_at,
    )


def create_credential(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, name: str
) -> IntegrationCredentialCreated:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    cleaned = " ".join(name.split())
    if not cleaned:
        raise AppError("A credential name is required.", code="invalid_name", status_code=422)
    prefix = secrets.token_hex(6)
    secret = secrets.token_urlsafe(32)
    raw_key = f"{KEY_PREFIX}_{prefix}_{secret}"
    credential_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO public.integration_credentials "
            "(id, organization_id, hotel_id, name, key_prefix, key_hash, created_by) "
            "VALUES (:id, :organization_id, :hotel_id, :name, :key_prefix, :key_hash, :created_by)"
        ),
        {
            "id": credential_id,
            "organization_id": hotel.organization_id,
            "hotel_id": hotel.id,
            "name": cleaned[:80],
            "key_prefix": f"{KEY_PREFIX}_{prefix}",
            "key_hash": hash_key(raw_key),
            "created_by": profile_id,
        },
    )
    row = session.execute(
        select(IntegrationCredential).where(IntegrationCredential.id == credential_id)
    ).scalar_one()
    summary = _credential_summary(row)
    return IntegrationCredentialCreated(**summary.model_dump(), key=raw_key)


def list_credentials(
    session: Session, hotel: Hotel, profile_id: uuid.UUID
) -> list[IntegrationCredentialSummary]:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    rows = session.execute(
        select(IntegrationCredential)
        .where(IntegrationCredential.hotel_id == hotel.id)
        .order_by(IntegrationCredential.created_at.desc())
    ).scalars()
    return [_credential_summary(row) for row in rows]


def revoke_credential(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, credential_id: uuid.UUID
) -> IntegrationCredentialSummary:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    row = session.execute(
        select(IntegrationCredential).where(
            IntegrationCredential.id == credential_id,
            IntegrationCredential.hotel_id == hotel.id,
            IntegrationCredential.organization_id == hotel.organization_id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(
            "Integration credential not found.", code="credential_not_found", status_code=404
        )
    if row.revoked_at is None:
        session.execute(
            update(IntegrationCredential)
            .where(IntegrationCredential.id == row.id)
            .values(revoked_at=datetime.now(UTC), revoked_by=profile_id)
        )
        session.expire(row)
    return _credential_summary(row)


def _event_summary(row: IntegrationEvent) -> IntegrationEventSummary:
    return IntegrationEventSummary(
        id=row.id,
        event_id=row.event_id,
        event_type=row.event_type,
        event_timestamp=row.event_timestamp,
        source=row.source,
        external_booking_id=row.external_booking_id,
        status=row.status,
        message=row.message,
        booking_id=row.booking_id,
        processed_at=row.processed_at,
        created_at=row.created_at,
    )


def _event_values(
    hotel: Hotel, credential: IntegrationCredential, event: BookingEventV1
) -> dict[str, object]:
    return {
        "event_id": event.event_id,
        "event_type": event.event_type,
        "event_timestamp": event.event_timestamp,
        "source": event.source[:120],
        "external_booking_id": event.external_booking_id,
        # psycopg has no default dumper for ``dict``, so a raw mapping bound to
        # a ``text()`` parameter fails client-side with a ProgrammingError and
        # no SQLSTATE. Serialize explicitly; the statement casts the text to
        # jsonb, matching the audit-log insert.
        "payload": json.dumps(event.model_dump(mode="json")),
    }


def _record_event(
    session: Session,
    hotel: Hotel,
    credential: IntegrationCredential,
    event: BookingEventV1,
    *,
    status: str,
    message: str,
    booking_id: uuid.UUID | None = None,
) -> IntegrationEvent:
    event_id = uuid.uuid4()
    session.execute(
        text(
            "INSERT INTO public.integration_events "
            "(id, organization_id, hotel_id, credential_id, event_id, event_type, "
            "event_timestamp, source, external_booking_id, status, message, payload, "
            "booking_id, processed_at) "
            "VALUES (:id, :organization_id, :hotel_id, :credential_id, :event_id, "
            ":event_type, :event_timestamp, :source, :external_booking_id, :status, "
            ":message, CAST(:payload AS jsonb), :booking_id, now())"
        ),
        {
            "id": event_id,
            "organization_id": hotel.organization_id,
            "hotel_id": hotel.id,
            "credential_id": credential.id,
            **_event_values(hotel, credential, event),
            "status": status,
            "message": message[:255],
            "booking_id": booking_id,
        },
    )
    return session.execute(
        select(IntegrationEvent).where(IntegrationEvent.id == event_id)
    ).scalar_one()


def _mark_used(session: Session, credential: IntegrationCredential) -> None:
    session.execute(
        update(IntegrationCredential)
        .where(IntegrationCredential.id == credential.id)
        .values(last_used_at=datetime.now(UTC))
        .execution_options(synchronize_session=False)
    )


def _audit(
    session: Session,
    hotel: Hotel,
    booking: Booking,
    credential: IntegrationCredential,
    event_type: str,
    summary: str,
    changes: dict[str, object] | None = None,
) -> None:
    session.execute(
        text(
            "INSERT INTO public.booking_audit_log "
            "(id, organization_id, hotel_id, booking_id, event_type, actor_type, "
            "actor_label, summary, changes) "
            "VALUES (gen_random_uuid(), :organization_id, :hotel_id, :booking_id, "
            ":event_type, 'api_key', :actor_label, :summary, CAST(:changes AS jsonb))"
        ),
        {
            "organization_id": hotel.organization_id,
            "hotel_id": hotel.id,
            "booking_id": booking.id,
            "event_type": event_type,
            "actor_label": credential.name,
            "summary": summary[:255],
            "changes": json.dumps(changes or {}),
        },
    )


def process_event(
    session: Session,
    hotel: Hotel,
    credential: IntegrationCredential,
    event: BookingEventV1,
) -> BookingEventResult:
    if credential.hotel_id != hotel.id or credential.organization_id != hotel.organization_id:
        raise AppError(
            "The API key is not valid for this hotel.",
            code="credential_hotel_mismatch",
            status_code=403,
        )
    if event.event_type not in EVENT_TYPES:
        raise AppError(
            "event_type must be booking.created, booking.updated, or booking.cancelled.",
            code="invalid_event_type",
            status_code=422,
        )
    if event.event_timestamp.tzinfo is None:
        event.event_timestamp = event.event_timestamp.replace(tzinfo=UTC)
    values = {
        "booking_id": event.external_booking_id,
        "booking_date": str(event.booking_date),
        "arrival_date": str(event.arrival_date),
        "departure_date": str(event.departure_date),
        "status": "cancelled" if event.event_type == "booking.cancelled" else event.status,
        "room_quantity": str(event.room_quantity),
        "adr": str(event.adr),
        "market_segment": event.market_segment,
        "room_type": event.room_type,
        "channel": event.channel,
    }
    try:
        canonical = validate_booking_values(values)
    except ValueError as exc:
        raise AppError(str(exc), code="invalid_booking_event", status_code=422) from exc

    # Serialize duplicate event IDs and per-booking writes without application locks.
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
        {"key": f"event:{hotel.id}:{event.event_id}"},
    )
    existing_event = session.execute(
        select(IntegrationEvent).where(
            IntegrationEvent.hotel_id == hotel.id,
            IntegrationEvent.event_id == event.event_id,
        )
    ).scalar_one_or_none()
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"),
        {"key": f"booking:{hotel.id}:{event.external_booking_id}"},
    )
    booking = session.execute(
        select(Booking)
        .where(
            Booking.hotel_id == hotel.id,
            Booking.external_booking_id == event.external_booking_id,
        )
        .with_for_update()
    ).scalar_one_or_none()

    decision = event_decision(
        event_exists=existing_event is not None,
        booking_exists=booking is not None,
        booking_source=booking.source if booking is not None else None,
        event_timestamp=event.event_timestamp,
        last_event_timestamp=booking.last_event_timestamp if booking is not None else None,
        event_type=event.event_type,
    )

    if decision == "duplicate":
        assert existing_event is not None  # narrowed by event_decision
        _mark_used(session, credential)
        return BookingEventResult(
            event_id=event.event_id,
            status="duplicate",
            message="This event ID was already processed; no booking was changed.",
            booking_id=existing_event.booking_id,
            external_booking_id=existing_event.external_booking_id,
            processed_at=existing_event.processed_at,
        )

    if decision == "source_conflict":
        assert booking is not None  # narrowed by event_decision
        message = (
            "This reservation belongs to an ordinary import. Integration events never "
            "overwrite imported bookings; manage the reservation in Revora instead."
        )
        recorded = _record_event(
            session,
            hotel,
            credential,
            event,
            status="rejected",
            message=message,
            booking_id=booking.id,
        )
        _mark_used(session, credential)
        return BookingEventResult(
            event_id=event.event_id,
            status="rejected",
            message=message,
            booking_id=booking.id,
            external_booking_id=booking.external_booking_id,
            processed_at=recorded.processed_at,
        )

    if decision == "stale":
        assert booking is not None  # narrowed by event_decision
        recorded = _record_event(
            session,
            hotel,
            credential,
            event,
            status="stale",
            message="A newer event has already been applied; this event was ignored.",
            booking_id=booking.id,
        )
        _mark_used(session, credential)
        return BookingEventResult(
            event_id=event.event_id,
            status="stale",
            message=recorded.message or "Stale event ignored.",
            booking_id=booking.id,
            external_booking_id=booking.external_booking_id,
            processed_at=recorded.processed_at,
        )

    if decision == "cancel_missing":
        message = "The reservation does not exist for this hotel; cancellation was rejected."
        recorded = _record_event(
            session,
            hotel,
            credential,
            event,
            status="rejected",
            message=message,
        )
        _mark_used(session, credential)
        return BookingEventResult(
            event_id=event.event_id,
            status="rejected",
            message=message,
            external_booking_id=event.external_booking_id,
            processed_at=recorded.processed_at,
        )
    # booking.updated may arrive before booking.created; both safely upsert.

    changes: dict[str, object] = {}
    if booking is None:
        booking_id = uuid.uuid4()
        session.execute(
            text(
                "INSERT INTO public.bookings "
                "(id, organization_id, hotel_id, import_id, external_booking_id, source, "
                "data_label, booking_date, arrival_date, departure_date, status, "
                "room_quantity, adr, currency, market_segment, room_type, channel, "
                "updated_at, last_event_timestamp, last_event_source) "
                "VALUES (:id, :organization_id, :hotel_id, NULL, :external_booking_id, "
                "'integration', 'uploaded', :booking_date, :arrival_date, :departure_date, "
                ":status, :room_quantity, :adr, :currency, :market_segment, :room_type, "
                ":channel, now(), :event_timestamp, :event_source)"
            ),
            {
                "id": booking_id,
                "organization_id": hotel.organization_id,
                "hotel_id": hotel.id,
                "external_booking_id": canonical.external_booking_id,
                "booking_date": canonical.booking_date,
                "arrival_date": canonical.arrival_date,
                "departure_date": canonical.departure_date,
                "status": canonical.status,
                "room_quantity": canonical.room_quantity,
                "adr": canonical.adr,
                "currency": hotel.currency,
                "market_segment": canonical.market_segment,
                "room_type": canonical.room_type,
                "channel": canonical.channel,
                "event_timestamp": event.event_timestamp,
                "event_source": event.source[:120],
            },
        )
        booking = session.execute(select(Booking).where(Booking.id == booking_id)).scalar_one()
        event_type = "created"
        summary = f"Reservation created by {event.source}."
    else:
        requested = canonical.status
        if requested != booking.status and requested not in STATUS_TRANSITIONS.get(
            booking.status, set()
        ):
            if not (event.event_type == "booking.cancelled" and booking.status == "cancelled"):
                raise AppError(
                    f"A {booking.status} reservation cannot transition to {requested}.",
                    code="invalid_status_transition",
                    status_code=409,
                )
        candidate = {
            "booking_date": canonical.booking_date,
            "arrival_date": canonical.arrival_date,
            "departure_date": canonical.departure_date,
            "status": requested,
            "room_quantity": canonical.room_quantity,
            "adr": canonical.adr,
            "market_segment": canonical.market_segment,
            "room_type": canonical.room_type,
            "channel": canonical.channel,
        }
        for field, new_value in candidate.items():
            old_value = getattr(booking, field)
            if old_value != new_value:
                changes[field] = {"from": str(old_value), "to": str(new_value)}
        session.execute(
            text(
                "UPDATE public.bookings SET booking_date = :booking_date, "
                "arrival_date = :arrival_date, departure_date = :departure_date, "
                "status = :status, room_quantity = :room_quantity, adr = :adr, "
                "market_segment = :market_segment, room_type = :room_type, "
                "channel = :channel, version = version + 1, updated_at = now(), "
                "last_event_timestamp = :event_timestamp, last_event_source = :event_source "
                "WHERE id = :id"
            ),
            {
                **{key: value for key, value in candidate.items()},
                "id": booking.id,
                "event_timestamp": event.event_timestamp,
                "event_source": event.source[:120],
            },
        )
        event_type = "cancelled" if requested == "cancelled" else "updated"
        summary = f"Reservation {event_type} by {event.source}."
        _audit(session, hotel, booking, credential, event_type, summary, changes)

    if event_type == "created":
        _audit(session, hotel, booking, credential, "created", summary, changes)
    recorded = _record_event(
        session,
        hotel,
        credential,
        event,
        status="processed",
        message=summary,
        booking_id=booking.id,
    )
    _mark_used(session, credential)
    return BookingEventResult(
        event_id=event.event_id,
        status="processed",
        message=summary,
        booking_id=booking.id,
        external_booking_id=booking.external_booking_id,
        processed_at=recorded.processed_at,
    )


def integration_status(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, limit: int = 50
) -> IntegrationStatus:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    rows = list(
        session.execute(
            select(IntegrationEvent)
            .where(IntegrationEvent.hotel_id == hotel.id)
            .order_by(IntegrationEvent.created_at.desc())
            .limit(limit)
        ).scalars()
    )
    last_sync = session.execute(
        select(IntegrationEvent.processed_at)
        .where(IntegrationEvent.hotel_id == hotel.id, IntegrationEvent.status == "processed")
        .order_by(IntegrationEvent.processed_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    latest = rows[0].created_at if rows else None
    return IntegrationStatus(
        last_successful_sync_at=last_sync,
        latest_event_at=latest,
        events=[_event_summary(row) for row in rows],
    )


def reservation_from_event(
    session: Session, hotel: Hotel, booking_id: uuid.UUID
) -> ReservationSummary | None:
    row = session.execute(
        select(Booking).where(Booking.id == booking_id, Booking.hotel_id == hotel.id)
    ).scalar_one_or_none()
    return _reservation_summary(row) if row is not None else None
