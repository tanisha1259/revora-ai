"""Booking ingestion models."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

BOOKING_STATUSES = ("confirmed", "checked_in", "checked_out", "cancelled", "no_show")
IMPORT_SOURCES = ("csv_upload", "synthetic_sample")
DATA_LABELS = ("uploaded", "synthetic")


class BookingImport(Base):
    """Provenance record for one successful import."""

    __tablename__ = "booking_imports"
    __table_args__ = (
        UniqueConstraint(
            "hotel_id",
            "file_sha256",
            name="uq_booking_imports_hotel_id_file_sha256",
        ),
        CheckConstraint("source IN ('csv_upload', 'synthetic_sample')", name="source_allowed"),
        CheckConstraint("data_label IN ('uploaded', 'synthetic')", name="data_label_allowed"),
        Index("ix_booking_imports_hotel_id_created_at", "hotel_id", "created_at"),
        Index("ix_booking_imports_organization_id", "organization_id"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_booking_imports_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_booking_imports_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    data_label: Mapped[str] = mapped_column(String(32), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duplicate_count: Mapped[int] = mapped_column(Integer, nullable=False)
    imported_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "profiles.id",
            name="fk_booking_imports_imported_by_profiles",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Booking(Base):
    """One canonical booking record with no guest PII."""

    __tablename__ = "bookings"
    __table_args__ = (
        UniqueConstraint(
            "hotel_id",
            "external_booking_id",
            name="uq_bookings_hotel_id_external_booking_id",
        ),
        CheckConstraint(
            "status IN ('confirmed', 'checked_in', 'checked_out', 'cancelled', 'no_show')",
            name="status_allowed",
        ),
        CheckConstraint("departure_date > arrival_date", name="stay_dates"),
        CheckConstraint("booking_date <= arrival_date", name="booking_date"),
        CheckConstraint("room_quantity BETWEEN 1 AND 1000", name="room_quantity_range"),
        CheckConstraint("adr >= 0", name="adr_non_negative"),
        CheckConstraint("char_length(currency) = 3", name="currency_length"),
        Index("ix_bookings_hotel_id_arrival_date", "hotel_id", "arrival_date"),
        Index("ix_bookings_hotel_id_departure_date", "hotel_id", "departure_date"),
        Index("ix_bookings_hotel_id_status", "hotel_id", "status"),
        Index("ix_bookings_organization_id", "organization_id"),
        {"implicit_returning": False},
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        server_default=text("gen_random_uuid()"),
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "organizations.id",
            name="fk_bookings_organization_id_organizations",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    hotel_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "hotels.id",
            name="fk_bookings_hotel_id_hotels",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    import_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "booking_imports.id",
            name="fk_bookings_import_id_booking_imports",
            ondelete="CASCADE",
        ),
        nullable=False,
    )
    external_booking_id: Mapped[str] = mapped_column(String(128), nullable=False)
    booking_date: Mapped[date] = mapped_column(Date, nullable=False)
    arrival_date: Mapped[date] = mapped_column(Date, nullable=False)
    departure_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    room_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    adr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    market_segment: Mapped[str] = mapped_column(String(80), nullable=False)
    room_type: Mapped[str] = mapped_column(String(80), nullable=False)
    channel: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
