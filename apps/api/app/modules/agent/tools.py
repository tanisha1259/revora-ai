"""Allowlisted, read-only analysis tools for the revenue intelligence agent.

Every number shown to a user or a language model is produced here by an
existing deterministic service. Tools never accept arbitrary SQL, file paths,
URLs, or organization identifiers. Tool output is aggregated so external
providers never receive booking-level identifiers or guest PII.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppError
from app.modules.agent.llm import LlmToolSpec
from app.modules.agent.schemas import (
    AgentEvidence,
    AgentProposedAction,
    CancellationArgs,
    ForecastArgs,
    HotelDetailsArgs,
    PricingGenerationProposalArgs,
    PricingRecommendationArgs,
    PricingScenarioArgs,
    RevenueAnalyticsArgs,
    RevenueInvestigationArgs,
    ToolStatus,
)
from app.modules.bookings import service as bookings_service
from app.modules.cancellations import service as cancellation_service
from app.modules.forecasting import service as forecast_service
from app.modules.hotels.models import Hotel
from app.modules.pricing import service as pricing_service

logger = logging.getLogger(__name__)

PROPOSE_TOOL = "propose_pricing_generation"


class ToolOutcome(BaseModel):
    tool: str = ""
    status: ToolStatus = "ok"
    summary: str
    evidence: list[AgentEvidence] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    data_labels: list[str] = Field(default_factory=list)
    error_code: str | None = None
    llm_payload: dict[str, object] = Field(default_factory=dict)

    def as_tool_message(self) -> dict[str, object]:
        return {
            "tool": self.tool,
            "status": self.status,
            "summary": self.summary,
            "evidence": [
                {
                    "source": item.source,
                    "label": item.label,
                    "value": item.value,
                    "date_range": item.date_range,
                    "model_version": item.model_version,
                    "limitations": item.limitations,
                }
                for item in self.evidence[:12]
            ],
            "warnings": self.warnings[:6],
            "limitations": self.limitations[:6],
            "data_labels": self.data_labels,
        }


@dataclass
class ToolContext:
    session: Session
    hotel: Hotel
    profile_id: uuid.UUID
    settings: Settings
    as_of: date
    deadline: float = field(default_factory=lambda: time.monotonic() + 30.0)

    def remaining_seconds(self) -> float:
        return self.deadline - time.monotonic()

    def expired(self) -> bool:
        return self.remaining_seconds() <= 0


TOOL_SPECS: list[LlmToolSpec] = [
    LlmToolSpec(
        name="hotel_details",
        description=(
            "Read the selected hotel's name, location, timezone, currency, room "
            "capacity, and active status. Use this for property context only."
        ),
        parameters={"type": "object", "properties": {}, "additionalProperties": False},
    ),
    LlmToolSpec(
        name="revenue_analytics",
        description=(
            "Read realized and booked occupancy, ADR, RevPAR, room revenue, "
            "cancellation rate, lead time, and segment/channel breakdowns for a "
            "bounded historical date range."
        ),
        parameters={
            "type": "object",
            "properties": {
                "start_date": {"type": "string", "format": "date"},
                "end_date": {"type": "string", "format": "date"},
            },
            "additionalProperties": False,
        },
    ),
    LlmToolSpec(
        name="demand_forecast",
        description=(
            "Read the latest demand forecast: predicted room nights, occupancy, "
            "uncertainty bounds, model version, training cutoff, and staleness."
        ),
        parameters={
            "type": "object",
            "properties": {"horizon_days": {"type": "integer", "enum": [7, 14, 30, 90]}},
            "additionalProperties": False,
        },
    ),
    LlmToolSpec(
        name="cancellation_risk",
        description=(
            "Read aggregated cancellation risk counts, average probability, and "
            "model reliability (test ROC-AUC, Brier skill, staleness, and whether the "
            "reliability gate excludes it from pricing). Use this for cancellation and "
            "reliability questions. Never returns individual bookings or guest data."
        ),
        parameters={
            "type": "object",
            "properties": {"risk_level": {"type": "string", "enum": ["high", "medium", "low"]}},
            "additionalProperties": False,
        },
    ),
    LlmToolSpec(
        name="pricing_recommendations",
        description=(
            "Read the latest stored, advisory pricing recommendation run for a "
            "horizon. Use for questions about an existing run; do not use it as the "
            "sole basis for comparing strategies. This does not create a run."
        ),
        parameters={
            "type": "object",
            "properties": {"horizon_days": {"type": "integer", "enum": [7, 14, 30, 90]}},
            "additionalProperties": False,
        },
    ),
    LlmToolSpec(
        name="pricing_scenarios",
        description=(
            "Compare conservative, balanced, and aggressive pricing strategies on "
            "a current common forecast-demand scenario without creating a "
            "recommendation run. Use this for strategy-comparison and strategy-choice "
            "questions instead of relying only on stored runs."
        ),
        parameters={
            "type": "object",
            "properties": {"horizon_days": {"type": "integer", "enum": [7, 14, 30, 90]}},
            "additionalProperties": False,
        },
    ),
    LlmToolSpec(
        name="revenue_investigation",
        description=(
            "Run a comprehensive hotel revenue review combining property details, "
            "realized analytics, demand forecast, cancellation risk, and the latest "
            "pricing recommendation. Prefer this for broad performance questions."
        ),
        parameters={
            "type": "object",
            "properties": {
                "horizon_days": {"type": "integer", "enum": [7, 14, 30, 90]},
                "analytics_days": {"type": "integer", "enum": [30, 90]},
            },
            "additionalProperties": False,
        },
    ),
    LlmToolSpec(
        name=PROPOSE_TOOL,
        description=(
            "Propose creating a new pricing recommendation run. This ONLY creates a "
            "pending proposal; it changes no prices and executes nothing. Call it "
            "only when the user explicitly asks to generate a pricing recommendation. "
            "An owner or admin must approve the proposal."
        ),
        parameters={
            "type": "object",
            "properties": {
                "horizon_days": {"type": "integer", "enum": [7, 14, 30, 90]},
                "strategy": {
                    "type": "string",
                    "enum": ["conservative", "balanced", "aggressive"],
                },
            },
            "additionalProperties": False,
        },
    ),
]

TOOL_ARG_MODELS: dict[str, type[BaseModel]] = {
    "hotel_details": HotelDetailsArgs,
    "revenue_analytics": RevenueAnalyticsArgs,
    "demand_forecast": ForecastArgs,
    "cancellation_risk": CancellationArgs,
    "pricing_recommendations": PricingRecommendationArgs,
    "pricing_scenarios": PricingScenarioArgs,
    "revenue_investigation": RevenueInvestigationArgs,
    PROPOSE_TOOL: PricingGenerationProposalArgs,
}

ALLOWED_TOOL_NAMES = frozenset(TOOL_ARG_MODELS)


def explicit_action_request(message: str) -> bool:
    """Require an explicit user request before any action proposal is accepted."""

    text = message.lower()
    action_verbs = ("generate", "create", "run", "prepare", "produce", "make", "start", "trigger")
    pricing_terms = ("pricing", "price", "rate", "recommendation", "plan")
    return any(verb in text for verb in action_verbs) and any(
        term in text for term in pricing_terms
    )


SUPPORTED_HORIZONS = (7, 14, 30, 90)
SUPPORTED_STRATEGIES = ("conservative", "balanced", "aggressive")
_NUMBER_WORDS = {"seven": 7, "fourteen": 14, "thirty": 30, "ninety": 90}


@dataclass(frozen=True)
class PricingRequestOptions:
    horizon_days: int | None = None
    strategy: str | None = None
    error: str | None = None


def parse_pricing_request(message: str) -> PricingRequestOptions:
    """Parse explicit pricing horizons and strategies from a user request.

    Unsupported or conflicting explicit values are reported instead of being
    silently replaced with the 30-day balanced default.
    """

    text = message.lower()
    days: set[int] = set()
    numeric_patterns = (
        r"\b(?:next|for(?:\s+the)?(?:\s+next)?|horizon(?:\s+of)?)\s+(\d+)\s*"
        r"(?:-|\s+)?days?\b",
        r"\b(\d+)[\s-]*day\b",
    )
    for pattern in numeric_patterns:
        days.update(int(value) for value in re.findall(pattern, text))
    word_patterns = (
        r"\b(?:next|for(?:\s+the)?(?:\s+next)?|horizon(?:\s+of)?)\s+"
        r"(seven|fourteen|thirty|ninety)\s+days?\b",
        r"\b(seven|fourteen|thirty|ninety)[\s-]*day\b",
    )
    for pattern in word_patterns:
        days.update(_NUMBER_WORDS[value] for value in re.findall(pattern, text))

    if len(days) > 1:
        return PricingRequestOptions(
            error="Conflicting pricing horizons were requested. Use one of 7, 14, 30, or 90 days."
        )
    if days:
        horizon = days.pop()
        if horizon not in SUPPORTED_HORIZONS:
            return PricingRequestOptions(
                error=(
                    f"A {horizon}-day pricing horizon is not supported. Use 7, 14, 30, or 90 days."
                )
            )
    else:
        horizon = None

    strategies = set(re.findall(r"\b(conservative|balanced|aggressive)\b", text))
    if len(strategies) > 1 and explicit_action_request(message):
        return PricingRequestOptions(
            horizon_days=horizon,
            error="Choose one pricing strategy: conservative, balanced, or aggressive.",
        )
    strategy = next(iter(strategies)) if len(strategies) == 1 else None
    return PricingRequestOptions(horizon_days=horizon, strategy=strategy)


def cancellation_reliability_notes(
    roc_auc: float | None, brier_skill: float | None
) -> tuple[list[str], list[str]]:
    """Return explicit warnings and limitations for a failed reliability gate."""

    warnings: list[str] = []
    if roc_auc is None or roc_auc < 0.65:
        shown = f"{roc_auc:.2f}" if roc_auc is not None else "unavailable"
        warnings.append(f"Weak test ROC-AUC ({shown}) is below the 0.65 reliability threshold.")
    if brier_skill is None or brier_skill <= 0:
        shown = f"{brier_skill:+.2f}" if brier_skill is not None else "unavailable"
        warnings.append(
            f"Negative Brier skill ({shown}) means the model does not beat the "
            "base-rate cancellation forecast."
        )
    warnings.append("The cancellation model is therefore excluded from pricing risk adjustments.")
    limitations = [
        "The cancellation model did not pass the reliability gate, so it is not used by pricing."
    ]
    return warnings, limitations


def proposal_parameters(
    ctx: ToolContext, horizon_days: int, strategy: str | None = None
) -> tuple[dict[str, object], str, AgentProposedAction]:
    if strategy is not None and strategy not in SUPPORTED_STRATEGIES:
        raise AppError(
            "The requested pricing strategy is not supported.",
            code="unsupported_pricing_strategy",
            status_code=422,
        )
    snapshot = pricing_service.config_snapshot(ctx.session, ctx.hotel, ctx.profile_id)
    saved_constraints = dict(snapshot["constraints"] or {})
    constraints = dict(saved_constraints)
    if strategy is not None:
        # The requested strategy is an execution parameter override, not a
        # change to the hotel's saved pricing settings. Keep the saved snapshot
        # separately so freshness checks compare like with like.
        constraints["strategy"] = strategy
    parameters: dict[str, object] = {
        "horizon_days": horizon_days,
        "constraints": constraints,
        "saved_constraints": saved_constraints,
        "config_persisted": bool(snapshot["persisted"]) and strategy is None,
    }
    canonical = json.dumps(parameters, sort_keys=True, separators=(",", ":"), default=str)
    parameter_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    selected_strategy = str(constraints.get("strategy", "balanced"))
    action = AgentProposedAction(
        kind="pricing_recommendation_generation",
        title=f"Generate a {horizon_days}-day {selected_strategy} pricing recommendation",
        description=(
            "Creates a new immutable pricing recommendation run from the latest demand "
            "forecast and the saved constraints, plus any strategy explicitly requested. "
            "It never changes saved pricing settings, rates in a channel manager, or "
            "existing reservations. Approval is bound to the exact parameter snapshot and "
            "expires automatically."
        ),
        parameters=parameters,
        parameter_hash=parameter_hash,
    )
    return parameters, parameter_hash, action


def _money(value: float, currency: str) -> str:
    return f"{currency} {value:,.2f}"


def _number(value: float, digits: int = 1) -> str:
    return f"{value:,.{digits}f}"


def _percent(value: float) -> str:
    return f"{value:.1%}"


def _range(start: date, end: date) -> str:
    return f"{start.isoformat()} to {end.isoformat()}"


def _hotel_outcome(ctx: ToolContext) -> ToolOutcome:
    hotel = ctx.hotel
    evidence = [
        AgentEvidence(
            source="Hotels",
            label="Property",
            value=f"{hotel.name} · {hotel.location}",
            link=f"/dashboard/hotels/{hotel.id}",
        ),
        AgentEvidence(
            source="Hotels",
            label="Capacity",
            value=f"{hotel.room_capacity} rooms · {hotel.currency} · {hotel.timezone}",
            link=f"/dashboard/hotels/{hotel.id}",
        ),
    ]
    return ToolOutcome(
        summary=(
            f"{hotel.name} is a {hotel.room_capacity}-room property in {hotel.location}, "
            f"priced in {hotel.currency}."
        ),
        evidence=evidence,
        llm_payload={"name": hotel.name, "room_capacity": hotel.room_capacity},
    )


def _analytics_outcome(args: RevenueAnalyticsArgs, ctx: ToolContext) -> ToolOutcome:
    end = args.end_date or (ctx.as_of - timedelta(days=1))
    start = args.start_date or (end - timedelta(days=29))
    response = bookings_service.analytics(ctx.session, ctx.hotel, ctx.profile_id, start, end)
    kpis = response.kpis
    data_labels = list(response.data_labels)
    warnings: list[str] = []
    limitations: list[str] = []
    if "synthetic" in data_labels:
        limitations.append(
            "Synthetic data limits real-world accuracy claims; these are sample figures."
        )
    if kpis.booking_volume == 0:
        return ToolOutcome(
            status="empty",
            summary=(
                f"No booking activity was found for {ctx.hotel.name} between "
                f"{_range(response.start_date, response.end_date)}."
            ),
            warnings=["Import booking history before relying on analytics."],
            limitations=limitations,
            data_labels=data_labels,
            llm_payload={"date_range": _range(start, end), "booking_volume": 0},
        )

    evidence = [
        AgentEvidence(
            source="Booking analytics",
            label="Realized occupancy",
            value=_percent(kpis.realized.occupancy),
            date_range=_range(response.start_date, response.end_date),
            link=f"/dashboard/analytics?hotel={ctx.hotel.id}&start_date={start.isoformat()}&end_date={end.isoformat()}",
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Booking analytics",
            label="Realized ADR / RevPAR",
            value=(
                f"{_money(kpis.realized.adr, response.currency)} ADR · "
                f"{_money(kpis.realized.revpar, response.currency)} RevPAR"
            ),
            date_range=_range(response.start_date, response.end_date),
            link=f"/dashboard/analytics?hotel={ctx.hotel.id}&start_date={start.isoformat()}&end_date={end.isoformat()}",
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Booking analytics",
            label="Realized room revenue",
            value=(
                f"{_money(kpis.realized.room_revenue, response.currency)} · "
                f"{_number(kpis.realized.room_nights)} room nights"
            ),
            date_range=_range(response.start_date, response.end_date),
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Booking analytics",
            label="Booked occupancy / ADR",
            value=(
                f"{_percent(kpis.booked.occupancy)} occupancy · "
                f"{_money(kpis.booked.adr, response.currency)} ADR"
            ),
            date_range=_range(response.start_date, response.end_date),
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Booking analytics",
            label="Cancellation rate",
            value=(
                f"{_percent(kpis.cancellation_rate)} of {_number(kpis.booking_volume)} bookings"
            ),
            date_range=_range(response.start_date, response.end_date),
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Booking analytics",
            label="Lead time / length of stay",
            value=(
                f"{_number(kpis.average_lead_time_days)} days lead · "
                f"{_number(kpis.average_length_of_stay_nights)} nights stay"
            ),
            date_range=_range(response.start_date, response.end_date),
            data_labels=data_labels,
        ),
    ]
    return ToolOutcome(
        summary=(
            f"Realized occupancy was {_percent(kpis.realized.occupancy)} with "
            f"{_money(kpis.realized.adr, response.currency)} ADR and "
            f"{_money(kpis.realized.revpar, response.currency)} RevPAR for "
            f"{_range(response.start_date, response.end_date)}."
        ),
        evidence=evidence,
        warnings=warnings,
        limitations=limitations,
        data_labels=data_labels,
        llm_payload={
            "date_range": _range(response.start_date, response.end_date),
            "currency": response.currency,
            "realized_occupancy": kpis.realized.occupancy,
            "realized_adr": kpis.realized.adr,
            "realized_revpar": kpis.realized.revpar,
            "booking_volume": kpis.booking_volume,
        },
    )


def _forecast_outcome(args: ForecastArgs, ctx: ToolContext) -> ToolOutcome:
    response = forecast_service.forecast(
        ctx.session, ctx.hotel, ctx.profile_id, args.horizon_days, ctx.as_of
    )
    model = response.model
    if model is None:
        return ToolOutcome(
            status="empty",
            summary=(
                f"No demand forecast exists for {ctx.hotel.name}. Train a demand model "
                "before asking about future occupancy."
            ),
            warnings=["Train a demand forecast to enable future demand analysis."],
            data_labels=[],
            llm_payload={"forecast_available": False},
        )

    points = [point for point in response.forecast if point.date >= ctx.as_of]
    data_labels = list(model.data_labels)
    limitations: list[str] = []
    warnings: list[str] = []
    if model.is_stale:
        warnings.append(f"The demand forecast is stale. {model.stale_reason}")
    if len(points) < args.horizon_days:
        warnings.append(
            "The stored forecast does not cover the full requested horizon from the "
            "hotel's local date; no missing days were fabricated."
        )
    if "synthetic" in data_labels:
        limitations.append(
            "Synthetic history limits forecast accuracy claims; use uploaded data for evaluation."
        )
    if not points:
        return ToolOutcome(
            status="empty",
            summary="The stored demand forecast does not cover the current local date.",
            warnings=warnings,
            limitations=limitations,
            data_labels=data_labels,
            llm_payload={"forecast_available": True, "covered_days": 0},
        )

    predicted = sum(point.predicted_room_nights for point in points)
    average_occupancy = sum(point.predicted_occupancy for point in points) / len(points)
    average_nights = predicted / len(points)
    date_range = _range(points[0].date, points[-1].date)
    model_version = f"demand model v{model.version} ({model.model_name})"
    evidence = [
        AgentEvidence(
            source="Demand forecast",
            label="Forecast demand",
            value=(
                f"{_number(average_nights)} room nights/day · "
                f"{_percent(average_occupancy)} occupancy"
            ),
            date_range=date_range,
            model_version=model_version,
            link=f"/dashboard/forecasting?hotel={ctx.hotel.id}&horizon={args.horizon_days}",
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Demand forecast",
            label="Expected room nights",
            value=f"{_number(predicted)} over {len(points)} covered days",
            date_range=date_range,
            model_version=model_version,
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Demand forecast",
            label="Training cutoff",
            value=f"{model.training_cutoff.isoformat()} · {model.model_name}",
            model_version=model_version,
            limitations=warnings[:1],
            data_labels=data_labels,
        ),
    ]
    return ToolOutcome(
        summary=(
            f"The {model_version} predicts {_number(average_nights)} room nights per day "
            f"and {_percent(average_occupancy)} occupancy for {date_range}."
        ),
        evidence=evidence,
        warnings=warnings,
        limitations=limitations,
        data_labels=data_labels,
        llm_payload={
            "forecast_available": True,
            "model_version": model_version,
            "training_cutoff": model.training_cutoff.isoformat(),
            "covered_days": len(points),
            "guidance": "Use forecast, never realized, for future occupancy claims.",
        },
    )


def _cancellation_outcome(args: CancellationArgs, ctx: ToolContext) -> ToolOutcome:
    response = cancellation_service.risk(
        ctx.session,
        ctx.hotel,
        ctx.profile_id,
        ctx.as_of,
        risk_level=args.risk_level,
        limit=1,
        offset=0,
    )
    model = response.model
    if model is None:
        return ToolOutcome(
            status="empty",
            summary=f"No cancellation risk model exists for {ctx.hotel.name}.",
            warnings=["Train a cancellation model to enable risk analysis."],
            llm_payload={"cancellation_model_available": False},
        )

    distribution = response.distribution
    data_labels = list(model.data_labels)
    selected = model.metrics.selected_model
    test_metrics = model.metrics.test.get(selected)
    roc_auc = test_metrics.roc_auc if test_metrics else None
    brier = test_metrics.brier if test_metrics else None
    positive_rate = model.metrics.positive_rate
    baseline_brier = positive_rate * (1 - positive_rate)
    brier_skill = 1 - brier / baseline_brier if brier is not None and baseline_brier > 0 else None
    reliable = (
        roc_auc is not None and roc_auc >= 0.65 and brier_skill is not None and brier_skill > 0
    )
    limitations: list[str] = []
    warnings: list[str] = []
    reliability_warnings: list[str] = []
    if model.is_stale:
        warnings.append(f"The cancellation model is stale. {model.stale_reason}")
    if not reliable:
        reliability_warnings, reliability_limitations = cancellation_reliability_notes(
            roc_auc, brier_skill
        )
        warnings.extend(reliability_warnings)
        limitations.extend(reliability_limitations)
    if "synthetic" in data_labels:
        limitations.append(
            "Synthetic data limits cancellation calibration claims; this is not live performance."
        )
    limitations.append(
        "Scores cover future confirmed bookings captured at training time; unresolved and "
        "no-show stays are excluded from evaluation."
    )

    model_version = f"cancellation model v{model.version} ({model.model_name})"
    evidence = [
        AgentEvidence(
            source="Cancellation model",
            label="Future cancellation risk",
            value=(
                f"{distribution.high} high · {distribution.medium} medium · "
                f"{distribution.low} low of {distribution.total} scored bookings"
            ),
            model_version=model_version,
            link=f"/dashboard/cancellation?hotel={ctx.hotel.id}",
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Cancellation model",
            label="Average risk probability",
            value=_percent(distribution.average_probability),
            model_version=model_version,
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Cancellation model",
            label="Test ROC-AUC / Brier skill",
            value=(
                f"{_number(roc_auc, 2) if roc_auc is not None else 'n/a'} ROC-AUC · "
                f"{brier_skill:+.2f} Brier skill"
                if brier_skill is not None
                else f"{_number(roc_auc, 2) if roc_auc is not None else 'n/a'} ROC-AUC · n/a"
            ),
            model_version=model_version,
            data_labels=data_labels,
        ),
    ]
    reliability_sentence = " " + " ".join(reliability_warnings) if reliability_warnings else ""
    return ToolOutcome(
        summary=(
            f"{distribution.total} future confirmed bookings were scored; "
            f"{distribution.high} are high risk and the average probability is "
            f"{_percent(distribution.average_probability)}.{reliability_sentence}"
        ).strip(),
        evidence=evidence,
        warnings=warnings,
        limitations=limitations,
        data_labels=data_labels,
        llm_payload={
            "cancellation_model_available": True,
            "model_version": model_version,
            "high": distribution.high,
            "medium": distribution.medium,
            "low": distribution.low,
            "total": distribution.total,
            "average_probability": distribution.average_probability,
            "reliable": reliable,
            "roc_auc": roc_auc,
            "brier_skill": brier_skill,
            "pricing_excluded": not reliable,
        },
    )


def _pricing_outcome(args: PricingRecommendationArgs, ctx: ToolContext) -> ToolOutcome:
    response = pricing_service.recommendation(
        ctx.session, ctx.hotel, ctx.profile_id, args.horizon_days
    )
    run = response.run
    summary = response.summary
    model = response.model
    if run is None or summary is None or model is None:
        return ToolOutcome(
            status="empty",
            summary=(
                f"No {args.horizon_days}-day pricing recommendation run exists for "
                f"{ctx.hotel.name}. An owner or admin can generate one after the forecast "
                "is ready."
            ),
            warnings=["No stored pricing run is available for this horizon."],
            data_labels=list(response.data_labels),
            llm_payload={"pricing_run_available": False},
        )

    data_labels = list(response.data_labels)
    limitations = [
        "Pricing recommendations are deterministic simulations and are advisory only.",
        "Existing reservations are never repriced and no rate is pushed automatically.",
        "Simulated revenue is not a guaranteed or empirically validated uplift.",
    ]
    warnings = list(response.warnings)
    if "synthetic" in data_labels:
        limitations.append(
            "Synthetic data limits real-world accuracy claims for these simulations."
        )
    if model.forecast_is_stale:
        warnings.append(f"The forecast is stale. {model.forecast_stale_reason}")
    model_version = (
        f"forecast v{model.forecast_version} · "
        f"run v{run.version} ({summary.strategy}, {args.horizon_days}d)"
    )
    evidence = [
        AgentEvidence(
            source="Pricing engine",
            label="Latest pricing run",
            value=(
                f"v{run.version} · {summary.strategy} · {summary.days_priced} days priced · "
                f"as of {run.as_of.isoformat()}"
            ),
            model_version=model_version,
            link=f"/dashboard/pricing?hotel={ctx.hotel.id}&horizon={args.horizon_days}",
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Pricing engine",
            label="Average reference versus recommended rate",
            value=(
                f"{_money(summary.average_reference_rate, ctx.hotel.currency)} → "
                f"{_money(summary.average_recommended_rate, ctx.hotel.currency)}"
            ),
            model_version=model_version,
            link=f"/dashboard/pricing?hotel={ctx.hotel.id}&horizon={args.horizon_days}",
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Pricing engine",
            label="Simulated revenue change",
            value=(
                f"{_money(summary.revenue_change, ctx.hotel.currency)} "
                f"({_percent(summary.revenue_change_pct)})"
            ),
            model_version=model_version,
            limitations=["Simulated under identical baseline and recommended assumptions."],
            data_labels=data_labels,
        ),
        AgentEvidence(
            source="Pricing engine",
            label="Held / capacity-limited days",
            value=(f"{summary.held_days} held · {summary.capacity_limited_days} capacity-limited"),
            model_version=model_version,
            data_labels=data_labels,
        ),
    ]
    return ToolOutcome(
        summary=(
            f"The latest {summary.strategy} pricing run (v{run.version}) recommends an "
            f"average rate of {_money(summary.average_recommended_rate, ctx.hotel.currency)} "
            f"versus {_money(summary.average_reference_rate, ctx.hotel.currency)} reference, "
            f"with a simulated revenue change of {_percent(summary.revenue_change_pct)}."
        ),
        evidence=evidence,
        warnings=warnings,
        limitations=limitations,
        data_labels=data_labels,
        llm_payload={
            "pricing_run_available": True,
            "model_version": model_version,
            "average_reference_rate": summary.average_reference_rate,
            "average_recommended_rate": summary.average_recommended_rate,
            "revenue_change_pct": summary.revenue_change_pct,
            "held_days": summary.held_days,
        },
    )


def _scenarios_outcome(args: PricingScenarioArgs, ctx: ToolContext) -> ToolOutcome:
    response = pricing_service.simulate_scenarios(
        ctx.session, ctx.hotel, ctx.profile_id, ctx.as_of, args.horizon_days
    )
    evidence: list[AgentEvidence] = []
    for scenario in response.scenarios:
        evidence.append(
            AgentEvidence(
                source="Pricing scenarios",
                label=f"{scenario.strategy.capitalize()} strategy",
                value=(
                    f"{_money(scenario.average_recommended_rate, ctx.hotel.currency)} average "
                    f"rate · {_percent(scenario.revenue_change_pct)} simulated revenue change"
                ),
                date_range=f"{args.horizon_days}-day horizon from {ctx.as_of.isoformat()}",
                model_version=f"common demand basis: {scenario.common_demand_basis}",
                link=f"/dashboard/pricing?hotel={ctx.hotel.id}&horizon={args.horizon_days}",
                limitations=[
                    f"Native demand basis is {scenario.native_demand_basis}; comparison holds "
                    "forecast-centre demand fixed."
                ],
                data_labels=list(response.data_labels),
            )
        )
    limitations = [
        "The common-scenario comparison holds the forecast-centre demand base fixed so "
        "strategy differences reflect rate caps and thresholds, not different demand.",
        "Elasticity is an explicit simulation assumption, not a learned causal response.",
    ]
    best = max(response.scenarios, key=lambda item: item.revenue_change_pct, default=None)
    comparison_sentence = (
        f" On this common scenario, {best.strategy} has the highest simulated revenue "
        f"change ({_percent(best.revenue_change_pct)}); this is not a guarantee."
        if best is not None
        else ""
    )
    return ToolOutcome(
        summary=(
            f"Compared three pricing strategies on a common forecast-demand scenario for "
            f"the next {args.horizon_days} days.{comparison_sentence}"
        ),
        evidence=evidence,
        warnings=list(response.warnings),
        limitations=limitations,
        data_labels=list(response.data_labels),
        llm_payload={
            "horizon_days": args.horizon_days,
            "best_simulated_strategy": best.strategy if best is not None else None,
            "scenarios": [
                {
                    "strategy": item.strategy,
                    "revenue_change_pct": item.revenue_change_pct,
                    "native_demand_basis": item.native_demand_basis,
                }
                for item in response.scenarios
            ],
        },
    )


def _investigation_outcome(args: RevenueInvestigationArgs, ctx: ToolContext) -> ToolOutcome:
    analytics_end = ctx.as_of - timedelta(days=1)
    analytics_start = analytics_end - timedelta(days=args.analytics_days - 1)
    outcomes = [
        _hotel_outcome(ctx),
        _analytics_outcome(
            RevenueAnalyticsArgs(start_date=analytics_start, end_date=analytics_end), ctx
        ),
        _forecast_outcome(ForecastArgs(horizon_days=args.horizon_days), ctx),
        _cancellation_outcome(CancellationArgs(), ctx),
        _pricing_outcome(PricingRecommendationArgs(horizon_days=args.horizon_days), ctx),
    ]
    evidence: list[AgentEvidence] = []
    warnings: list[str] = []
    limitations: list[str] = []
    data_labels: set[str] = set()
    summaries: list[str] = []
    for outcome in outcomes:
        evidence.extend(outcome.evidence)
        warnings.extend(outcome.warnings)
        limitations.extend(outcome.limitations)
        data_labels.update(outcome.data_labels)
        if outcome.status in ("ok", "empty"):
            summaries.append(outcome.summary)
    status: ToolStatus = "ok" if any(item.status == "ok" for item in outcomes) else "empty"
    return ToolOutcome(
        status=status,
        summary="Comprehensive revenue review. " + " ".join(summaries),
        evidence=evidence[:18],
        warnings=list(dict.fromkeys(warnings)),
        limitations=list(dict.fromkeys(limitations)),
        data_labels=sorted(data_labels),
        llm_payload={
            "investigation": True,
            "hotel": ctx.hotel.name,
            "sections": [
                {"tool": item.tool, "status": item.status, "summary": item.summary}
                for item in outcomes
            ],
        },
    )


_HANDLERS: dict[str, Callable[[Any, ToolContext], ToolOutcome]] = {
    "hotel_details": lambda _args, ctx: _hotel_outcome(ctx),
    "revenue_analytics": _analytics_outcome,
    "demand_forecast": _forecast_outcome,
    "cancellation_risk": _cancellation_outcome,
    "pricing_recommendations": _pricing_outcome,
    "pricing_scenarios": _scenarios_outcome,
    "revenue_investigation": _investigation_outcome,
}


def execute_tool(name: str, raw_args: dict[str, object], ctx: ToolContext) -> ToolOutcome:
    """Validate arguments and execute one allowlisted, read-only tool."""

    if name not in _HANDLERS:
        return ToolOutcome(
            tool=name,
            status="rejected",
            summary=f"Tool '{name}' is not allowlisted.",
            error_code="tool_not_allowed",
        )
    if ctx.expired():
        return ToolOutcome(
            tool=name,
            status="error",
            summary="The analysis time budget was exceeded before this tool ran.",
            error_code="timeout",
        )
    arg_model = TOOL_ARG_MODELS[name]
    try:
        args = arg_model.model_validate(raw_args)
    except ValidationError:
        return ToolOutcome(
            tool=name,
            status="rejected",
            summary="The tool arguments were invalid and the tool was not run.",
            error_code="invalid_arguments",
        )
    try:
        outcome = _HANDLERS[name](args, ctx)
    except AppError as exc:
        return ToolOutcome(
            tool=name,
            status="error",
            summary=exc.message,
            error_code=exc.code,
        )
    except Exception as exc:  # noqa: BLE001 - tools must not crash the workflow
        logger.error(
            "agent_tool_failed tool=%s error_type=%s",
            name,
            type(exc).__name__,
        )
        return ToolOutcome(
            tool=name,
            status="error",
            summary="The analysis tool could not complete for this request.",
            error_code="tool_failed",
        )
    outcome.tool = name
    return outcome
