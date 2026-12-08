from __future__ import annotations

from datetime import date

from app.modules.bookings.csv_import import CANONICAL_HEADERS, parse_booking_csv, template_csv

HEADER = ",".join(CANONICAL_HEADERS)
VALID_ROW = "B-1001,2026-01-02,2026-02-10,2026-02-13,confirmed,2,145.50,Leisure,Deluxe,Direct"


def test_valid_csv_is_parsed():
    result = parse_booking_csv(f"{HEADER}\n{VALID_ROW}\n".encode())

    assert result.errors == []
    assert result.row_count == 1
    booking = result.rows[0]
    assert booking.external_booking_id == "B-1001"
    assert booking.arrival_date == date(2026, 2, 10)
    assert booking.departure_date == date(2026, 2, 13)
    assert booking.status == "confirmed"
    assert booking.room_quantity == 2
    assert str(booking.adr) == "145.50"
    assert booking.market_segment == "Leisure"


def test_unknown_columns_are_rejected_to_avoid_pii():
    result = parse_booking_csv(f"{HEADER},guest_email\n{VALID_ROW},guest@example.com\n".encode())

    assert result.rows == []
    assert result.errors
    assert "unsupported columns: guest_email" in result.errors[0][1]


def test_missing_columns_are_rejected():
    result = parse_booking_csv(b"booking_id,arrival_date\nB-1,2026-01-01\n")

    assert result.rows == []
    assert "missing columns" in result.errors[0][1]


def test_invalid_status_dates_and_numbers_are_reported():
    rows = [
        "B-1,2026-01-02,2026-02-10,2026-02-13,unknown,2,145.50,Leisure,Deluxe,Direct",
        "B-2,2026-01-02,2026-02-10,2026-02-09,confirmed,2,145.50,Leisure,Deluxe,Direct",
        "B-3,2026-01-02,2026-02-10,2026-02-13,confirmed,0,145.50,Leisure,Deluxe,Direct",
        "B-4,2026-01-02,2026-02-10,2026-02-13,confirmed,2,-1,Leisure,Deluxe,Direct",
        "B-5,2026-01-02,2026-02-10,2026-02-13,confirmed,2,145.555,Leisure,Deluxe,Direct",
    ]
    result = parse_booking_csv((HEADER + "\n" + "\n".join(rows) + "\n").encode())

    assert result.rows == []
    assert len(result.errors) == 5
    messages = " ".join(message for _, message in result.errors)
    assert "status must be one of" in messages
    assert "departure_date must be after arrival_date" in messages
    assert "room_quantity must be between" in messages
    assert "adr must be zero or greater" in messages
    assert "at most two decimal places" in messages


def test_duplicate_booking_id_within_file_is_rejected():
    result = parse_booking_csv(f"{HEADER}\n{VALID_ROW}\n{VALID_ROW}\n".encode())

    assert len(result.rows) == 1
    assert result.errors
    assert "duplicate booking_id" in result.errors[0][1]


def test_template_contains_the_canonical_header():
    assert template_csv().decode().strip().split(",") == list(CANONICAL_HEADERS)


def test_non_utf8_and_empty_files_are_rejected():
    assert parse_booking_csv(b"\xff\xfe").errors[0][1].startswith("The file must be UTF-8")
    assert parse_booking_csv(b"").errors[0][1] == "The file is empty."
