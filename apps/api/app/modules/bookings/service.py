"""Booking ingestion, history, and analytics services."""

from __future__ import annotations

import hashlib
import logging
import os
import time
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.errors import AppError, sqlstate_from
from app.modules.bookings.analytics import MixedCurrencyError, calculate_analytics
from app.modules.bookings.csv_import import (
    BOOKING_STATUSES,
    CanonicalBooking,
    parse_booking_csv,
    validate_booking_values,
)
from app.modules.bookings.models import Booking, BookingAudit, BookingImport, IntegrationEvent
from app.modules.bookings.schemas import (
    AnalyticsResponse,
    BookingImportHistoryItem,
    BookingImportSummary,
    BookingPreviewError,
    BookingPreviewSummary,
    BookingRow,
    ReservationAuditEntry,
    ReservationDetail,
    ReservationListResponse,
    ReservationSummary,
    ReservationUpdate,
    ReservationWrite,
    SyntheticReplaceSummary,
)
from app.modules.bookings.synthetic import SAMPLE_FILENAME, generate_sample_csv
from app.modules.hotels import service as hotel_service
from app.modules.hotels.models import Hotel

logger = logging.getLogger(__name__)

MAX_ANALYTICS_DAYS = 1095
SYNTHETIC_CONFIRMATION = "DELETE SYNTHETIC"
# Keep each INSERT/DELETE statement short. Hosted PostgreSQL roles often carry a
# statement_timeout, and a single multi-thousand-row statement can exceed it.
INSERT_CHUNK_SIZE = 500
DELETE_CHUNK_SIZE = 2000


def _booking_row(booking: CanonicalBooking, currency: str) -> BookingRow:
    return BookingRow(
        external_booking_id=booking.external_booking_id,
        booking_date=booking.booking_date,
        arrival_date=booking.arrival_date,
        departure_date=booking.departure_date,
        status=booking.status,
        room_quantity=booking.room_quantity,
        adr=booking.adr,
        currency=currency,
        market_segment=booking.market_segment,
        room_type=booking.room_type,
        channel=booking.channel,
    )


def _existing_booking_ids(session: Session, hotel_id: uuid.UUID) -> set[str]:
    return set(
        session.execute(
            select(Booking.external_booking_id).where(Booking.hotel_id == hotel_id)
        ).scalars()
    )


def preview_bookings(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    content: bytes,
    filename: str,
) -> BookingPreviewSummary:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    parsed = parse_booking_csv(content)
    existing = _existing_booking_ids(session, hotel.id)
    duplicates = [row for row in parsed.rows if row.external_booking_id in existing]
    new_rows = [row for row in parsed.rows if row.external_booking_id not in existing]
    return BookingPreviewSummary(
        filename=_safe_filename(filename),
        row_count=parsed.row_count,
        valid_count=len(new_rows),
        duplicate_count=len(duplicates),
        invalid_count=parsed.invalid_count,
        errors=[BookingPreviewError(row=row, message=message) for row, message in parsed.errors],
        sample=[_booking_row(row, hotel.currency) for row in new_rows[:5]],
    )


