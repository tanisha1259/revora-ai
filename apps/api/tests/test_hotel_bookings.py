from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from app.core.errors import AppError, sqlstate_from
from app.modules.bookings import service as booking_service
from app.modules.bookings.csv_import import CANONICAL_HEADERS, parse_booking_csv
from app.modules.bookings.schemas import BookingImportSummary
from app.modules.bookings.synthetic import MAX_SAMPLE_ROWS, generate_sample_csv
from app.modules.hotels import service as hotel_service
from app.modules.hotels.schemas import HotelCreate

HOTEL_ID = uuid.uuid4()
ORG_ID = uuid.uuid4()
USER_ID = uuid.uuid4()
HEADER = ",".join(CANONICAL_HEADERS)
ROW = "B-1,2026-01-02,2026-02-10,2026-02-13,confirmed,2,145.50,Leisure,Deluxe,Direct"


def hotel() -> SimpleNamespace:
    return SimpleNamespace(
        id=HOTEL_ID,
        organization_id=ORG_ID,
        currency="EUR",
        name="Harbor",
        timezone="Europe/London",
        room_capacity=100,
        location="London",
    )


def test_hotel_schema_normalizes_currency_and_rejects_bad_timezone():
    payload = HotelCreate(
        organization_id=ORG_ID,
        name="  Harbor   House ",
        location=" London ",
        timezone="Europe/London",
        currency="eur",
        room_capacity=120,
    )
    assert payload.name == "Harbor House"
    assert payload.currency == "EUR"

    with pytest.raises(ValidationError):
        HotelCreate(
            organization_id=ORG_ID,
            name="Harbor",
            location="London",
            timezone="Mars/Olympus",
            currency="EUR",
            room_capacity=120,
        )


def test_hotel_schema_accepts_searchable_iana_timezones():
    payload = HotelCreate(
        organization_id=ORG_ID,
        name="Harbor",
        location="Kolkata",
        timezone="Asia/Kolkata",
        currency="INR",
        room_capacity=80,
    )

    assert payload.timezone == "Asia/Kolkata"


def test_management_roles_are_enforced(monkeypatch):
    monkeypatch.setattr(hotel_service, "membership_role", lambda *args: "analyst")
    with pytest.raises(AppError) as error:
        hotel_service.require_management(object(), ORG_ID, USER_ID)
    assert error.value.status_code == 403
    assert error.value.code == "forbidden"

    monkeypatch.setattr(hotel_service, "membership_role", lambda *args: "owner")
    assert hotel_service.require_management(object(), ORG_ID, USER_ID) == "owner"

    monkeypatch.setattr(hotel_service, "membership_role", lambda *args: "admin")
    assert hotel_service.require_management(object(), ORG_ID, USER_ID) == "admin"


def test_non_member_cannot_read_hotels(monkeypatch):
    monkeypatch.setattr(hotel_service, "membership_role", lambda *args: None)
    with pytest.raises(AppError) as error:
        hotel_service.require_member(object(), ORG_ID, USER_ID)
    assert error.value.status_code == 404


