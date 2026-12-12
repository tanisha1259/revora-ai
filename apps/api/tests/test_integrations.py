from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.errors import AppError
from app.modules.bookings.schemas import BookingEventV1
from app.modules.integrations import service
from app.modules.integrations.service import event_decision, hash_key

HOTEL = SimpleNamespace(id="hotel-1", organization_id="org-1", currency="EUR")
CREDENTIAL = SimpleNamespace(
    id="credential-1", name="PMS", hotel_id="hotel-1", organization_id="org-1"
)
LATER = datetime(2026, 6, 10, 12, 0, tzinfo=UTC)
EARLIER = datetime(2026, 6, 10, 10, 0, tzinfo=UTC)


def event(**overrides: object) -> BookingEventV1:
    values = {
        "event_id": "evt-1",
        "event_type": "booking.created",
        "event_timestamp": LATER,
        "source": "Demo PMS",
        "external_booking_id": "B-1",
        "booking_date": "2026-06-01",
        "arrival_date": "2026-06-10",
        "departure_date": "2026-06-12",
        "status": "confirmed",
        "room_quantity": 2,
        "adr": "150.00",
        "market_segment": "Leisure",
        "room_type": "Deluxe",
        "channel": "Direct",
    }
    values.update(overrides)
    return BookingEventV1(**values)


def test_hash_key_is_sha256_and_stable():
    first = hash_key("rvr_demo_secret")
    assert first == hash_key("rvr_demo_secret")
    assert len(first) == 64
    assert first != hash_key("rvr_other_secret")


def test_duplicate_events_short_circuit_before_writes():
    assert (
        event_decision(
            event_exists=True,
            booking_exists=True,
            booking_source="integration",
            event_timestamp=LATER,
            last_event_timestamp=EARLIER,
            event_type="booking.updated",
        )
        == "duplicate"
    )


def test_older_events_are_stale():
    assert (
        event_decision(
            event_exists=False,
            booking_exists=True,
            booking_source="integration",
            event_timestamp=EARLIER,
            last_event_timestamp=LATER,
            event_type="booking.updated",
        )
        == "stale"
    )


def test_equal_timestamps_are_applied():
    assert (
        event_decision(
            event_exists=False,
            booking_exists=True,
            booking_source="integration",
            event_timestamp=LATER,
            last_event_timestamp=LATER,
            event_type="booking.updated",
        )
        == "process"
    )


def test_csv_and_synthetic_bookings_are_never_overwritten():
    for source in ("csv_upload", "synthetic_sample"):
        assert (
            event_decision(
                event_exists=False,
                booking_exists=True,
                booking_source=source,
                event_timestamp=LATER,
                last_event_timestamp=None,
                event_type="booking.updated",
            )
            == "source_conflict"
        )


def test_updates_before_creates_safely_upsert():
    assert (
        event_decision(
            event_exists=False,
            booking_exists=False,
            booking_source=None,
            event_timestamp=LATER,
            last_event_timestamp=None,
            event_type="booking.updated",
        )
        == "process"
    )


def test_cancellations_require_an_existing_booking():
    assert (
        event_decision(
            event_exists=False,
            booking_exists=False,
            booking_source=None,
            event_timestamp=LATER,
            last_event_timestamp=None,
            event_type="booking.cancelled",
        )
        == "cancel_missing"
    )


def test_unknown_event_type_is_rejected_before_database_work():
    with pytest.raises(AppError) as error:
        service.process_event(object(), HOTEL, CREDENTIAL, event(event_type="booking.sideways"))
    assert error.value.code == "invalid_event_type"
    assert error.value.status_code == 422


def test_credential_must_match_the_hotel():
    wrong = SimpleNamespace(
        id="credential-2", name="Other", hotel_id="hotel-2", organization_id="org-1"
    )
    with pytest.raises(AppError) as error:
        service.process_event(object(), HOTEL, wrong, event())
    assert error.value.code == "credential_hotel_mismatch"
    assert error.value.status_code == 403


def test_event_payload_requires_core_fields():
    with pytest.raises(ValidationError):
        BookingEventV1(
            **{
                "event_id": "evt-1",
                "event_type": "booking.created",
                "event_timestamp": LATER,
                "source": "Demo PMS",
                "external_booking_id": "B-1",
                "booking_date": "2026-06-10",
                "arrival_date": "2026-06-10",
                "departure_date": "2026-06-10",
                "status": "confirmed",
                "room_quantity": 2,
                "adr": "150.00",
                "market_segment": "Leisure",
                "room_type": "Deluxe",
            }
        )
