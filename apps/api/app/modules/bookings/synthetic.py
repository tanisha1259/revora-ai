"""Deterministic synthetic booking sample."""

from __future__ import annotations

import csv
import io
import random
from datetime import date, timedelta
from decimal import Decimal

from app.modules.bookings.csv_import import CANONICAL_HEADERS

SAMPLE_FILENAME = "revora-synthetic-bookings.csv"
SAMPLE_SEED = 20260101
SEGMENTS = ("Leisure", "Corporate", "Group", "Transient")
ROOM_TYPES = ("Standard", "Deluxe", "Suite")
CHANNELS = ("Direct", "Website", "OTA", "Corporate")
MAX_SAMPLE_ROWS = 20_000
MAX_ARRIVALS_PER_DAY = 55
DEFAULT_ROOM_CAPACITY = 100

# Indicative base rates in the hotel currency. They are synthetic assumptions,
# not market data, and are tuned to plausible mid-market properties.
BASE_ADR_BY_CURRENCY = {
    "INR": 7200.0,
    "USD": 165.0,
    "EUR": 150.0,
    "GBP": 135.0,
    "AED": 520.0,
    "SGD": 210.0,
    "AUD": 195.0,
    "CAD": 185.0,
    "JPY": 22_000.0,
}
MONTH_SEASONALITY = {
    1: 0.92,
    2: 0.90,
    3: 0.98,
    4: 1.08,
    5: 1.12,
    6: 1.28,
    7: 1.34,
    8: 1.30,
    9: 1.10,
    10: 1.05,
    11: 0.95,
    12: 1.35,
}
ROOM_TYPE_MULTIPLIER = {"Standard": 1.0, "Deluxe": 1.45, "Suite": 2.35}
WEEKEND = (4, 5)


def _room_mix(capacity: int) -> tuple[int, tuple[int, ...]]:
    max_rooms = max(1, min(3, capacity // 30 + 1))
    return max_rooms, (70, 25, 5)[:max_rooms]


def _arrivals_for_day(
    capacity: int, current: date, rng: random.Random, daily_cap: int
) -> tuple[int, float]:
    seasonal = MONTH_SEASONALITY[current.month]
    weekend = 1.12 if current.weekday() in WEEKEND else 1.0
    occupancy = min(0.94, max(0.32, 0.58 * seasonal * weekend + rng.uniform(-0.04, 0.04)))
    # Average booking consumes roughly two rooms for three nights. Scale arrivals
    # with capacity so a 300-room hotel receives substantially more demand than a
    # 30-room hotel, but keep the whole two-year span within the sample budget.
    raw = capacity * occupancy / 6.0
    arrivals = max(
        1,
        min(
            MAX_ARRIVALS_PER_DAY,
            daily_cap,
            int(round(raw * rng.uniform(0.85, 1.15))),
        ),
    )
    return arrivals, occupancy


def _adr(
    currency: str,
    current: date,
    room_type: str,
    occupancy: float,
    rng: random.Random,
) -> Decimal:
    base = BASE_ADR_BY_CURRENCY.get(currency, 150.0)
    seasonal = MONTH_SEASONALITY[current.month]
    weekend = 1.12 if current.weekday() in WEEKEND else 1.0
    pressure = 0.90 + occupancy * 0.25
    noisy = rng.uniform(0.92, 1.08)
    value = base * seasonal * weekend * ROOM_TYPE_MULTIPLIER[room_type] * pressure * noisy
    return Decimal(str(round(value, 2)))


def generate_sample_csv(
    as_of: date | None = None,
    *,
    currency: str = "USD",
    room_capacity: int = DEFAULT_ROOM_CAPACITY,
) -> bytes:
    """Generate a deterministic, labelled two-year synthetic booking dataset.

    Rates follow the hotel currency (including plausible INR room rates), and
    demand scales with room capacity. Seasonality, weekends, room types, lead
    time, length of stay, cancellations, and no-shows produce patterns that are
    useful for later forecasting and cancellation experiments. The span starts
    at the first day of the month two years before ``as_of`` and ends 90 days
    after it.
    """

    reference = as_of or date.today()
    start = date(reference.year - 2, reference.month, 1)
    end = reference + timedelta(days=90)
    capacity = max(1, min(10000, room_capacity))
    sample_currency = currency.strip().upper() or "USD"
    rng = random.Random(SAMPLE_SEED)
    total_days = (end - start).days + 1
    daily_cap = max(1, MAX_SAMPLE_ROWS // total_days)

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(CANONICAL_HEADERS)
    sequence = 0

    current = start
    while current <= end and sequence < MAX_SAMPLE_ROWS:
        arrivals, occupancy = _arrivals_for_day(capacity, current, rng, daily_cap)
        max_rooms, room_weights = _room_mix(capacity)
        weekend = current.weekday() in WEEKEND

        for _ in range(arrivals):
            if sequence >= MAX_SAMPLE_ROWS:
                break

            sequence += 1
            lead = max(0, min(180, int(round(rng.triangular(0, 180, 21)))))
            booking_date = current - timedelta(days=lead)
            nights = max(
                1,
                min(14, int(round(rng.triangular(1, 10, 2.5) + (1 if weekend else 0)))),
            )
            departure = current + timedelta(days=nights)
            rooms = rng.choices(range(1, max_rooms + 1), weights=room_weights, k=1)[0]
            room_type = rng.choices(ROOM_TYPES, weights=(58, 32, 10), k=1)[0]

            if current <= reference < departure:
                status = "checked_in"
            elif current < reference:
                cancel_probability = 0.10 + min(0.08, lead / 1800)
                roll = rng.random()
                if roll < cancel_probability:
                    status = "cancelled"
                elif roll < cancel_probability + 0.025:
                    status = "no_show"
                else:
                    status = "checked_out"
            else:
                cancel_probability = 0.09 + min(0.10, lead / 1500)
                status = "cancelled" if rng.random() < cancel_probability else "confirmed"

            adr = _adr(sample_currency, current, room_type, occupancy, rng)
            writer.writerow(
                [
                    f"SYN-{sequence:06d}",
                    booking_date.isoformat(),
                    current.isoformat(),
                    departure.isoformat(),
                    status,
                    rooms,
                    f"{adr:.2f}",
                    rng.choices(SEGMENTS, weights=(46, 26, 10, 18), k=1)[0],
                    room_type,
                    rng.choices(CHANNELS, weights=(30, 25, 35, 10), k=1)[0],
                ]
            )
        current += timedelta(days=1)

    return output.getvalue().encode("utf-8")