def import_bookings(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    content: bytes,
    filename: str,
    *,
    source: str,
    data_label: str,
) -> BookingImportSummary:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    if hotel_service.membership_role(session, hotel.organization_id, profile_id) not in (
        "owner",
        "admin",
        "analyst",
    ):
        raise AppError(
            "Your role cannot import booking data.",
            code="forbidden",
            status_code=403,
        )

    parsed = parse_booking_csv(content)
    if parsed.errors:
        raise AppError(
            "The booking CSV contains validation errors.",
            code="invalid_csv",
            status_code=422,
            details=[{"row": row, "message": message} for row, message in parsed.errors],
        )
    if not parsed.rows:
        raise AppError(
            "The booking CSV contains no data rows.",
            code="empty_csv",
            status_code=422,
        )

    digest = hashlib.sha256(content).hexdigest()
    already_imported = session.execute(
        select(BookingImport.id).where(
            BookingImport.hotel_id == hotel.id,
            BookingImport.file_sha256 == digest,
        )
    ).scalar_one_or_none()
    if already_imported is not None:
        raise AppError(
            "This file has already been imported for this hotel.",
            code="duplicate_import",
            status_code=409,
        )

    existing = _existing_booking_ids(session, hotel.id)
    new_rows = [row for row in parsed.rows if row.external_booking_id not in existing]
    duplicate_count = len(parsed.rows) - len(new_rows)
    import_id = uuid.uuid4()
    filename = _safe_filename(filename)

    try:
        session.execute(
            insert(BookingImport).values(
                id=import_id,
                organization_id=hotel.organization_id,
                hotel_id=hotel.id,
                filename=filename,
                source=source,
                data_label=data_label,
                file_sha256=digest,
                row_count=parsed.row_count,
                imported_count=len(new_rows),
                duplicate_count=duplicate_count,
                imported_by=profile_id,
            )
        )
        if new_rows:
            values = [
                {
                    "organization_id": hotel.organization_id,
                    "hotel_id": hotel.id,
                    "import_id": import_id,
                    "external_booking_id": row.external_booking_id,
                    "source": source,
                    "data_label": data_label,
                    "booking_date": row.booking_date,
                    "arrival_date": row.arrival_date,
                    "departure_date": row.departure_date,
                    "status": row.status,
                    "room_quantity": row.room_quantity,
                    "adr": row.adr,
                    "currency": hotel.currency,
                    "market_segment": row.market_segment,
                    "room_type": row.room_type,
                    "channel": row.channel,
                }
                for row in new_rows
            ]
            for start in range(0, len(values), INSERT_CHUNK_SIZE):
                session.execute(
                    pg_insert(Booking)
                    .values(values[start : start + INSERT_CHUNK_SIZE])
                    .on_conflict_do_nothing(index_elements=["hotel_id", "external_booking_id"])
                )
    except IntegrityError as exc:
        raise AppError(
            "The import conflicts with existing data. Reload and try again.",
            code="import_conflict",
            status_code=409,
        ) from exc

    record = session.execute(
        select(BookingImport).where(BookingImport.id == import_id)
    ).scalar_one()
    return BookingImportSummary(
        import_id=record.id,
        filename=record.filename,
        source=record.source,
        data_label=record.data_label,
        row_count=record.row_count,
        imported_count=record.imported_count,
        duplicate_count=record.duplicate_count,
        created_at=record.created_at,
    )


def list_imports(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, limit: int = 50
) -> list[BookingImportHistoryItem]:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    records = session.execute(
        select(BookingImport)
        .where(BookingImport.hotel_id == hotel.id)
        .order_by(BookingImport.created_at.desc())
        .limit(limit)
    ).scalars()
    return [
        BookingImportHistoryItem(
            id=record.id,
            filename=record.filename,
            source=record.source,
            data_label=record.data_label,
            row_count=record.row_count,
            imported_count=record.imported_count,
            duplicate_count=record.duplicate_count,
            created_at=record.created_at,
        )
        for record in records
    ]


