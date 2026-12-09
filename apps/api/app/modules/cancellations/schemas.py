"""Cancellation risk API schemas."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ClassificationMetrics(BaseModel):
    precision: float
    recall: float
    f1: float
    roc_auc: float | None = None
    pr_auc: float | None = None
    brier: float
    log_loss: float


class CancellationMetrics(BaseModel):
    validation: dict[str, ClassificationMetrics]
    test: dict[str, ClassificationMetrics]
    selected_model: str
    selected_reason: str
    threshold: float
    positive_rate: float
    sample_counts: dict[str, int]
    evaluation_version: str | None = None
    selection_split: str | None = None


class CancellationModelSummary(BaseModel):
    id: UUID
    version: int
    model_name: str
    training_cutoff: date
    trained_at: datetime
    feature_schema: dict[str, object]
    metrics: CancellationMetrics
    data_labels: list[str]
    is_stale: bool
    stale_reason: str | None = None


class FeatureFactor(BaseModel):
    feature: str
    direction: str
    contribution: float


class RiskBooking(BaseModel):
    booking_id: str
    arrival_date: date
    departure_date: date
    stay_nights: int
    lead_time_days: int
    room_quantity: int
    adr: float
    market_segment: str
    channel: str
    room_type: str
    probability: float
    risk_level: str
    factors: list[FeatureFactor]


class RiskDistribution(BaseModel):
    high: int = 0
    medium: int = 0
    low: int = 0
    total: int = 0
    average_probability: float = 0.0


class CancellationResponse(BaseModel):
    hotel: dict[str, object]
    model: CancellationModelSummary | None = None
    distribution: RiskDistribution = Field(default_factory=RiskDistribution)
    bookings: list[RiskBooking] = Field(default_factory=list)
    risk_bands: dict[str, float] = Field(default_factory=dict)
    assumptions: list[str] = Field(default_factory=list)
    total_matching: int = 0
    limit: int = 50
    offset: int = 0
    scored_total: int = 0
    scoring_limit: int = 500
    scoring_scope: str = ""
