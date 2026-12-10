"""Pricing configuration, recommendation generation, and read services."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.bookings.models import Booking, BookingImport
from app.modules.cancellations.models import CancellationModelRun
from app.modules.forecasting.models import DemandModelRun
from app.modules.hotels import service as hotel_service
from app.modules.hotels.models import Hotel
from app.modules.ml.lifecycle import acquire_run_lock, freshness
from app.modules.pricing.models import PricingConfig, PricingRecommendationRun
from app.modules.pricing.optimizer import DayInput as OptimizerDay
from app.modules.pricing.optimizer import (
    InvalidConstraintsError,
    PricingSettings,
    common_scenario_comparison,
    optimize,
    validate_settings,
)
from app.modules.pricing.schemas import (
    PricingConfigResponse,
    PricingConstraints,
    PricingGenerateRequest,
    PricingModelInfo,
    PricingRecommendation,
    PricingResponse,
    PricingRunSummary,
    PricingScenario,
    PricingScenarioResponse,
    PricingSensitivityPoint,
    PricingSummary,
)

REFERENCE_LOOKBACK_DAYS = 365
MIN_REFERENCE_ROOM_NIGHTS = 30
MIN_WEEKDAY_NIGHTS = 5
ALLOWED_HORIZONS = (7, 14, 30, 90)
CANCELLATION_ROC_AUC_FLOOR = 0.65

DEFAULT_CONSTRAINTS = PricingConstraints(
    min_rate=1.0,
    max_rate=100_000.0,
    max_change_pct=10.0,
    elasticity=1.0,
    rounding="1",
    strategy="balanced",
)

ASSUMPTIONS = [
    "Elasticity is an explicit simulation assumption, not a learned causal response.",
    "Price candidates are bounded by configured floors, ceilings, and maximum daily change.",
    "Existing confirmed reservations are never repriced; only incremental demand is priced.",
    (
        "Forecast demand is already net of historical cancellations; cancellation risk is "
        "applied only to existing reservations, and only when the model passes a reliability gate."
    ),
    "Baseline and recommended revenue use identical demand, capacity, and "
    "cancellation assumptions.",
    "The reference rate is trailing realized ADR, clamped to configured rate bounds.",
    "Simulated revenue is illustrative and is not a guarantee of realized or incremental revenue.",
    "Recommendations are advisory and are never applied to a channel manager automatically.",
]

STRATEGY_ASSUMPTIONS = {
    "conservative": (
        "The conservative strategy prices against the forecast lower bound and applies half of "
        "the configured maximum daily change."
    ),
    "balanced": (
        "The balanced strategy prices against the forecast centre and allows the full configured "
        "maximum daily change."
    ),
    "aggressive": (
        "The aggressive strategy prices against the forecast upper bound and allows the full "
        "configured maximum daily change."
    ),
}


def strategy_assumption(strategy: str) -> str:
    return STRATEGY_ASSUMPTIONS.get(strategy, STRATEGY_ASSUMPTIONS["balanced"])


def _data_labels(session: Session, hotel: Hotel) -> list[str]:
    labels = session.execute(
        select(BookingImport.data_label)
        .join(Booking, Booking.import_id == BookingImport.id)
        .where(Booking.hotel_id == hotel.id)
        .distinct()
    ).scalars()
    return sorted(set(labels))


def _hotel_summary(hotel: Hotel) -> dict[str, object]:
    return {
        "id": hotel.id,
        "name": hotel.name,
        "timezone": hotel.timezone,
        "room_capacity": hotel.room_capacity,
        "currency": hotel.currency,
        "location": hotel.location,
    }


def _settings(constraints: PricingConstraints) -> PricingSettings:
    return PricingSettings(
        min_rate=float(constraints.min_rate),
        max_rate=float(constraints.max_rate),
        max_change_pct=float(constraints.max_change_pct),
        elasticity=float(constraints.elasticity),
        rounding=constraints.rounding,
        strategy=constraints.strategy,
    )


def _validated_settings(constraints: PricingConstraints) -> PricingSettings:
    settings = _settings(constraints)
    try:
        validate_settings(settings)
    except InvalidConstraintsError as exc:
        raise AppError(str(exc), code="invalid_constraints", status_code=422) from exc
    return settings


def _constraints_from_config(config: PricingConfig) -> PricingConstraints:
    return PricingConstraints(
        min_rate=float(config.min_rate),
        max_rate=float(config.max_rate),
        max_change_pct=float(config.max_change_pct),
        elasticity=float(config.elasticity),
        rounding=config.rounding,
        strategy=config.strategy,
    )


def _config_response(config: PricingConfig | None, role: str) -> PricingConfigResponse:
    if config is None:
        return PricingConfigResponse(
            constraints=DEFAULT_CONSTRAINTS,
            persisted=False,
            can_manage=role in hotel_service.MANAGEMENT_ROLES,
        )
    return PricingConfigResponse(
        constraints=_constraints_from_config(config),
        persisted=True,
        can_manage=role in hotel_service.MANAGEMENT_ROLES,
        updated_at=config.updated_at,
    )


def _latest_config(session: Session, hotel: Hotel) -> PricingConfig | None:
    return session.execute(
        select(PricingConfig).where(PricingConfig.hotel_id == hotel.id)
    ).scalar_one_or_none()


def _persist_config(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    constraints: PricingConstraints,
) -> PricingConfig:
    existing = _latest_config(session, hotel)
    values = {
        "min_rate": Decimal(str(constraints.min_rate)),
        "max_rate": Decimal(str(constraints.max_rate)),
        "max_change_pct": Decimal(str(constraints.max_change_pct)),
        "elasticity": Decimal(str(constraints.elasticity)),
        "rounding": constraints.rounding,
        "strategy": constraints.strategy,
        "updated_by": profile_id,
    }
    if existing is None:
        config_id = uuid.uuid4()
        session.execute(
            insert(PricingConfig).values(
                id=config_id,
                organization_id=hotel.organization_id,
                hotel_id=hotel.id,
                **values,
            )
        )
    else:
        session.execute(
            update(PricingConfig).where(PricingConfig.id == existing.id).values(**values)
        )
    return session.execute(
        select(PricingConfig).where(PricingConfig.hotel_id == hotel.id)
    ).scalar_one()


def update_config(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, constraints: PricingConstraints
) -> PricingConfigResponse:
    role = hotel_service.require_management(session, hotel.organization_id, profile_id)
    _validated_settings(constraints)
    config = _persist_config(session, hotel, profile_id, constraints)
    return _config_response(config, role)


def _reference_profile(
    session: Session, hotel: Hotel, as_of: date
) -> tuple[float, dict[int, float], int]:
    """Return overall and weekday realized ADR from the trailing lookback window."""

    start = as_of - timedelta(days=REFERENCE_LOOKBACK_DAYS)
    bookings = list(
        session.execute(
            select(Booking).where(
                Booking.hotel_id == hotel.id,
                Booking.status.in_(("checked_in", "checked_out")),
                Booking.arrival_date < as_of,
                Booking.departure_date > start,
            )
        ).scalars()
    )

    weekday_nights: dict[int, float] = defaultdict(float)
    weekday_revenue: dict[int, float] = defaultdict(float)
    total_nights = 0.0
    total_revenue = 0.0
    for booking in bookings:
        if booking.currency != hotel.currency:
            raise AppError(
                "Bookings in this range use more than one currency; "
                "mixed currencies cannot be priced.",
                code="mixed_currency",
                status_code=409,
            )
        begin = max(booking.arrival_date, start)
        end = min(booking.departure_date, as_of)
        if end <= begin:
            continue
        rooms = float(booking.room_quantity)
        revenue = float(booking.adr) * rooms
        day = begin
        while day < end:
            weekday = day.weekday()
            weekday_nights[weekday] += rooms
            weekday_revenue[weekday] += revenue
            total_nights += rooms
            total_revenue += revenue
            day += timedelta(days=1)

    if total_nights < MIN_REFERENCE_ROOM_NIGHTS:
        raise AppError(
            "Pricing needs at least 30 realized room nights in the trailing year "
            "to derive a reference rate.",
            code="insufficient_history",
            status_code=422,
        )

    overall = total_revenue / total_nights
    weekday_rates = {
        weekday: (
            round(weekday_revenue[weekday] / weekday_nights[weekday], 2)
            if weekday_nights[weekday] >= MIN_WEEKDAY_NIGHTS
            else round(overall, 2)
        )
        for weekday in range(7)
    }
    return round(overall, 2), weekday_rates, int(total_nights)


def _cancellation_context(session: Session, hotel: Hotel, as_of: date) -> dict[str, object]:
    run = session.execute(
        select(CancellationModelRun)
        .where(CancellationModelRun.hotel_id == hotel.id)
        .order_by(CancellationModelRun.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is None:
        return {
            "run": None,
            "reliable": False,
            "reason": "No cancellation model is available; cancellation risk is not applied.",
            "probabilities": {},
            "fallback_probability": 0.0,
            "stale": None,
        }

    stale, stale_reason = freshness(session, hotel.id, run.created_at, run.training_cutoff, as_of)
    metrics = run.metrics or {}
    selected = str(metrics.get("selected_model") or "")
    test_metrics = (metrics.get("test") or {}).get(selected) or {}
    roc_auc = test_metrics.get("roc_auc")
    brier = test_metrics.get("brier")
    positive_rate = float(metrics.get("positive_rate") or 0.0)
    baseline_brier = positive_rate * (1 - positive_rate)
    brier_skill = (
        1 - float(brier) / baseline_brier if brier is not None and baseline_brier > 0 else None
    )

    reliable = (
        roc_auc is not None
        and float(roc_auc) >= CANCELLATION_ROC_AUC_FLOOR
        and brier_skill is not None
        and brier_skill > 0
    )
    if reliable:
        reason = (
            f"Cancellation risk passed the reliability gate "
            f"(test ROC-AUC {float(roc_auc):.2f}, Brier skill {brier_skill:+.2f})."
        )
    elif roc_auc is None:
        reason = (
            "Cancellation metrics are incomplete, so cancellation risk is not applied to pricing."
        )
    elif float(roc_auc) < CANCELLATION_ROC_AUC_FLOOR:
        reason = (
            f"Cancellation test ROC-AUC {float(roc_auc):.2f} is below "
            f"{CANCELLATION_ROC_AUC_FLOOR:.2f}; cancellation risk is not applied to pricing."
        )
    else:
        reason = (
            "Cancellation calibration did not beat the base-rate Brier score; "
            "cancellation risk is not applied to pricing."
        )

    stored = run.predictions or {}
    scores: dict[str, float] = {}
    for item in stored.get("bookings", []):
        try:
            scores[str(item["booking_id"])] = min(
                1.0, max(0.0, float(item.get("probability", 0.0)))
            )
        except (KeyError, TypeError, ValueError):
            continue
    fallback = sum(scores.values()) / len(scores) if scores else min(1.0, max(0.0, positive_rate))
    return {
        "run": run,
        "reliable": reliable,
        "reason": reason,
        "probabilities": scores if reliable else {},
        "fallback_probability": fallback if reliable else 0.0,
        "stale": stale,
        "stale_reason": stale_reason,
        "roc_auc": float(roc_auc) if roc_auc is not None else None,
        "brier_skill": brier_skill,
    }


def _existing_reservations(
    session: Session,
    hotel: Hotel,
    as_of: date,
    horizon: int,
    cancellation: dict[str, object],
) -> dict[str, object]:
    end = as_of + timedelta(days=horizon)
    bookings = list(
        session.execute(
            select(Booking).where(
                Booking.hotel_id == hotel.id,
                Booking.status == "confirmed",
                Booking.arrival_date < end,
                Booking.departure_date > as_of,
            )
        ).scalars()
    )
    probabilities = cancellation.get("probabilities") or {}
    fallback = float(cancellation.get("fallback_probability") or 0.0)
    reliable = bool(cancellation.get("reliable"))

    rooms_by_day: dict[date, float] = defaultdict(float)
    revenue_by_day: dict[date, float] = defaultdict(float)
    expected_rooms = 0.0
    for booking in bookings:
        if booking.currency != hotel.currency:
            raise AppError(
                "Bookings in this range use more than one currency; "
                "mixed currencies cannot be priced.",
                code="mixed_currency",
                status_code=409,
            )
        probability = 0.0
        if reliable:
            probability = float(
                probabilities.get(booking.external_booking_id, fallback)  # type: ignore[union-attr]
            )
        retained = 1.0 - min(1.0, max(0.0, probability))
        begin = max(booking.arrival_date, as_of)
        finish = min(booking.departure_date, end)
        if finish <= begin:
            continue
        rooms = float(booking.room_quantity) * retained
        revenue = float(booking.adr) * float(booking.room_quantity) * retained
        day = begin
        while day < finish:
            rooms_by_day[day] += rooms
            revenue_by_day[day] += revenue
            expected_rooms += rooms
            day += timedelta(days=1)

    return {
        "bookings": len(bookings),
        "rooms_by_day": rooms_by_day,
        "revenue_by_day": revenue_by_day,
        "expected_rooms": expected_rooms,
        "cancellation_applied": reliable,
    }


def _latest_forecast(
    session: Session, hotel: Hotel, as_of: date, horizon: int
) -> tuple[DemandModelRun, list[dict[str, object]], bool, str | None]:
    run = session.execute(
        select(DemandModelRun)
        .where(DemandModelRun.hotel_id == hotel.id)
        .order_by(DemandModelRun.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is None:
        raise AppError(
            "Train a demand forecast before generating pricing recommendations.",
            code="forecast_unavailable",
            status_code=422,
        )

    stored = run.predictions or {}
    stored_points = list(stored.get("forecast", []))
    by_date: dict[date, dict[str, object]] = {}
    for point in stored_points:
        try:
            point_date = date.fromisoformat(str(point["date"]))
        except (KeyError, TypeError, ValueError):
            continue
        if point_date >= as_of:
            by_date[point_date] = point

    if as_of not in by_date:
        raise AppError(
            "The latest demand forecast does not cover the hotel's current local date. "
            "Retrain the forecast before pricing.",
            code="forecast_horizon_unavailable",
            status_code=422,
        )

    points: list[dict[str, object]] = []
    for offset in range(horizon):
        expected = as_of + timedelta(days=offset)
        point = by_date.get(expected)
        if point is None:
            raise AppError(
                "The latest demand forecast does not cover the full requested horizon "
                "from the hotel's current local date. Retrain the forecast first.",
                code="forecast_horizon_unavailable",
                status_code=422,
            )
        points.append(point)

    stale, reason = freshness(session, hotel.id, run.created_at, run.training_cutoff, as_of)
    return run, points, stale, reason


def _build_days(
    hotel: Hotel,
    points: list[dict[str, object]],
    as_of: date,
    weekday_rates: dict[int, float],
    existing: dict[str, object],
    settings: PricingSettings,
) -> list[OptimizerDay]:
    rooms_by_day = existing["rooms_by_day"]
    revenue_by_day = existing["revenue_by_day"]
    days: list[OptimizerDay] = []
    for index, point in enumerate(points):
        try:
            day = date.fromisoformat(str(point["date"]))
        except (KeyError, TypeError, ValueError) as exc:
            raise AppError(
                "The latest demand forecast contains an invalid day and cannot be priced. "
                "Retrain the forecast first.",
                code="forecast_horizon_unavailable",
                status_code=422,
            ) from exc
        if day != as_of + timedelta(days=index):
            raise AppError(
                "The latest demand forecast days are not aligned with the hotel's local date. "
                "Retrain the forecast first.",
                code="forecast_horizon_unavailable",
                status_code=422,
            )
        reference = weekday_rates.get(day.weekday(), 0.0)
        reference = min(max(float(reference), settings.min_rate), settings.max_rate)
        days.append(
            OptimizerDay(
                date=day,
                forecast_room_nights=float(point.get("predicted_room_nights", 0.0)),
                lower_bound=float(point.get("lower_bound", 0.0)),
                upper_bound=float(point.get("upper_bound", 0.0)),
                capacity=float(hotel.room_capacity),
                existing_rooms=float(rooms_by_day.get(day, 0.0)),  # type: ignore[union-attr]
                existing_revenue=float(revenue_by_day.get(day, 0.0)),  # type: ignore[union-attr]
                reference_rate=reference,
            )
        )
    return days


def _warnings(
    hotel: Hotel,
    forecast_stale: bool,
    forecast_reason: str | None,
    cancellation: dict[str, object],
    days: list[OptimizerDay],
    result: object,
    data_labels: list[str],
) -> list[str]:
    warnings: list[str] = []
    if forecast_stale:
        warnings.append(
            f"The latest demand forecast is stale. {forecast_reason or 'Retrain the forecast.'}"
        )
    if cancellation.get("run") is None:
        warnings.append(
            "No cancellation model is available; cancellation risk was not applied to pricing."
        )
    elif not cancellation.get("reliable"):
        warnings.append(f"Cancellation risk is disabled for pricing: {cancellation.get('reason')}")
    elif cancellation.get("stale"):
        warnings.append("The cancellation model is stale, although it passed the reliability gate.")
    if getattr(result, "capacity_limited_days", 0):
        warnings.append(
            f"{result.capacity_limited_days} day(s) are capacity-limited; "
            "incremental demand is capped by available rooms."
        )
    if any(day.existing_rooms > day.capacity for day in days):
        warnings.append(
            "Existing reservations exceed room capacity on at least one day; "
            "no incremental rooms are available on those days."
        )
    if "synthetic" in data_labels:
        warnings.append(
            "Synthetic or sample data limits real-world accuracy claims for these simulations."
        )
    return warnings


def _provenance(
    forecast_run: DemandModelRun,
    forecast_stale: bool,
    forecast_reason: str | None,
    cancellation: dict[str, object],
    overall_reference: float,
    history_nights: int,
    weekday_rates: dict[int, float],
    existing: dict[str, object],
) -> dict[str, object]:
    cancellation_run = cancellation.get("run")
    cancellation_payload = None
    if isinstance(cancellation_run, CancellationModelRun):
        cancellation_payload = {
            "run_id": str(cancellation_run.id),
            "version": cancellation_run.version,
            "model_name": cancellation_run.model_name,
            "training_cutoff": cancellation_run.training_cutoff.isoformat(),
            "is_stale": bool(cancellation.get("stale")),
            "stale_reason": cancellation.get("stale_reason"),
            "reliable": bool(cancellation.get("reliable")),
            "reliability_reason": cancellation.get("reason"),
            "roc_auc": cancellation.get("roc_auc"),
            "brier_skill": cancellation.get("brier_skill"),
        }
    return {
        "forecast": {
            "run_id": str(forecast_run.id),
            "version": forecast_run.version,
            "model_name": forecast_run.model_name,
            "training_cutoff": forecast_run.training_cutoff.isoformat(),
            "is_stale": forecast_stale,
            "stale_reason": forecast_reason,
        },
        "cancellation": cancellation_payload,
        "reference": {
            "lookback_days": REFERENCE_LOOKBACK_DAYS,
            "realized_room_nights": history_nights,
            "overall_rate": overall_reference,
            "weekday_rates": {str(key): value for key, value in weekday_rates.items()},
        },
        "existing": {
            "bookings": existing.get("bookings", 0),
            "expected_room_nights": round(float(existing.get("expected_rooms", 0.0)), 2),
            "cancellation_applied": bool(existing.get("cancellation_applied")),
        },
    }


def _model_info(provenance: dict[str, object]) -> PricingModelInfo:
    forecast = provenance.get("forecast") or {}
    cancellation = provenance.get("cancellation") or {}
    return PricingModelInfo(
        forecast_run_id=forecast["run_id"],
        forecast_version=int(forecast["version"]),
        forecast_model_name=str(forecast["model_name"]),
        forecast_training_cutoff=forecast["training_cutoff"],
        forecast_is_stale=bool(forecast.get("is_stale")),
        forecast_stale_reason=forecast.get("stale_reason"),
        cancellation_run_id=cancellation.get("run_id") if cancellation else None,
        cancellation_version=(
            int(cancellation["version"]) if cancellation and cancellation.get("version") else None
        ),
        cancellation_model_name=cancellation.get("model_name") if cancellation else None,
        cancellation_training_cutoff=cancellation.get("training_cutoff") if cancellation else None,
        cancellation_is_stale=(bool(cancellation["is_stale"]) if cancellation else None),
        cancellation_reliable=bool(cancellation.get("reliable")) if cancellation else False,
        cancellation_reliability_reason=(
            cancellation.get("reliability_reason") if cancellation else None
        ),
        cancellation_roc_auc=(
            float(cancellation["roc_auc"])
            if cancellation and cancellation.get("roc_auc") is not None
            else None
        ),
        cancellation_brier_skill=(
            float(cancellation["brier_skill"])
            if cancellation and cancellation.get("brier_skill") is not None
            else None
        ),
    )


def _run_summary(run: PricingRecommendationRun) -> PricingRunSummary:
    return PricingRunSummary(
        id=run.id,
        version=run.version,
        horizon_days=run.horizon_days,
        strategy=run.strategy,
        as_of=run.as_of,
        created_at=run.created_at,
    )


def _response_for_run(
    hotel: Hotel,
    config: PricingConfig,
    role: str,
    run: PricingRecommendationRun,
    data_labels: list[str],
) -> PricingResponse:
    return PricingResponse(
        hotel=_hotel_summary(hotel),
        config=_config_response(config, role),
        model=_model_info(run.provenance),
        run=_run_summary(run),
        summary=PricingSummary.model_validate(run.summary),
        recommendations=[
            PricingRecommendation.model_validate(item) for item in run.recommendations
        ],
        scenarios=[
            PricingScenario.model_validate(item) for item in (getattr(run, "scenarios", None) or [])
        ],
        sensitivity=[PricingSensitivityPoint.model_validate(item) for item in run.sensitivity],
        assumptions=list(run.assumptions),
        warnings=list(run.warnings),
        data_labels=data_labels,
    )


def recommendation(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, horizon: int
) -> PricingResponse:
    role = hotel_service.require_member(session, hotel.organization_id, profile_id)
    if horizon not in ALLOWED_HORIZONS:
        raise AppError(
            "Pricing horizons are limited to 7, 14, 30, or 90 days.",
            code="invalid_horizon",
            status_code=422,
        )
    config = _latest_config(session, hotel)
    data_labels = _data_labels(session, hotel)
    run = session.execute(
        select(PricingRecommendationRun)
        .where(
            PricingRecommendationRun.hotel_id == hotel.id,
            PricingRecommendationRun.horizon_days == horizon,
        )
        .order_by(PricingRecommendationRun.version.desc())
        .limit(1)
    ).scalar_one_or_none()
    if run is None:
        return PricingResponse(
            hotel=_hotel_summary(hotel),
            config=_config_response(config, role),
            data_labels=data_labels,
        )
    return _response_for_run(hotel, config, role, run, data_labels)  # type: ignore[arg-type]


def generate(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    as_of: date,
    payload: PricingGenerateRequest,
    *,
    persist_config: bool = True,
) -> PricingResponse:
    role = hotel_service.require_management(session, hotel.organization_id, profile_id)
    settings = _validated_settings(payload.constraints)
    acquire_run_lock(session, hotel.id, "pricing", "pricing run")

    forecast_run, points, forecast_stale, forecast_reason = _latest_forecast(
        session, hotel, as_of, payload.horizon_days
    )
    cancellation = _cancellation_context(session, hotel, as_of)
    overall_reference, weekday_rates, history_nights = _reference_profile(session, hotel, as_of)
    existing = _existing_reservations(session, hotel, as_of, payload.horizon_days, cancellation)
    days = _build_days(hotel, points, as_of, weekday_rates, existing, settings)
    try:
        result = optimize(days, settings)
        scenarios = common_scenario_comparison(days, settings)
    except InvalidConstraintsError as exc:
        raise AppError(str(exc), code="invalid_constraints", status_code=422) from exc

    config = (
        _persist_config(session, hotel, profile_id, payload.constraints)
        if persist_config
        else _latest_config(session, hotel)
    )
    data_labels = _data_labels(session, hotel)
    warnings = _warnings(
        hotel, forecast_stale, forecast_reason, cancellation, days, result, data_labels
    )
    provenance = _provenance(
        forecast_run,
        forecast_stale,
        forecast_reason,
        cancellation,
        overall_reference,
        history_nights,
        weekday_rates,
        existing,
    )
    summary = {
        "horizon_days": payload.horizon_days,
        "strategy": settings.strategy,
        "reference_rate": result.reference_rate,
        "average_reference_rate": result.average_reference_rate,
        "average_recommended_rate": result.average_recommended_rate,
        "baseline_revenue": result.baseline_revenue,
        "recommended_revenue": result.recommended_revenue,
        "revenue_change": result.revenue_change,
        "revenue_change_pct": result.revenue_change_pct,
        "days_priced": result.days_priced,
        "capacity_limited_days": result.capacity_limited_days,
        "held_days": result.held_days,
    }
    version = (
        session.execute(
            select(PricingRecommendationRun.version)
            .where(PricingRecommendationRun.hotel_id == hotel.id)
            .order_by(PricingRecommendationRun.version.desc())
            .limit(1)
        ).scalar()
        or 0
    ) + 1
    run_id = uuid.uuid4()
    session.execute(
        insert(PricingRecommendationRun).values(
            id=run_id,
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            created_by=profile_id,
            version=version,
            horizon_days=payload.horizon_days,
            strategy=settings.strategy,
            as_of=as_of,
            reference_rate=Decimal(str(result.reference_rate)),
            config=payload.constraints.model_dump(mode="json"),
            provenance=provenance,
            summary=summary,
            recommendations=[
                {
                    "date": item.date.isoformat(),
                    "reference_rate": item.reference_rate,
                    "recommended_rate": item.recommended_rate,
                    "change_pct": item.change_pct,
                    "demand_basis": item.demand_basis,
                    "demand_multiplier": item.demand_multiplier,
                    "forecast_room_nights": item.forecast_room_nights,
                    "existing_rooms": item.existing_rooms,
                    "expected_incremental_rooms": item.expected_incremental_rooms,
                    "expected_occupancy": item.expected_occupancy,
                    "baseline_revenue": item.baseline_revenue,
                    "recommended_revenue": item.recommended_revenue,
                    "revenue_change": item.revenue_change,
                    "capacity_limited": item.capacity_limited,
                    "explanation": item.explanation,
                }
                for item in result.recommendations
            ],
            scenarios=scenarios,
            sensitivity=result.sensitivity,
            assumptions=[*ASSUMPTIONS, strategy_assumption(settings.strategy)],
            warnings=warnings,
            data_labels=data_labels,
        )
    )
    run = session.execute(
        select(PricingRecommendationRun).where(PricingRecommendationRun.id == run_id)
    ).scalar_one()
    return _response_for_run(hotel, config, role, run, data_labels)


def simulate_scenarios(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    as_of: date,
    horizon: int,
    constraints: PricingConstraints | None = None,
) -> PricingScenarioResponse:
    """Read-only common-scenario comparison; never persists a recommendation run."""

    hotel_service.require_member(session, hotel.organization_id, profile_id)
    if horizon not in ALLOWED_HORIZONS:
        raise AppError(
            "Pricing horizons are limited to 7, 14, 30, or 90 days.",
            code="invalid_horizon",
            status_code=422,
        )
    config = _latest_config(session, hotel)
    effective = constraints or (
        _constraints_from_config(config) if config is not None else DEFAULT_CONSTRAINTS
    )
    settings = _validated_settings(effective)

    forecast_run, points, forecast_stale, forecast_reason = _latest_forecast(
        session, hotel, as_of, horizon
    )
    cancellation = _cancellation_context(session, hotel, as_of)
    overall_reference, weekday_rates, history_nights = _reference_profile(session, hotel, as_of)
    existing = _existing_reservations(session, hotel, as_of, horizon, cancellation)
    days = _build_days(hotel, points, as_of, weekday_rates, existing, settings)
    try:
        scenarios = common_scenario_comparison(days, settings)
    except InvalidConstraintsError as exc:
        raise AppError(str(exc), code="invalid_constraints", status_code=422) from exc

    provenance = _provenance(
        forecast_run,
        forecast_stale,
        forecast_reason,
        cancellation,
        overall_reference,
        history_nights,
        weekday_rates,
        existing,
    )
    data_labels = _data_labels(session, hotel)
    warnings = _warnings(
        hotel, forecast_stale, forecast_reason, cancellation, days, object(), data_labels
    )
    warnings.append(
        "Common-scenario comparison holds the forecast-centre demand base fixed so strategy "
        "differences reflect rate caps and thresholds, not different demand assumptions."
    )
    return PricingScenarioResponse(
        hotel=_hotel_summary(hotel),
        horizon_days=horizon,
        strategy=settings.strategy,
        scenarios=[PricingScenario.model_validate(row) for row in scenarios],
        model=_model_info(provenance),
        assumptions=[
            *ASSUMPTIONS,
            strategy_assumption(settings.strategy),
            "Each strategy is also shown with its native demand basis for disclosure.",
        ],
        warnings=warnings,
        data_labels=data_labels,
    )


def config_snapshot(session: Session, hotel: Hotel, profile_id: uuid.UUID) -> dict[str, object]:
    """Return the current constraint snapshot used to bind an approval."""

    hotel_service.require_member(session, hotel.organization_id, profile_id)
    config = _latest_config(session, hotel)
    constraints = _constraints_from_config(config) if config is not None else DEFAULT_CONSTRAINTS
    return {
        "constraints": constraints.model_dump(mode="json"),
        "persisted": config is not None,
    }


def assert_generate_ready(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    as_of: date,
    horizon: int,
    constraints: PricingConstraints,
) -> None:
    """Revalidate authorization, constraints, and forecast coverage on resume."""

    hotel_service.require_management(session, hotel.organization_id, profile_id)
    if horizon not in ALLOWED_HORIZONS:
        raise AppError(
            "Pricing horizons are limited to 7, 14, 30, or 90 days.",
            code="invalid_horizon",
            status_code=422,
        )
    _validated_settings(constraints)
    _forecast_run, _points, stale, reason = _latest_forecast(session, hotel, as_of, horizon)
    if stale:
        raise AppError(
            "The demand forecast changed or became stale after approval. "
            "Regenerate the proposal before approving it.",
            code="forecast_stale",
            status_code=409,
        )
