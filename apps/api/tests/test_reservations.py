from __future__ import annotations

import json
import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.errors import AppError
from app.modules.bookings import service
from app.modules.bookings.schemas import (
    ReservationSummary,
    ReservationUpdate,
    ReservationWrite,
)
from app.modules.bookings.service import STATUS_TRANSITIONS, _assert_transition
from app.modules.hotels import service as hotel_service

HOTEL = SimpleNamespace(
    id="hotel-1",
    organization_id="org-1",
    currency="EUR",
    name="Harbor",
    timezone="Europe/Lisbon",
    room_capacity=100,
    location="Lisbon",
)


def reservation(**overrides: object) -> ReservationWrite:
    values = {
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
    return ReservationWrite(**values)


def test_valid_status_transitions():
    assert STATUS_TRANSITIONS["confirmed"] == {"checked_in", "cancelled", "no_show"}
    assert STATUS_TRANSITIONS["checked_in"] == {"checked_out", "cancelled"}
    assert STATUS_TRANSITIONS["checked_out"] == set()
    assert STATUS_TRANSITIONS["cancelled"] == set()
    assert STATUS_TRANSITIONS["no_show"] == set()
    _assert_transition("confirmed", "checked_in")
    _assert_transition("confirmed", "cancelled")
    _assert_transition("checked_in", "checked_out")
    _assert_transition("cancelled", "cancelled")


def test_invalid_status_transition_is_rejected():
    with pytest.raises(AppError) as error:
        _assert_transition("checked_out", "confirmed")
    assert error.value.code == "invalid_status_transition"
    assert error.value.status_code == 409


def test_unknown_status_is_rejected():
    with pytest.raises(AppError) as error:
        _assert_transition("confirmed", "waitlisted")
    assert error.value.code == "invalid_status"


def test_manual_reservation_validation_reuses_csv_rules():
    canonical = service._validate_reservation(reservation())
    assert canonical.external_booking_id == "B-1"
    assert canonical.room_quantity == 2

    with pytest.raises(AppError) as error:
        service._validate_reservation(reservation(departure_date="2026-06-10"))
    assert error.value.code == "invalid_reservation"


def test_partial_update_keeps_existing_values():
    current = SimpleNamespace(
        external_booking_id="B-9",
        booking_date=__import__("datetime").date(2026, 6, 1),
        arrival_date=__import__("datetime").date(2026, 6, 5),
        departure_date=__import__("datetime").date(2026, 6, 7),
        status="confirmed",
        room_quantity=1,
        adr=__import__("decimal").Decimal("120.00"),
        market_segment="Leisure",
        room_type="Standard",
        channel="Direct",
    )
    canonical = service._validate_reservation(ReservationUpdate(room_quantity=3), current)
    assert canonical.room_quantity == 3
    assert canonical.external_booking_id == "B-9"


def test_create_requires_management(monkeypatch):
    def deny(*_args):
        raise AppError(
            "Only organization owners and admins can manage hotels.",
            code="forbidden",
            status_code=403,
        )

    monkeypatch.setattr(hotel_service, "require_management", deny)
    with pytest.raises(AppError) as error:
        service.create_reservation(object(), HOTEL, "user-1", reservation())
    assert error.value.status_code == 403


def test_terminal_reservations_cannot_be_edited(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_management", lambda *args: "owner")
    monkeypatch.setattr(
        service,
        "_get_reservation",
        lambda *args, **kwargs: SimpleNamespace(status="checked_out"),
    )
    with pytest.raises(AppError) as error:
        service.update_reservation(
            object(), HOTEL, "user-1", "booking-1", ReservationUpdate(room_quantity=2)
        )
    assert error.value.code == "reservation_terminal"


def test_terminal_reservations_cannot_be_cancelled(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_management", lambda *args: "owner")
    monkeypatch.setattr(
        service,
        "_get_reservation",
        lambda *args, **kwargs: SimpleNamespace(status="no_show"),
    )
    with pytest.raises(AppError) as error:
        service.cancel_reservation(object(), HOTEL, "user-1", "booking-1")
    assert error.value.code == "invalid_status_transition"


@pytest.mark.parametrize("adr", ["10000.00", "9999.99", "1234.56"])
def test_create_reservation_preserves_adr_exactly(adr):
    canonical = service._validate_reservation(reservation(adr=adr))
    assert canonical.adr == Decimal(adr)
    assert str(canonical.adr) == adr


@pytest.mark.parametrize("adr", ["10000.00", "9999.99", "1234.56"])
def test_update_reservation_preserves_adr_exactly(adr):
    current = SimpleNamespace(
        external_booking_id="B-9",
        booking_date=date(2026, 6, 1),
        arrival_date=date(2026, 6, 5),
        departure_date=date(2026, 6, 7),
        status="confirmed",
        room_quantity=1,
        adr=Decimal("150.00"),
        market_segment="Leisure",
        room_type="Standard",
        channel="Direct",
    )
    canonical = service._validate_reservation(ReservationUpdate(adr=adr), current)
    assert canonical.adr == Decimal(adr)
    assert str(canonical.adr) == adr


@pytest.mark.parametrize("adr", ["9999.999", "-0.01", "10000000000.00"])
def test_reservation_adr_rejects_sub_cent_negative_and_oversized(adr):
    with pytest.raises(ValidationError):
        reservation(adr=adr)


def test_reservation_json_serializes_adr_as_decimal_string():
    canonical = service._validate_reservation(reservation(adr="10000.00"))
    now = datetime.now(UTC)
    summary = ReservationSummary(
        id=uuid.uuid4(),
        source="manual",
        data_label="uploaded",
        version=1,
        created_at=now,
        updated_at=now,
        last_event_source=None,
        currency="EUR",
        external_booking_id=canonical.external_booking_id,
        booking_date=canonical.booking_date,
        arrival_date=canonical.arrival_date,
        departure_date=canonical.departure_date,
        status=canonical.status,
        room_quantity=canonical.room_quantity,
        adr=canonical.adr,
        market_segment=canonical.market_segment,
        room_type=canonical.room_type,
        channel=canonical.channel,
    )

    rendered = json.loads(json.dumps(summary.model_dump(mode="json")))
    assert rendered["adr"] == "10000.00"
