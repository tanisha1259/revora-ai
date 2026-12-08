"""Deterministic revenue analytics from canonical bookings."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from app.modules.bookings.schemas import (
    AnalyticsKpis,
    AnalyticsResponse,
    BreakdownRow,
    MetricSet,
    MonthlyPoint,
    TrendPoint,
)

ACTIVE_STATUSES = {"confirmed", "checked_in", "checked_out"}
REALIZED_STATUSES = {"checked_in", "checked_out"}


class BookingLike(Protocol):
    external_booking_id: str
    booking_date: date
    arrival_date: date
    departure_date: date
    status: str
    room_quantity: int
    adr: Decimal
    currency: str
    market_segment: str
    room_type: str
    channel: str


class MixedCurrencyError(ValueError):
    """Bookings in the requested range use more than the hotel currency."""


def _zero() -> dict[str, Decimal]:
    return {"nights": Decimal(0), "revenue": Decimal(0)}


def _rate(numerator: Decimal, denominator: Decimal) -> float:
    return float(numerator / denominator) if denominator else 0.0


def _metric_set(nights: Decimal, revenue: Decimal, available: Decimal) -> MetricSet:
    return MetricSet(
        occupancy=round(_rate(nights, available), 4),
        adr=round(_rate(revenue, nights), 2),
        revpar=round(_rate(revenue, available), 2),
        room_revenue=round(float(revenue), 2),
        room_nights=round(float(nights), 2),
        available_room_nights=round(float(available), 2),
    )


def _days(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def calculate_analytics(
    bookings: Iterable[BookingLike],
    arrivals: Iterable[BookingLike],
    *,
    hotel: dict[str, object],
    currency: str,
    room_capacity: int,
    start: date,
    end: date,
    as_of: date | None = None,
    data_labels: Iterable[str] = (),
) -> AnalyticsResponse:
    realized_through = as_of or date.today()
    days = _days(start, end)
    daily = {day: {"realized": _zero(), "booked": _zero()} for day in days}
    segments: dict[str, dict[str, Decimal | int]] = defaultdict(
        lambda: {"booking_count": 0, "nights": Decimal(0), "revenue": Decimal(0)}
    )
    channels: dict[str, dict[str, Decimal | int]] = defaultdict(
        lambda: {"booking_count": 0, "nights": Decimal(0), "revenue": Decimal(0)}
    )

    for booking in bookings:
        if booking.currency != currency:
            raise MixedCurrencyError(
                "Bookings in this range use more than one currency; "
                "mixed currencies cannot be aggregated."
            )
        if booking.status not in ACTIVE_STATUSES:
            continue

        night = max(booking.arrival_date, start)
        last_night = min(booking.departure_date, end + timedelta(days=1))
        rooms = Decimal(booking.room_quantity)
        revenue_per_night = booking.adr * rooms
        eligible_for_realization = booking.status in REALIZED_STATUSES

        while night < last_night:
            bucket = daily[night]
            bucket["booked"]["nights"] += rooms
            bucket["booked"]["revenue"] += revenue_per_night
            if eligible_for_realization and night < realized_through:
                bucket["realized"]["nights"] += rooms
                bucket["realized"]["revenue"] += revenue_per_night
            night += timedelta(days=1)

        stay_nights = (last_night - max(booking.arrival_date, start)).days
        for target, key in (
            (segments, booking.market_segment),
            (channels, booking.channel),
        ):
            target[key]["booking_count"] += 1
            target[key]["nights"] += rooms * stay_nights
            target[key]["revenue"] += revenue_per_night * stay_nights

    arrivals_list = list(arrivals)
    active_arrivals = [
        booking
        for booking in arrivals_list
        if booking.status in ACTIVE_STATUSES and booking.currency == currency
    ]
    for booking in arrivals_list:
        if booking.currency != currency:
            raise MixedCurrencyError(
                "Bookings in this range use more than one currency; "
                "mixed currencies cannot be aggregated."
            )

    available_per_day = Decimal(room_capacity)
    available = available_per_day * len(days)
    realized_days = sum(1 for day in days if day < realized_through)
    realized_available = available_per_day * realized_days
    realized_nights = sum((daily[day]["realized"]["nights"] for day in days), Decimal(0))
    realized_revenue = sum((daily[day]["realized"]["revenue"] for day in days), Decimal(0))
    booked_nights = sum((daily[day]["booked"]["nights"] for day in days), Decimal(0))
    booked_revenue = sum((daily[day]["booked"]["revenue"] for day in days), Decimal(0))

    trend: list[TrendPoint] = []
    for day in days:
        bucket = daily[day]
        trend.append(
            TrendPoint(
                date=day,
                realized_room_nights=round(float(bucket["realized"]["nights"]), 2),
                booked_room_nights=round(float(bucket["booked"]["nights"]), 2),
                realized_revenue=round(float(bucket["realized"]["revenue"]), 2),
                booked_revenue=round(float(bucket["booked"]["revenue"]), 2),
                realized_occupancy=round(_rate(bucket["realized"]["nights"], available_per_day), 4),
                booked_occupancy=round(_rate(bucket["booked"]["nights"], available_per_day), 4),
                realized_adr=round(
                    _rate(bucket["realized"]["revenue"], bucket["realized"]["nights"]), 2
                ),
                booked_adr=round(_rate(bucket["booked"]["revenue"], bucket["booked"]["nights"]), 2),
                realized_revpar=round(_rate(bucket["realized"]["revenue"], available_per_day), 2),
                booked_revpar=round(_rate(bucket["booked"]["revenue"], available_per_day), 2),
            )
        )

    monthly_buckets: dict[str, dict[str, Decimal | int]] = defaultdict(
        lambda: {
            "days": 0,
            "realized_days": 0,
            "realized_nights": Decimal(0),
            "realized_revenue": Decimal(0),
            "booked_nights": Decimal(0),
            "booked_revenue": Decimal(0),
        }
    )
    for point in trend:
        month = point.date.strftime("%Y-%m")
        bucket = monthly_buckets[month]
        bucket["days"] += 1
        if point.date < realized_through:
            bucket["realized_days"] += 1
        bucket["realized_nights"] += Decimal(str(point.realized_room_nights))
        bucket["realized_revenue"] += Decimal(str(point.realized_revenue))
        bucket["booked_nights"] += Decimal(str(point.booked_room_nights))
        bucket["booked_revenue"] += Decimal(str(point.booked_revenue))

    monthly: list[MonthlyPoint] = []
    for month, bucket in sorted(monthly_buckets.items()):
        month_available = available_per_day * int(bucket["days"])
        month_realized_available = available_per_day * int(bucket["realized_days"])
        monthly.append(
            MonthlyPoint(
                month=month,
                realized_room_nights=round(float(bucket["realized_nights"]), 2),
                booked_room_nights=round(float(bucket["booked_nights"]), 2),
                realized_revenue=round(float(bucket["realized_revenue"]), 2),
                booked_revenue=round(float(bucket["booked_revenue"]), 2),
                realized_occupancy=round(
                    _rate(bucket["realized_nights"], month_realized_available), 4
                ),
                booked_occupancy=round(_rate(bucket["booked_nights"], month_available), 4),
                realized_adr=round(_rate(bucket["realized_revenue"], bucket["realized_nights"]), 2),
                booked_adr=round(_rate(bucket["booked_revenue"], bucket["booked_nights"]), 2),
                realized_revpar=round(_rate(bucket["realized_revenue"], month_available), 2),
                booked_revpar=round(_rate(bucket["booked_revenue"], month_available), 2),
            )
        )

    def breakdown(source: dict[str, dict[str, Decimal | int]]) -> list[BreakdownRow]:
        return [
            BreakdownRow(
                key=key,
                booking_count=int(values["booking_count"]),
                room_nights=round(float(values["nights"]), 2),
                room_revenue=round(float(values["revenue"]), 2),
                adr=round(_rate(values["revenue"], values["nights"]), 2),
            )
            for key, values in sorted(
                source.items(), key=lambda item: float(item[1]["revenue"]), reverse=True
            )
        ]

    cancelled = sum(1 for booking in arrivals_list if booking.status == "cancelled")
    no_show = sum(1 for booking in arrivals_list if booking.status == "no_show")
    volume = len(arrivals_list)
    lead_times = [(booking.arrival_date - booking.booking_date).days for booking in active_arrivals]
    stays = [(booking.departure_date - booking.arrival_date).days for booking in active_arrivals]

    return AnalyticsResponse(
        hotel=hotel,
        start_date=start,
        end_date=end,
        days=len(days),
        currency=currency,
        data_labels=sorted(set(data_labels)),
        kpis=AnalyticsKpis(
            realized=_metric_set(realized_nights, realized_revenue, realized_available),
            booked=_metric_set(booked_nights, booked_revenue, available),
            booking_volume=volume,
            cancelled_bookings=cancelled,
            no_show_bookings=no_show,
            cancellation_rate=round(cancelled / volume, 4) if volume else 0.0,
            no_show_rate=round(no_show / volume, 4) if volume else 0.0,
            average_lead_time_days=round(sum(lead_times) / len(lead_times), 2)
            if lead_times
            else 0.0,
            average_length_of_stay_nights=round(sum(stays) / len(stays), 2) if stays else 0.0,
        ),
        daily=trend,
        monthly=monthly,
        market_segments=breakdown(segments),
        channels=breakdown(channels),
        assumptions=[
            "Realized metrics include checked-in and checked-out stay nights "
            "that have already occurred.",
            "Future and current-night room nights count as booked, not realized; "
            "realized occupancy uses available room nights through today.",
            "Booked metrics include confirmed, checked-in, and checked-out stays.",
            "Cancelled and no-show bookings are excluded from stay metrics.",
            "Booking volume counts bookings arriving in the range; rates divide by that volume.",
            "Occupancy uses the hotel's current room capacity for every reporting date; "
            "overbooking is not clamped.",
            "Stay dates are date-only labels; no timezone conversion is applied.",
            "Revenue is room revenue only (ADR x room nights), excluding taxes "
            "and ancillary spend.",
            "Stay nights are clipped to the selected date range.",
            f"All amounts are in {currency}; mixed currencies are rejected.",
        ],
    )
