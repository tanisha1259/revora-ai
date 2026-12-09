"""Model run locking and freshness checks."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.bookings.models import Booking

STALE_AFTER_DAYS = 3


def hotel_today(timezone: str) -> date:
    """Use the hotel's local date, falling back to the server date if unknown."""

    try:
        return datetime.now(ZoneInfo(timezone)).date()
    except (ZoneInfoNotFoundError, ValueError):
        return date.today()


def acquire_training_lock(session: Session, hotel_id: uuid.UUID, kind: str) -> None:
    """Fail fast when another training run holds the hotel/kind lock."""

    key = f"{kind}:{hotel_id}"
    locked = session.execute(
        text("SELECT pg_try_advisory_xact_lock(hashtext(:key))"), {"key": key}
    ).scalar()
    if not locked:
        raise AppError(
            "A training run is already in progress for this hotel.",
            code="training_in_progress",
            status_code=409,
        )


def acquire_run_lock(session: Session, hotel_id: uuid.UUID, kind: str, label: str) -> None:
    """Fail fast when another run of the same kind holds the hotel lock."""

    key = f"{kind}:{hotel_id}"
    locked = session.execute(
        text("SELECT pg_try_advisory_xact_lock(hashtext(:key))"), {"key": key}
    ).scalar()
    if not locked:
        raise AppError(
            f"A {label} is already in progress for this hotel.",
            code="run_in_progress",
            status_code=409,
        )


def freshness(
    session: Session,
    hotel_id: uuid.UUID,
    created_at: datetime,
    training_cutoff: date,
    as_of: date,
) -> tuple[bool, str | None]:
    """Return whether a run predates newer data or the training cutoff."""

    latest_import = session.execute(
        select(func.max(Booking.created_at)).where(Booking.hotel_id == hotel_id)
    ).scalar()
    if latest_import is not None and latest_import > created_at:
        return True, "Bookings were imported after this model was trained."
    if training_cutoff < as_of - timedelta(days=STALE_AFTER_DAYS):
        return True, "The training cutoff is more than three days old."
    return False, None