def list_bookings(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[BookingRow]:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    records = session.execute(
        select(Booking)
        .where(Booking.hotel_id == hotel.id)
        .order_by(Booking.arrival_date.desc(), Booking.external_booking_id)
        .limit(limit)
        .offset(offset)
    ).scalars()
    return [
        BookingRow(
            external_booking_id=record.external_booking_id,
            booking_date=record.booking_date,
            arrival_date=record.arrival_date,
            departure_date=record.departure_date,
            status=record.status,
            room_quantity=record.room_quantity,
            adr=record.adr,
            currency=record.currency,
            market_segment=record.market_segment,
            room_type=record.room_type,
            channel=record.channel,
        )
        for record in records
    ]


def _reservation_summary(record: Booking) -> ReservationSummary:
    return ReservationSummary(
        id=record.id,
        external_booking_id=record.external_booking_id,
        booking_date=record.booking_date,
        arrival_date=record.arrival_date,
        departure_date=record.departure_date,
        status=record.status,
        room_quantity=record.room_quantity,
        adr=record.adr,
        currency=record.currency,
        market_segment=record.market_segment,
        room_type=record.room_type,
        channel=record.channel,
        source=record.source,
        data_label=record.data_label,
        version=record.version,
        created_at=record.created_at,
        updated_at=record.updated_at,
        last_event_source=record.last_event_source,
    )


def _audit_entry(record: BookingAudit) -> ReservationAuditEntry:
    return ReservationAuditEntry(
        id=record.id,
        event_type=record.event_type,
        actor_type=record.actor_type,
        actor_label=record.actor_label,
        summary=record.summary,
        changes=record.changes,
        created_at=record.created_at,
    )


def _write_values(
    payload: ReservationWrite | ReservationUpdate, current: Booking | None
) -> dict[str, str]:
    def value(name: str) -> str:
        candidate = getattr(payload, name, None)
        if candidate is not None:
            return str(candidate)
        if current is None:
            return ""
        return str(getattr(current, name))

    external_id = getattr(payload, "external_booking_id", None) or (
        current.external_booking_id
        if current is not None
        else f"MAN-{uuid.uuid4().hex[:12].upper()}"
    )
    return {
        "booking_id": str(external_id),
        "booking_date": value("booking_date"),
        "arrival_date": value("arrival_date"),
        "departure_date": value("departure_date"),
        "status": value("status"),
        "room_quantity": value("room_quantity"),
        "adr": value("adr"),
        "market_segment": value("market_segment"),
        "room_type": value("room_type"),
        "channel": value("channel"),
    }


def _validate_reservation(
    payload: ReservationWrite | ReservationUpdate, current: Booking | None = None
) -> CanonicalBooking:
    try:
        return validate_booking_values(_write_values(payload, current))
    except ValueError as exc:
        raise AppError(str(exc), code="invalid_reservation", status_code=422) from exc


STATUS_TRANSITIONS: dict[str, set[str]] = {
    "confirmed": {"checked_in", "cancelled", "no_show"},
    "checked_in": {"checked_out", "cancelled"},
    "checked_out": set(),
    "cancelled": set(),
    "no_show": set(),
}
TERMINAL_STATUSES = {"checked_out", "cancelled", "no_show"}


def _assert_transition(current: str, requested: str) -> None:
    if requested == current:
        return
    if requested not in BOOKING_STATUSES:
        raise AppError(
            f"status must be one of: {', '.join(BOOKING_STATUSES)}.",
            code="invalid_status",
            status_code=422,
        )
    if requested not in STATUS_TRANSITIONS.get(current, set()):
        raise AppError(
            f"A {current} reservation cannot transition to {requested}.",
            code="invalid_status_transition",
            status_code=409,
        )


def _audit(
    session: Session,
    *,
    hotel: Hotel,
    booking: Booking,
    profile_id: uuid.UUID,
    event_type: str,
    summary: str,
    changes: dict[str, object] | None = None,
    actor_type: str = "user",
    actor_label: str | None = None,
) -> None:
    session.execute(
        insert(BookingAudit).values(
            id=uuid.uuid4(),
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            booking_id=booking.id,
            event_type=event_type,
            actor_type=actor_type,
            actor_id=profile_id if actor_type == "user" else None,
            actor_label=actor_label,
            summary=summary[:255],
            changes=changes or {},
        )
    )


def _get_reservation(
    session: Session, hotel: Hotel, booking_id: uuid.UUID, *, lock: bool = False
) -> Booking:
    statement = select(Booking).where(Booking.id == booking_id, Booking.hotel_id == hotel.id)
    if lock:
        statement = statement.with_for_update()
    record = session.execute(statement).scalar_one_or_none()
    if record is None:
        raise AppError("Reservation not found.", code="reservation_not_found", status_code=404)
    return record


def list_reservations(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    *,
    search: str | None = None,
    status: str | None = None,
    arrival_from: date | None = None,
    arrival_to: date | None = None,
    page: int = 1,
    page_size: int = 25,
) -> ReservationListResponse:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    conditions = [Booking.hotel_id == hotel.id]
    if search:
        pattern = f"%{search.strip()[:120]}%"
        conditions.append(
            or_(
                Booking.external_booking_id.ilike(pattern),
                Booking.room_type.ilike(pattern),
                Booking.market_segment.ilike(pattern),
                Booking.channel.ilike(pattern),
            )
        )
    if status:
        if status not in BOOKING_STATUSES:
            raise AppError("Unknown reservation status.", code="invalid_status", status_code=422)
        conditions.append(Booking.status == status)
    if arrival_from:
        conditions.append(Booking.arrival_date >= arrival_from)
    if arrival_to:
        conditions.append(Booking.arrival_date <= arrival_to)

    total = session.execute(
        select(func.count()).select_from(Booking).where(*conditions)
    ).scalar_one()
    rows = session.execute(
        select(Booking)
        .where(*conditions)
        .order_by(Booking.arrival_date.desc(), Booking.external_booking_id.asc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).scalars()
    last_sync = session.execute(
        select(func.max(IntegrationEvent.processed_at)).where(
            IntegrationEvent.hotel_id == hotel.id,
            IntegrationEvent.status == "processed",
        )
    ).scalar_one()
    latest_change = session.execute(
        select(func.max(Booking.updated_at)).where(Booking.hotel_id == hotel.id)
    ).scalar_one()
    return ReservationListResponse(
        items=[_reservation_summary(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        last_synchronization_at=last_sync,
        latest_booking_change_at=latest_change,
    )


def get_reservation(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, booking_id: uuid.UUID
) -> ReservationDetail:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    record = _get_reservation(session, hotel, booking_id)
    audits = session.execute(
        select(BookingAudit)
        .where(BookingAudit.booking_id == record.id)
        .order_by(BookingAudit.created_at.desc())
        .limit(100)
    ).scalars()
    summary = _reservation_summary(record)
    return ReservationDetail(**summary.model_dump(), audit=[_audit_entry(row) for row in audits])


def create_reservation(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, payload: ReservationWrite
) -> ReservationDetail:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    canonical = _validate_reservation(payload)
    existing = session.execute(
        select(Booking.id).where(
            Booking.hotel_id == hotel.id,
            Booking.external_booking_id == canonical.external_booking_id,
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            "A reservation with this booking ID already exists.",
            code="duplicate_reservation",
            status_code=409,
        )
    booking_id = uuid.uuid4()
    try:
        session.execute(
            insert(Booking).values(
                id=booking_id,
                organization_id=hotel.organization_id,
                hotel_id=hotel.id,
                import_id=None,
                external_booking_id=canonical.external_booking_id,
                source="manual",
                data_label="uploaded",
                booking_date=canonical.booking_date,
                arrival_date=canonical.arrival_date,
                departure_date=canonical.departure_date,
                status=canonical.status,
                room_quantity=canonical.room_quantity,
                adr=canonical.adr,
                currency=hotel.currency,
                market_segment=canonical.market_segment,
                room_type=canonical.room_type,
                channel=canonical.channel,
            )
        )
    except IntegrityError as exc:
        raise AppError(
            "The reservation conflicts with existing data.",
            code="duplicate_reservation",
            status_code=409,
        ) from exc
    record = _get_reservation(session, hotel, booking_id)
    _audit(
        session,
        hotel=hotel,
        booking=record,
        profile_id=profile_id,
        event_type="created",
        summary="Reservation created manually.",
    )
    return get_reservation(session, hotel, profile_id, booking_id)


def update_reservation(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    booking_id: uuid.UUID,
    payload: ReservationUpdate,
) -> ReservationDetail:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    record = _get_reservation(session, hotel, booking_id, lock=True)
    if record.status in TERMINAL_STATUSES:
        raise AppError(
            "Completed, cancelled, and no-show reservations are preserved and cannot be edited.",
            code="reservation_terminal",
            status_code=409,
        )
    canonical = _validate_reservation(payload, record)
    _assert_transition(record.status, canonical.status)
    candidate = {
        "booking_date": canonical.booking_date,
        "arrival_date": canonical.arrival_date,
        "departure_date": canonical.departure_date,
        "status": canonical.status,
        "room_quantity": canonical.room_quantity,
        "adr": canonical.adr,
        "market_segment": canonical.market_segment,
        "room_type": canonical.room_type,
        "channel": canonical.channel,
    }
    changes: dict[str, object] = {}
    for field, new_value in candidate.items():
        old_value = getattr(record, field)
        if old_value != new_value:
            changes[field] = {
                "from": str(old_value) if old_value is not None else None,
                "to": str(new_value) if new_value is not None else None,
            }
            setattr(record, field, new_value)
    if changes:
        result = session.execute(
            update(Booking)
            .where(Booking.id == record.id, Booking.version == record.version)
            .values(**candidate, version=record.version + 1, updated_at=datetime.now(UTC))
        )
        if result.rowcount != 1:
            raise AppError(
                "The reservation changed concurrently. Reload and try again.",
                code="reservation_conflict",
                status_code=409,
            )
        event_type = "status_changed" if "status" in changes else "updated"
        _audit(
            session,
            hotel=hotel,
            booking=record,
            profile_id=profile_id,
            event_type=event_type,
            summary=(
                f"Reservation status changed to {canonical.status}."
                if event_type == "status_changed"
                else "Reservation details updated."
            ),
            changes=changes,
        )
        session.expire(record)
    return get_reservation(session, hotel, profile_id, booking_id)


def cancel_reservation(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, booking_id: uuid.UUID
) -> ReservationDetail:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    record = _get_reservation(session, hotel, booking_id, lock=True)
    if record.status == "cancelled":
        return get_reservation(session, hotel, profile_id, booking_id)
    if record.status in {"checked_out", "no_show"}:
        raise AppError(
            f"A {record.status} reservation cannot be cancelled.",
            code="invalid_status_transition",
            status_code=409,
        )
    previous = record.status
    session.execute(
        update(Booking)
        .where(Booking.id == record.id, Booking.version == record.version)
        .values(status="cancelled", version=record.version + 1, updated_at=datetime.now(UTC))
    )
    _audit(
        session,
        hotel=hotel,
        booking=record,
        profile_id=profile_id,
        event_type="cancelled",
        summary=f"Reservation cancelled (was {previous}).",
        changes={"status": {"from": previous, "to": "cancelled"}},
    )
    session.expire(record)
    return get_reservation(session, hotel, profile_id, booking_id)


def latest_booking_change_at(session: Session, hotel: Hotel) -> datetime | None:
    return session.execute(
        select(func.max(Booking.updated_at)).where(Booking.hotel_id == hotel.id)
    ).scalar_one()


def analytics(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    start: date,
    end: date,
) -> AnalyticsResponse:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    if start > end:
        raise AppError(
            "start_date must be on or before end_date.",
            code="invalid_date_range",
            status_code=422,
        )
    if (end - start).days + 1 > MAX_ANALYTICS_DAYS:
        raise AppError(
            f"Date ranges are limited to {MAX_ANALYTICS_DAYS} days.",
            code="date_range_too_large",
            status_code=422,
        )

    stays = session.execute(
        select(Booking).where(
            Booking.hotel_id == hotel.id,
            Booking.arrival_date <= end,
            Booking.departure_date > start,
        )
    ).scalars()
    arrivals = session.execute(
        select(Booking).where(
            Booking.hotel_id == hotel.id,
            Booking.arrival_date >= start,
            Booking.arrival_date <= end,
        )
    ).scalars()
    data_labels = session.execute(
        select(Booking.data_label)
        .where(
            Booking.hotel_id == hotel.id,
            Booking.arrival_date <= end,
            Booking.departure_date > start,
        )
        .distinct()
    ).scalars()
    try:
        return calculate_analytics(
            stays,
            arrivals,
            hotel={
                "id": hotel.id,
                "name": hotel.name,
                "timezone": hotel.timezone,
                "room_capacity": hotel.room_capacity,
                "location": hotel.location,
            },
            currency=hotel.currency,
            room_capacity=hotel.room_capacity,
            start=start,
            end=end,
            data_labels=data_labels,
        )
    except MixedCurrencyError as exc:
        raise AppError(str(exc), code="mixed_currency", status_code=409) from exc


def _synthetic_import_ids(session: Session, hotel: Hotel) -> list[uuid.UUID]:
    """Return only imports created by the labelled synthetic sample endpoint."""

    return list(
        session.execute(
            select(BookingImport.id).where(
                BookingImport.hotel_id == hotel.id,
                BookingImport.organization_id == hotel.organization_id,
                BookingImport.data_label == "synthetic",
                BookingImport.source == "synthetic_sample",
            )
        ).scalars()
    )


def _delete_bookings_in_chunks(session: Session, hotel: Hotel, import_ids: list[uuid.UUID]) -> int:
    """Delete only bookings owned by the given imports, in bounded batches."""

    condition = (
        Booking.organization_id == hotel.organization_id,
        Booking.hotel_id == hotel.id,
        Booking.import_id.in_(import_ids),
    )
    total = 0
    while True:
        result = session.execute(
            delete(Booking).where(
                Booking.id.in_(select(Booking.id).where(*condition).limit(DELETE_CHUNK_SIZE))
            )
        )
        deleted = max(0, result.rowcount or 0)
        total += deleted
        if deleted < DELETE_CHUNK_SIZE:
            return total


def _log_replace_stage(stage: str, started_at: float) -> None:
    logger.info(
        "synthetic_replace_stage stage=%s duration_ms=%d",
        stage,
        int((time.perf_counter() - started_at) * 1000),
    )


def replace_synthetic_sample(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    confirm: str,
) -> SyntheticReplaceSummary:
    """Replace only synthetic-sample imports and bookings for one hotel.

    Uploaded bookings are never selected. The whole operation shares the
    request transaction, so a failed replacement rolls back the deletion.
    """

    hotel_service.require_management(session, hotel.organization_id, profile_id)
    if confirm != SYNTHETIC_CONFIRMATION:
        raise AppError(
            f'Type "{SYNTHETIC_CONFIRMATION}" to confirm replacing the synthetic sample.',
            code="confirmation_required",
            status_code=422,
        )

    stage = "select_synthetic_imports"
    started_at = time.perf_counter()
    try:
        import_ids = _synthetic_import_ids(session, hotel)
        _log_replace_stage(stage, started_at)

        deleted_bookings = 0
        deleted_imports = 0
        if import_ids:
            stage = "delete_synthetic_bookings"
            started_at = time.perf_counter()
            deleted_bookings = _delete_bookings_in_chunks(session, hotel, import_ids)
            _log_replace_stage(stage, started_at)

            stage = "delete_synthetic_imports"
            started_at = time.perf_counter()
            result = session.execute(
                delete(BookingImport).where(
                    BookingImport.organization_id == hotel.organization_id,
                    BookingImport.hotel_id == hotel.id,
                    BookingImport.id.in_(import_ids),
                    BookingImport.data_label == "synthetic",
                    BookingImport.source == "synthetic_sample",
                )
            )
            deleted_imports = max(0, result.rowcount or 0)
            _log_replace_stage(stage, started_at)

        stage = "generate_synthetic_sample"
        started_at = time.perf_counter()
        content = generate_sample_csv(currency=hotel.currency, room_capacity=hotel.room_capacity)
        _log_replace_stage(stage, started_at)

        stage = "import_synthetic_sample"
        started_at = time.perf_counter()
        import_summary = import_bookings(
            session,
            hotel,
            profile_id,
            content,
            SAMPLE_FILENAME,
            source="synthetic_sample",
            data_label="synthetic",
        )
        _log_replace_stage(stage, started_at)
    except SQLAlchemyError as exc:
        logger.error(
            "synthetic_replace_failed stage=%s sqlstate=%s error_type=%s",
            stage,
            sqlstate_from(exc),
            type(exc).__name__,
        )
        raise

    return SyntheticReplaceSummary(
        deleted_bookings=deleted_bookings,
        deleted_imports=deleted_imports,
        import_summary=import_summary,
    )


def _safe_filename(filename: str) -> str:
    name = os.path.basename(filename or "bookings.csv").strip() or "bookings.csv"
    return name[:255]
