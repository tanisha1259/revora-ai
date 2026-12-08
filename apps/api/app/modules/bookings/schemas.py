"""Booking ingestion and analytics schemas."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field


class BookingRow(BaseModel):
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


class BookingPreviewError(BaseModel):
    row: int
    message: str


class BookingPreviewSummary(BaseModel):
    filename: str
    row_count: int
    valid_count: int
    duplicate_count: int
    invalid_count: int
    errors: list[BookingPreviewError]
    sample: list[BookingRow]


class BookingImportSummary(BaseModel):
    import_id: UUID
    filename: str
    source: str
    data_label: str
    row_count: int
    imported_count: int
    duplicate_count: int
    created_at: datetime


class BookingImportHistoryItem(BaseModel):
    id: UUID
    filename: str
    source: str
    data_label: str
    row_count: int
    imported_count: int
    duplicate_count: int
    created_at: datetime


class SyntheticReplaceRequest(BaseModel):
    confirm: str = Field(min_length=1, max_length=64)


class SyntheticReplaceSummary(BaseModel):
    deleted_bookings: int
    deleted_imports: int
    import_summary: BookingImportSummary


class MetricSet(BaseModel):
    occupancy: float
    adr: float
    revpar: float
    room_revenue: float
    room_nights: float
    available_room_nights: float


class AnalyticsKpis(BaseModel):
    realized: MetricSet
    booked: MetricSet
    booking_volume: int
    cancelled_bookings: int
    no_show_bookings: int
    cancellation_rate: float
    no_show_rate: float
    average_lead_time_days: float
    average_length_of_stay_nights: float


class TrendPoint(BaseModel):
    date: date
    realized_room_nights: float
    booked_room_nights: float
    realized_revenue: float
    booked_revenue: float
    realized_occupancy: float
    booked_occupancy: float
    realized_adr: float
    booked_adr: float
    realized_revpar: float
    booked_revpar: float


class MonthlyPoint(BaseModel):
    month: str
    realized_room_nights: float
    booked_room_nights: float
    realized_revenue: float
    booked_revenue: float
    realized_occupancy: float
    booked_occupancy: float
    realized_adr: float
    booked_adr: float
    realized_revpar: float
    booked_revpar: float


class BreakdownRow(BaseModel):
    key: str
    booking_count: int
    room_nights: float
    room_revenue: float
    adr: float


class AnalyticsResponse(BaseModel):
    hotel: dict[str, object]
    start_date: date
    end_date: date
    days: int
    currency: str
    data_labels: list[str] = Field(default_factory=list)
    kpis: AnalyticsKpis
    daily: list[TrendPoint]
    monthly: list[MonthlyPoint]
    market_segments: list[BreakdownRow]
    channels: list[BreakdownRow]
    assumptions: list[str]
