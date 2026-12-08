from __future__ import annotations

from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from app.modules.bookings.analytics import MixedCurrencyError, calculate_analytics


def booking(
    *,
    arrival: date,
    departure: date,
    status: str,
    rooms: int = 1,
    adr: str = "100.00",
    currency: str = "EUR",
    segment: str = "Leisure",
    channel: str = "Direct",
    booked: date | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        external_booking_id=f"{arrival}-{status}-{rooms}",
        booking_date=booked or arrival,
        arrival_date=arrival,
        departure_date=departure,
        status=status,
        room_quantity=rooms,
        adr=Decimal(adr),
        currency=currency,
        market_segment=segment,
        room_type="Standard",
        channel=channel,
    )


def calculate(
    bookings,
    arrivals,
    start=date(2026, 1, 1),
    end=date(2026, 1, 2),
    capacity=10,
    as_of=date(2026, 12, 7),
    data_labels=(),
):
    return calculate_analytics(
        bookings,
        arrivals,
        hotel={"id": "hotel", "name": "Harbor", "timezone": "Europe/London"},
        currency="EUR",
        room_capacity=capacity,
        start=start,
        end=end,
        as_of=as_of,
        data_labels=data_labels,
    )


def test_realized_and_booked_metrics_are_separate():
    realized = booking(
        arrival=date(2026, 1, 1),
        departure=date(2026, 1, 3),
        status="checked_out",
        rooms=2,
    )
    confirmed = booking(
        arrival=date(2026, 1, 1),
        departure=date(2026, 1, 3),
        status="confirmed",
        rooms=1,
    )
    cancelled = booking(
        arrival=date(2026, 1, 1),
        departure=date(2026, 1, 2),
        status="cancelled",
        rooms=5,
    )
    no_show = booking(
        arrival=date(2026, 1, 2),
        departure=date(2026, 1, 3),
        status="no_show",
        rooms=5,
    )

    result = calculate(
        [realized, confirmed, cancelled, no_show],
        [realized, confirmed, cancelled, no_show],
    )

    assert result.kpis.realized.room_nights == 4
    assert result.kpis.realized.room_revenue == 400
    assert result.kpis.realized.occupancy == 0.2
    assert result.kpis.realized.adr == 100
    assert result.kpis.realized.revpar == 20

    assert result.kpis.booked.room_nights == 6
    assert result.kpis.booked.room_revenue == 600
    assert result.kpis.booked.occupancy == 0.3
    assert result.kpis.booked.adr == 100

    assert result.kpis.booking_volume == 4
    assert result.kpis.cancelled_bookings == 1
    assert result.kpis.no_show_bookings == 1
    assert result.kpis.cancellation_rate == 0.25
    assert result.kpis.no_show_rate == 0.25

    leisure = next(row for row in result.market_segments if row.key == "Leisure")
    assert leisure.booking_count == 2
    assert leisure.room_nights == 6
    assert leisure.room_revenue == 600


def test_stays_are_clipped_to_the_reporting_range():
    crossing = booking(
        arrival=date(2025, 12, 30),
        departure=date(2026, 1, 4),
        status="checked_out",
        rooms=2,
        adr="50.00",
    )

    result = calculate([crossing], [crossing], start=date(2026, 1, 1), end=date(2026, 1, 2))

    assert result.kpis.realized.room_nights == 4
    assert result.kpis.realized.room_revenue == 200
    assert result.days == 2


def test_daily_and_monthly_trends_are_produced():
    stay = booking(
        arrival=date(2026, 1, 31),
        departure=date(2026, 2, 2),
        status="checked_out",
        rooms=2,
    )

    result = calculate([stay], [stay], start=date(2026, 1, 31), end=date(2026, 2, 1))

    assert len(result.daily) == 2
    assert [point.date for point in result.daily] == [date(2026, 1, 31), date(2026, 2, 1)]
    assert [point.month for point in result.monthly] == ["2026-01", "2026-02"]
    assert result.daily[0].realized_room_nights == 2


def test_lead_time_and_length_of_stay_ignore_cancelled_bookings():
    active = booking(
        arrival=date(2026, 1, 2),
        departure=date(2026, 1, 5),
        status="confirmed",
        booked=date(2025, 12, 23),
    )
    cancelled = booking(
        arrival=date(2026, 1, 1),
        departure=date(2026, 1, 2),
        status="cancelled",
        booked=date(2025, 12, 30),
    )

    result = calculate([active, cancelled], [active, cancelled])

    assert result.kpis.average_lead_time_days == 10
    assert result.kpis.average_length_of_stay_nights == 3


def test_mixed_currencies_are_rejected():
    eur = booking(arrival=date(2026, 1, 1), departure=date(2026, 1, 2), status="checked_out")
    usd = booking(
        arrival=date(2026, 1, 1),
        departure=date(2026, 1, 2),
        status="checked_out",
        currency="USD",
    )

    with pytest.raises(MixedCurrencyError):
        calculate([eur, usd], [eur, usd])


def test_empty_data_returns_zero_metrics_without_inventing_results():
    result = calculate([], [])

    assert result.kpis.realized.room_revenue == 0
    assert result.kpis.booked.room_revenue == 0
    assert result.kpis.booking_volume == 0
    assert result.daily[0].realized_occupancy == 0
    assert result.market_segments == []


def test_future_and_current_nights_are_booked_but_not_realized():
    in_house = booking(
        arrival=date(2026, 12, 5),
        departure=date(2026, 12, 9),
        status="checked_in",
        rooms=2,
    )

    result = calculate(
        [in_house],
        [in_house],
        start=date(2026, 12, 5),
        end=date(2026, 12, 8),
        capacity=10,
        as_of=date(2026, 12, 7),
    )

    # Nights on 5 and 6 December are consumed; 7 and 8 December remain booked.
    assert result.kpis.realized.room_nights == 4
    assert result.kpis.realized.room_revenue == 400
    assert result.kpis.realized.available_room_nights == 20
    assert result.kpis.realized.occupancy == 0.2
    assert result.kpis.booked.room_nights == 8
    assert result.daily[-1].realized_room_nights == 0
    assert result.daily[-1].booked_room_nights == 2


def test_fully_future_range_has_no_realized_denominator():
    future = booking(
        arrival=date(2026, 12, 8),
        departure=date(2026, 12, 10),
        status="confirmed",
        rooms=2,
    )

    result = calculate(
        [future],
        [future],
        start=date(2026, 12, 8),
        end=date(2026, 12, 9),
        capacity=10,
        as_of=date(2026, 12, 7),
    )

    assert result.kpis.realized.room_nights == 0
    assert result.kpis.realized.available_room_nights == 0
    assert result.kpis.realized.occupancy == 0
    assert result.kpis.booked.room_nights == 4
    assert result.monthly[0].realized_occupancy == 0


def test_data_labels_are_returned_for_provenance():
    result = calculate([], [], data_labels=["synthetic", "uploaded", "synthetic"])

    assert result.data_labels == ["synthetic", "uploaded"]
