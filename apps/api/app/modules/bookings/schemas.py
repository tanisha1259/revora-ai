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


class ReservationSummary(BookingRow):
    id: UUID
    source: str
    data_label: str
    version: int
    created_at: datetime
    updated_at: datetime
    last_event_source: str | None = None


class ReservationListResponse(BaseModel):
    items: list[ReservationSummary]
    total: int
    page: int
    page_size: int
    last_synchronization_at: datetime | None = None
    latest_booking_change_at: datetime | None = None


class ReservationWrite(BaseModel):
    external_booking_id: str | None = Field(default=None, max_length=128)
    booking_date: date
    arrival_date: date
    departure_date: date
    status: str = "confirmed"
    room_quantity: int
    adr: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    market_segment: str
    room_type: str
    channel: str


class ReservationUpdate(BaseModel):
    booking_date: date | None = None
    arrival_date: date | None = None
    departure_date: date | None = None
    status: str | None = None
    room_quantity: int | None = None
    adr: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    market_segment: str | None = None
    room_type: str | None = None
    channel: str | None = None


class ReservationAuditEntry(BaseModel):
    id: UUID
    event_type: str
    actor_type: str
    actor_label: str | None = None
    summary: str
    changes: dict[str, object] = Field(default_factory=dict)
    created_at: datetime


class ReservationDetail(ReservationSummary):
    audit: list[ReservationAuditEntry] = Field(default_factory=list)


class IntegrationCredentialCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class IntegrationCredentialSummary(BaseModel):
    id: UUID
    name: str
    key_prefix: str
    created_at: datetime
    last_used_at: datetime | None = None
    revoked_at: datetime | None = None


class IntegrationCredentialCreated(IntegrationCredentialSummary):
    key: str


class IntegrationEventSummary(BaseModel):
    id: UUID
    event_id: str
    event_type: str
    event_timestamp: datetime
    source: str
    external_booking_id: str
    status: str
    message: str | None = None
    booking_id: UUID | None = None
    processed_at: datetime | None = None
    created_at: datetime


class IntegrationStatus(BaseModel):
    last_successful_sync_at: datetime | None = None
    latest_event_at: datetime | None = None
    events: list[IntegrationEventSummary] = Field(default_factory=list)


class BookingEventV1(BaseModel):
    event_id: str = Field(min_length=1, max_length=128)
    event_type: str
    event_timestamp: datetime
    source: str = Field(min_length=1, max_length=120)
    external_booking_id: str = Field(min_length=1, max_length=128)
    booking_date: date
    arrival_date: date
    departure_date: date
    status: str
    room_quantity: int
    adr: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    market_segment: str
    room_type: str
    channel: str


class BookingEventResult(BaseModel):
    event_id: str
    status: str
    message: str
    booking_id: UUID | None = None
    external_booking_id: str
    processed_at: datetime | None = None


class DataFreshnessResponse(BaseModel):
    latest_booking_change_at: datetime | None = None
    forecast_trained_at: datetime | None = None
    cancellation_trained_at: datetime | None = None
    pricing_generated_at: datetime | None = None
    bookings_newer_than_forecast: bool = False
    bookings_newer_than_cancellation: bool = False
    bookings_newer_than_pricing: bool = False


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
