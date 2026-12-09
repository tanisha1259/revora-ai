"""Demand forecasting API schemas."""

from __future__ import annotations

from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, Field


class ErrorMetrics(BaseModel):
    mae: float
    rmse: float
    wape: float


class ForecastMetrics(BaseModel):
    validation: dict[str, ErrorMetrics]
    test: dict[str, ErrorMetrics]
    selected_model: str
    selected_reason: str
    uncertainty_half_width: float
    evaluation_version: str | None = None
    selection_split: str | None = None
    recursive_backtest: dict[str, object] | None = None


class ForecastModelSummary(BaseModel):
    id: UUID
    version: int
    model_name: str
    horizon_days: int
    training_cutoff: date
    trained_at: datetime
    feature_schema: dict[str, object]
    metrics: ForecastMetrics
    data_labels: list[str]
    is_stale: bool
    stale_reason: str | None = None


class ForecastHistoryPoint(BaseModel):
    date: date
    room_nights: float
    occupancy: float


class ForecastPoint(BaseModel):
    date: date
    predicted_room_nights: float
    lower_bound: float
    upper_bound: float
    baseline_room_nights: float
    predicted_occupancy: float
    capacity_limited: bool


class ForecastResponse(BaseModel):
    hotel: dict[str, object]
    model: ForecastModelSummary | None = None
    history: list[ForecastHistoryPoint] = Field(default_factory=list)
    forecast: list[ForecastPoint] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
