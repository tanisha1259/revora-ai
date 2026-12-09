"""Demand forecasting persistence and API-facing services."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.bookings.models import Booking, BookingImport
from app.modules.forecasting.features import (
    InsufficientDataError,
    daily_realized_series,
    train_demand_model,
)
from app.modules.forecasting.models import DemandModelRun
from app.modules.forecasting.schemas import (
    ForecastHistoryPoint,
    ForecastMetrics,
    ForecastModelSummary,
    ForecastPoint,
    ForecastResponse,
)
from app.modules.hotels import service as hotel_service
from app.modules.hotels.models import Hotel
from app.modules.ml.artifacts import save_artifact
from app.modules.ml.lifecycle import acquire_training_lock, freshness

ASSUMPTIONS = [
    "Forecasts are constrained room-night demand, not observed unconstrained demand.",
    "Realized history excludes current and future nights; capacity limits can censor demand.",
    "Intervals come from one-step validation residuals and widen with the forecast horizon; "
    "they are not unconstrained-demand prediction intervals.",
    "Model selection uses validation WAPE only. The held-out test window is reported once and "
    "never selects the model.",
    "The bounded rolling-origin backtest re-forecasts several 14-day windows recursively; "
    "it is a check on multi-step behaviour, not a guarantee of future accuracy.",
]


def _data_labels(session: Session, hotel: Hotel) -> list[str]:
    labels = session.execute(
        select(BookingImport.data_label)
        .join(Booking, Booking.import_id == BookingImport.id)
        .where(Booking.hotel_id == hotel.id)
        .distinct()
    ).scalars()
    return sorted(set(labels))


def _summary(run: DemandModelRun, stale: bool, reason: str | None) -> ForecastModelSummary:
    return ForecastModelSummary(
        id=run.id,
        version=run.version,
        model_name=run.model_name,
        horizon_days=run.horizon_days,
        training_cutoff=run.training_cutoff,
        trained_at=run.created_at,
        feature_schema=run.feature_schema,
        metrics=ForecastMetrics.model_validate(run.metrics),
        data_labels=run.data_labels,
        is_stale=stale,
        stale_reason=reason,
    )


def train(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, as_of: date
) -> ForecastModelSummary:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    acquire_training_lock(session, hotel.id, "demand")

    bookings = session.execute(
        select(Booking).where(
            Booking.hotel_id == hotel.id,
            Booking.status.in_(("checked_in", "checked_out")),
            Booking.arrival_date < as_of,
        )
    ).scalars()
    series = daily_realized_series(bookings, as_of)
    if len(series) < 180:
        raise AppError(
            "Forecasting needs at least 180 days of realized room-night history.",
            code="insufficient_data",
            status_code=422,
        )

    try:
        result = train_demand_model(series, hotel.room_capacity, as_of)
    except InsufficientDataError as exc:
        raise AppError(str(exc), code="insufficient_data", status_code=422) from exc

    model_id = uuid.uuid4()
    version = (
        session.execute(
            select(func.max(DemandModelRun.version)).where(DemandModelRun.hotel_id == hotel.id)
        ).scalar()
        or 0
    ) + 1
    artifact_path = save_artifact(
        "demand",
        str(model_id),
        {
            "model": result.model,
            "model_name": result.model_name,
            "feature_schema": result.feature_schema,
            "metrics": result.metrics,
            "training_cutoff": (as_of - timedelta(days=1)).isoformat(),
        },
    )
    session.execute(
        DemandModelRun.__table__.insert().values(
            id=model_id,
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            trained_by=profile_id,
            version=version,
            model_name=result.model_name,
            horizon_days=len(result.forecast),
            training_cutoff=as_of - timedelta(days=1),
            feature_schema=result.feature_schema,
            metrics=result.metrics,
            predictions={
                "history": result.history,
                "forecast": result.forecast,
                "assumptions": ASSUMPTIONS,
            },
            data_labels=_data_labels(session, hotel),
            artifact_path=artifact_path,
        )
    )
    run = session.execute(select(DemandModelRun).where(DemandModelRun.id == model_id)).scalar_one()
    return _summary(run, False, None)


def forecast(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, horizon: int, as_of: date
) -> ForecastResponse:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    run = session.execute(
        select(DemandModelRun)
        .where(DemandModelRun.hotel_id == hotel.id)
        .order_by(DemandModelRun.version.desc())
        .limit(1)
    ).scalar_one_or_none()

    hotel_summary = {
        "id": hotel.id,
        "name": hotel.name,
        "timezone": hotel.timezone,
        "room_capacity": hotel.room_capacity,
        "currency": hotel.currency,
        "location": hotel.location,
    }
    if run is None:
        return ForecastResponse(hotel=hotel_summary, assumptions=ASSUMPTIONS)

    stale, reason = freshness(session, hotel.id, run.created_at, run.training_cutoff, as_of)
    stored = run.predictions
    forecast_points = [
        ForecastPoint.model_validate(point) for point in list(stored.get("forecast", []))[:horizon]
    ]
    history_points = [
        ForecastHistoryPoint.model_validate(point) for point in stored.get("history", [])
    ]
    assumptions = list(stored.get("assumptions", ASSUMPTIONS))
    if "synthetic" in run.data_labels:
        assumptions.append(
            "Synthetic data limits real-world accuracy claims; use uploaded history for evaluation."
        )
    return ForecastResponse(
        hotel=hotel_summary,
        model=_summary(run, stale, reason),
        history=history_points,
        forecast=forecast_points,
        assumptions=assumptions,
    )
