"""Canonical booking CSV parsing and validation."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_ROWS = 50_000
MAX_ERRORS = 100
MAX_STAY_NIGHTS = 365

CANONICAL_HEADERS = (
    "booking_id",
    "booking_date",
    "arrival_date",
    "departure_date",
    "status",
    "room_quantity",
    "adr",
    "market_segment",
    "room_type",
    "channel",
)
BOOKING_STATUSES = ("confirmed", "checked_in", "checked_out", "cancelled", "no_show")
TEXT_FIELDS = ("market_segment", "room_type", "channel")


@dataclass(frozen=True)
class CanonicalBooking:
    external_booking_id: str
    booking_date: date
    arrival_date: date
    departure_date: date
    status: str
    room_quantity: int
    adr: Decimal
    market_segment: str
    room_type: str
    channel: str


@dataclass
class CsvParseResult:
    rows: list[CanonicalBooking]
    row_count: int
    errors: list[tuple[int, str]]

    @property
    def invalid_count(self) -> int:
        return len(self.errors)


class CsvValidationError(ValueError):
    def __init__(self, errors: list[tuple[int, str]]) -> None:
        super().__init__("The booking CSV contains invalid rows.")
        self.errors = errors


def _parse_date(value: str, field: str) -> date:
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must use YYYY-MM-DD.") from exc
    if not 2000 <= parsed.year <= 2100:
        raise ValueError(f"{field} must be between 2000 and 2100.")
    return parsed


def _parse_row(values: dict[str, str]) -> CanonicalBooking:
    external_booking_id = values["booking_id"].strip()
    if not external_booking_id:
        raise ValueError("booking_id is required.")
    if len(external_booking_id) > 128:
        raise ValueError("booking_id must be 128 characters or fewer.")

    booking_date = _parse_date(values["booking_date"].strip(), "booking_date")
    arrival_date = _parse_date(values["arrival_date"].strip(), "arrival_date")
    departure_date = _parse_date(values["departure_date"].strip(), "departure_date")
    if booking_date > arrival_date:
        raise ValueError("booking_date cannot be after arrival_date.")
    if departure_date <= arrival_date:
        raise ValueError("departure_date must be after arrival_date.")
    if (departure_date - arrival_date).days > MAX_STAY_NIGHTS:
        raise ValueError(f"Stays cannot exceed {MAX_STAY_NIGHTS} nights.")

    status = values["status"].strip().lower()
    if status not in BOOKING_STATUSES:
        raise ValueError(f"status must be one of: {', '.join(BOOKING_STATUSES)}.")

    quantity_text = values["room_quantity"].strip()
    if not re.fullmatch(r"\d+", quantity_text):
        raise ValueError("room_quantity must be a whole number.")
    room_quantity = int(quantity_text)
    if not 1 <= room_quantity <= 1000:
        raise ValueError("room_quantity must be between 1 and 1000.")

    try:
        adr = Decimal(values["adr"].strip())
    except InvalidOperation as exc:
        raise ValueError("adr must be a number.") from exc
    if not adr.is_finite() or adr < 0:
        raise ValueError("adr must be zero or greater.")
    quantized = adr.quantize(Decimal("0.01"))
    if quantized != adr or quantized > Decimal("1000000000"):
        raise ValueError("adr must have at most two decimal places and be below 1 billion.")

    texts: dict[str, str] = {}
    for field in TEXT_FIELDS:
        value = values[field].strip()
        if not value:
            raise ValueError(f"{field} is required.")
        if len(value) > 80:
            raise ValueError(f"{field} must be 80 characters or fewer.")
        texts[field] = value

    return CanonicalBooking(
        external_booking_id=external_booking_id,
        booking_date=booking_date,
        arrival_date=arrival_date,
        departure_date=departure_date,
        status=status,
        room_quantity=room_quantity,
        adr=quantized,
        market_segment=texts["market_segment"],
        room_type=texts["room_type"],
        channel=texts["channel"],
    )


def parse_booking_csv(content: bytes) -> CsvParseResult:
    """Parse and validate the canonical CSV schema.

    Structural errors are reported against row 1. Unknown columns are rejected
    so guest PII or unsupported fields are never silently accepted.
    """

    if not content:
        return CsvParseResult([], 0, [(1, "The file is empty.")])
    if len(content) > MAX_UPLOAD_BYTES:
        return CsvParseResult(
            [], 0, [(1, f"The file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.")]
        )

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return CsvParseResult([], 0, [(1, "The file must be UTF-8 encoded text.")])

    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader)
    except StopIteration:
        return CsvParseResult([], 0, [(1, "The file is empty.")])

    normalized = [column.strip().lower() for column in header]
    if len(set(normalized)) != len(normalized):
        return CsvParseResult([], 0, [(1, "The CSV header contains duplicate columns.")])

    missing = [column for column in CANONICAL_HEADERS if column not in normalized]
    unknown = [column for column in normalized if column not in CANONICAL_HEADERS]
    if missing or unknown:
        parts = []
        if missing:
            parts.append(f"missing columns: {', '.join(missing)}")
        if unknown:
            parts.append(f"unsupported columns: {', '.join(unknown)}")
        return CsvParseResult([], 0, [(1, "Invalid CSV header; " + "; ".join(parts) + ".")])

    index = {name: position for position, name in enumerate(normalized)}
    rows: list[CanonicalBooking] = []
    errors: list[tuple[int, str]] = []
    seen: set[str] = set()
    row_count = 0

    for row_number, raw in enumerate(reader, start=2):
        if not raw or all(not value.strip() for value in raw):
            continue
        row_count += 1
        if row_count > MAX_ROWS:
            errors.append((row_number, f"The file exceeds the {MAX_ROWS:,} row limit."))
            break
        if len(raw) != len(normalized):
            errors.append(
                (row_number, "The row has a different number of columns than the header.")
            )
            continue
        values = {name: raw[position] for name, position in index.items()}
        try:
            booking = _parse_row(values)
            if booking.external_booking_id in seen:
                raise ValueError("duplicate booking_id within this file.")
            seen.add(booking.external_booking_id)
            rows.append(booking)
        except ValueError as exc:
            if len(errors) < MAX_ERRORS:
                errors.append((row_number, str(exc)))

    return CsvParseResult(rows, row_count, errors)


def template_csv() -> bytes:
    return (",".join(CANONICAL_HEADERS) + "\n").encode("utf-8")


def validate_booking_values(values: dict[str, str]) -> CanonicalBooking:
    """Validate one canonical booking built from API fields.

    The API reuses the CSV validation rules by normalizing values to strings,
    so reservation management and imports cannot drift apart.
    """

    return _parse_row(values)
