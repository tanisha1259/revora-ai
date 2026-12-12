from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace

from app.modules.bookings.freshness import data_freshness

HOTEL = SimpleNamespace(id="hotel-1", organization_id="org-1")


class FakeResult:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    def __init__(self, values):
        self.values = iter(values)

    def execute(self, _statement):
        return FakeResult(next(self.values))


def stamp(day: int) -> datetime:
    return datetime(2026, 6, day, 12, 0, tzinfo=UTC)


def test_freshness_flags_runs_older_than_latest_booking_change():
    # booking max, forecast, cancellation, pricing
    session = FakeSession([stamp(20), stamp(10), stamp(12), stamp(15)])
    result = data_freshness(session, HOTEL)

    assert result.bookings_newer_than_forecast is True
    assert result.bookings_newer_than_cancellation is True
    assert result.bookings_newer_than_pricing is True
    assert result.latest_booking_change_at == stamp(20)


def test_freshness_is_false_without_a_booking_change():
    session = FakeSession([None, stamp(10), stamp(12), stamp(15)])
    result = data_freshness(session, HOTEL)

    assert result.bookings_newer_than_forecast is False
    assert result.bookings_newer_than_cancellation is False
    assert result.bookings_newer_than_pricing is False


def test_freshness_is_false_when_runs_are_current():
    session = FakeSession([stamp(5), stamp(10), stamp(12), stamp(15)])
    result = data_freshness(session, HOTEL)

    assert result.bookings_newer_than_forecast is False
    assert result.bookings_newer_than_cancellation is False
    assert result.bookings_newer_than_pricing is False