def test_preview_counts_existing_duplicates(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_member", lambda *args: "owner")
    monkeypatch.setattr(booking_service, "_existing_booking_ids", lambda *args: {"B-1"})
    content = f"{HEADER}\n{ROW}\n{ROW.replace('B-1', 'B-2')}\n".encode()

    result = booking_service.preview_bookings(object(), hotel(), USER_ID, content, "bookings.csv")

    assert result.row_count == 2
    assert result.valid_count == 1
    assert result.duplicate_count == 1
    assert result.sample[0].external_booking_id == "B-2"


def test_duplicate_import_file_is_rejected(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_member", lambda *args: "owner")
    monkeypatch.setattr(hotel_service, "membership_role", lambda *args: "owner")

    class ExistingImportSession:
        def execute(self, statement):
            return SimpleNamespace(scalar_one_or_none=lambda: uuid.uuid4())

    with pytest.raises(AppError) as error:
        booking_service.import_bookings(
            ExistingImportSession(),
            hotel(),
            USER_ID,
            f"{HEADER}\n{ROW}\n".encode(),
            "bookings.csv",
            source="csv_upload",
            data_label="uploaded",
        )

    assert error.value.status_code == 409
    assert error.value.code == "duplicate_import"


def test_viewer_cannot_import(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_member", lambda *args: "viewer")
    monkeypatch.setattr(hotel_service, "membership_role", lambda *args: "viewer")

    with pytest.raises(AppError) as error:
        booking_service.import_bookings(
            object(),
            hotel(),
            USER_ID,
            f"{HEADER}\n{ROW}\n".encode(),
            "bookings.csv",
            source="csv_upload",
            data_label="uploaded",
        )

    assert error.value.status_code == 403


def test_synthetic_sample_is_reproducible_and_covers_two_years():
    as_of = date(2026, 12, 7)
    first = generate_sample_csv(as_of)
    second = generate_sample_csv(as_of)

    assert first == second
    parsed = parse_booking_csv(first)
    assert parsed.errors == []
    assert len(parsed.rows) > 1000
    assert max(row.arrival_date for row in parsed.rows) - min(
        row.arrival_date for row in parsed.rows
    ) >= timedelta(days=730)
    statuses = {row.status for row in parsed.rows}
    assert "cancelled" in statuses
    assert "checked_out" in statuses
    assert "confirmed" in statuses


def test_synthetic_sample_uses_currency_capacity_and_seasonality():
    as_of = date(2026, 12, 7)
    small = parse_booking_csv(generate_sample_csv(as_of, currency="INR", room_capacity=20))
    large = parse_booking_csv(generate_sample_csv(as_of, currency="INR", room_capacity=300))

    assert small.errors == []
    assert large.errors == []
    assert len(large.rows) > len(small.rows)
    assert len(large.rows) <= MAX_SAMPLE_ROWS
    assert all(3000 <= float(row.adr) <= 40000 for row in large.rows)

    december = [
        row for row in large.rows if row.arrival_date.year == 2025 and row.arrival_date.month == 12
    ]
    february = [
        row for row in large.rows if row.arrival_date.year == 2026 and row.arrival_date.month == 2
    ]
    assert sum(float(row.adr) for row in december) / len(december) > sum(
        float(row.adr) for row in february
    ) / len(february)


def test_recent_bookings_apply_limit_and_offset(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_member", lambda *args: "owner")

    class EmptySession:
        def __init__(self):
            self.statement = None

        def execute(self, statement):
            self.statement = statement
            return SimpleNamespace(scalars=lambda: [])

    session = EmptySession()
    assert booking_service.list_bookings(session, hotel(), USER_ID, limit=15, offset=30) == []
    compiled = str(
        session.statement.compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )
    assert "LIMIT 15" in compiled
    assert "OFFSET 30" in compiled


def test_replace_synthetic_sample_requires_exact_confirmation(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_management", lambda *args: "owner")

    with pytest.raises(AppError) as error:
        booking_service.replace_synthetic_sample(object(), hotel(), USER_ID, confirm="DELETE")

    assert error.value.status_code == 422
    assert error.value.code == "confirmation_required"


def test_replace_synthetic_sample_deletes_only_synthetic_imports(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_management", lambda *args: "owner")
    monkeypatch.setattr(booking_service, "_synthetic_import_ids", lambda *args: [uuid.uuid4()])
    captured: dict[str, object] = {}
    summary = BookingImportSummary(
        import_id=uuid.uuid4(),
        filename="revora-synthetic-bookings.csv",
        source="synthetic_sample",
        data_label="synthetic",
        row_count=100,
        imported_count=100,
        duplicate_count=0,
        created_at=datetime(2026, 12, 7),
    )
    monkeypatch.setattr(booking_service, "import_bookings", lambda *args, **kwargs: summary)

    def fake_generate(**kwargs):
        captured.update(kwargs)
        return b"sample"

    monkeypatch.setattr(booking_service, "generate_sample_csv", fake_generate)

    class Result:
        def __init__(self, rowcount):
            self.rowcount = rowcount

    class Session:
        def __init__(self):
            self.calls = 0

        def execute(self, statement):
            self.calls += 1
            return Result(10 if self.calls == 1 else 1)

    session = Session()
    result = booking_service.replace_synthetic_sample(
        session, hotel(), USER_ID, confirm="DELETE SYNTHETIC"
    )

    assert captured == {"currency": "EUR", "room_capacity": 100}
    assert session.calls == 2
    assert result.deleted_bookings == 10
    assert result.deleted_imports == 1
    assert result.import_summary.imported_count == 100


def test_delete_bookings_in_chunks_stops_after_a_short_batch():
    class Result:
        def __init__(self, rowcount):
            self.rowcount = rowcount

    class Session:
        def __init__(self):
            self.calls = 0

        def execute(self, statement):
            self.calls += 1
            return Result(booking_service.DELETE_CHUNK_SIZE if self.calls == 1 else 5)

    session = Session()
    deleted = booking_service._delete_bookings_in_chunks(session, hotel(), [uuid.uuid4()])

    assert deleted == booking_service.DELETE_CHUNK_SIZE + 5
    assert session.calls == 2


def test_sqlstate_from_reads_nested_database_errors():
    class Wrapped(Exception):
        sqlstate = "57014"

    exc = SQLAlchemyError("cancelled")
    exc.orig = Wrapped()

    assert sqlstate_from(exc) == "57014"
    assert sqlstate_from(ValueError("plain")) is None


def test_replace_logs_stage_and_sqlstate_without_leaking_details(monkeypatch, caplog):
    monkeypatch.setattr(hotel_service, "require_management", lambda *args: "owner")
    monkeypatch.setattr(booking_service, "_synthetic_import_ids", lambda *args: [])

    class Timeout(Exception):
        sqlstate = "57014"

    def fail(*args, **kwargs):
        exc = SQLAlchemyError("cancelled statement")
        exc.orig = Timeout()
        raise exc

    monkeypatch.setattr(booking_service, "import_bookings", fail)

    caplog.set_level(logging.ERROR, logger="app.modules.bookings.service")
    with pytest.raises(SQLAlchemyError):
        booking_service.replace_synthetic_sample(
            object(), hotel(), USER_ID, confirm="DELETE SYNTHETIC"
        )

    message = caplog.text
    assert "synthetic_replace_failed" in message
    assert "stage=import_synthetic_sample" in message
    assert "sqlstate=57014" in message
    assert "cancelled statement" not in message
