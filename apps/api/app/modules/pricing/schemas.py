"""Pricing API schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class PricingConstraints(BaseModel):
    min_rate: float = Field(gt=0, le=1_000_000)
    max_rate: float = Field(gt=0, le=1_000_000)
    max_change_pct: float = Field(ge=0, le=100)
    elasticity: float = Field(ge=0, le=10)
    rounding: Literal["none", "0.5", "1", "5", "10"] = "1"
    strategy: Literal["conservative", "balanced", "aggressive"] = "balanced"

    @model_validator(mode="after")
    def _max_above_min(self) -> PricingConstraints:
        if self.max_rate <= self.min_rate:
            raise ValueError("max_rate must be greater than min_rate")
        return self


class PricingConfigResponse(BaseModel):
    constraints: PricingConstraints
    persisted: bool
    can_manage: bool
    updated_at: datetime | None = None


class PricingConfigUpdate(PricingConstraints):
    pass


class PricingGenerateRequest(BaseModel):
    horizon_days: Literal[7, 14, 30, 90]
    constraints: PricingConstraints


class PricingRecommendation(BaseModel):
    date: date
    reference_rate: float
    recommended_rate: float
    change_pct: float
    demand_basis: str
    demand_multiplier: float
    forecast_room_nights: float
    existing_rooms: float
    expected_incremental_rooms: float
    expected_occupancy: float
    baseline_revenue: float
    recommended_revenue: float
    revenue_change: float
    capacity_limited: bool
    explanation: str


class PricingSensitivityPoint(BaseModel):
    elasticity: float
    baseline_revenue: float
    recommended_revenue: float
    revenue_change: float


class PricingSummary(BaseModel):
    horizon_days: int
    strategy: str
    reference_rate: float
    average_reference_rate: float
    average_recommended_rate: float
    baseline_revenue: float
    recommended_revenue: float
    revenue_change: float
    revenue_change_pct: float
    days_priced: int
    capacity_limited_days: int
    held_days: int


class PricingModelInfo(BaseModel):
    forecast_run_id: UUID
    forecast_version: int
    forecast_model_name: str
    forecast_training_cutoff: date
    forecast_is_stale: bool
    forecast_stale_reason: str | None = None
    cancellation_run_id: UUID | None = None
    cancellation_version: int | None = None
    cancellation_model_name: str | None = None
    cancellation_training_cutoff: date | None = None
    cancellation_is_stale: bool | None = None
    cancellation_reliable: bool = False
    cancellation_reliability_reason: str | None = None
    cancellation_roc_auc: float | None = None
    cancellation_brier_skill: float | None = None


class PricingRunSummary(BaseModel):
    id: UUID
    version: int
    horizon_days: int
    strategy: str
    as_of: date
    created_at: datetime


class PricingScenario(BaseModel):
    strategy: str
    native_demand_basis: str
    common_demand_basis: str
    average_recommended_rate: float
    baseline_revenue: float
    recommended_revenue: float
    revenue_change: float
    revenue_change_pct: float
    held_days: int
    native_revenue_change_pct: float


class PricingResponse(BaseModel):
    hotel: dict[str, object]
    config: PricingConfigResponse
    model: PricingModelInfo | None = None
    run: PricingRunSummary | None = None
    summary: PricingSummary | None = None
    recommendations: list[PricingRecommendation] = Field(default_factory=list)
    scenarios: list[PricingScenario] = Field(default_factory=list)
    sensitivity: list[PricingSensitivityPoint] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data_labels: list[str] = Field(default_factory=list)


class PricingScenarioResponse(BaseModel):
    hotel: dict[str, object]
    horizon_days: int
    strategy: str
    scenarios: list[PricingScenario] = Field(default_factory=list)
    model: PricingModelInfo | None = None
    assumptions: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    data_labels: list[str] = Field(default_factory=list)
