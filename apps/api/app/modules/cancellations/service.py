"""Cancellation risk persistence and API-facing services."""

from __future__ import annotations

import uuid
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.modules.bookings.models import Booking, BookingImport
from app.modules.cancellations.features import (
    ELIGIBLE_STATUSES,
    MAX_PREDICTIONS,
    RESOLVED_STATUSES,
    InsufficientDataError,
    predict_future,
    train_cancellation_model,
)
from app.modules.cancellations.models import CancellationModelRun
from app.modules.cancellations.schemas import (
    CancellationMetrics,
    CancellationModelSummary,
    CancellationResponse,
    RiskBooking,
    RiskDistribution,
)
from app.modules.hotels import service as hotel_service
from app.modules.hotels.models import Hotel
from app.modules.ml.artifacts import save_artifact
from app.modules.ml.lifecycle import acquire_training_lock, freshness

ASSUMPTIONS = [
    "Only fields known at booking time are used; status and outcome are excluded.",
    "Resolved outcomes include cancellations and completed stays; "
    "no-shows are modeled separately and excluded.",
    "Probabilities are estimates from historical patterns, not guest intent.",
    "Risk levels use probability bands and are not financial guarantees.",
    "Model selection uses validation PR-AUC only; the held-out test window is reported "
    "once and never selects the model.",
    "Discrimination (ROC-AUC, PR-AUC) and calibration (Brier) are measured on historical "
    "samples; weak metrics mean probabilities should not be treated as precise.",
    "At most the first 500 eligible future confirmed bookings are scored at training time; "
    "the distribution and paginated list reflect only scored bookings.",
]


def _data_labels(session: Session, hotel: Hotel) -> list[str]:
    labels = session.execute(
        select(BookingImport.data_label)
        .join(Booking, Booking.import_id == BookingImport.id)
        .where(Booking.hotel_id == hotel.id)
        .distinct()
    ).scalars()
    return sorted(set(labels))


def _summary(
    run: CancellationModelRun, stale: bool, reason: str | None
) -> CancellationModelSummary:
    return CancellationModelSummary(
        id=run.id,
        version=run.version,
        model_name=run.model_name,
        training_cutoff=run.training_cutoff,
        trained_at=run.created_at,
        feature_schema=run.feature_schema,
        metrics=CancellationMetrics.model_validate(run.metrics),
        data_labels=run.data_labels,
        is_stale=stale,
        stale_reason=reason,
    )


def train(
    session: Session, hotel: Hotel, profile_id: uuid.UUID, as_of: date
) -> CancellationModelSummary:
    hotel_service.require_management(session, hotel.organization_id, profile_id)
    acquire_training_lock(session, hotel.id, "cancellation")

    resolved = list(
        session.execute(
            select(Booking).where(
                Booking.hotel_id == hotel.id,
                Booking.status.in_(tuple(RESOLVED_STATUSES)),
                Booking.arrival_date < as_of,
            )
        ).scalars()
    )
    if len(resolved) < 200:
        raise AppError(
            "Cancellation training needs at least 200 resolved bookings.",
            code="insufficient_data",
            status_code=422,
        )
    try:
        result = train_cancellation_model(resolved)
    except InsufficientDataError as exc:
        raise AppError(str(exc), code="insufficient_data", status_code=422) from exc

    eligible = list(
        session.execute(
            select(Booking).where(
                Booking.hotel_id == hotel.id,
                Booking.status.in_(tuple(ELIGIBLE_STATUSES)),
                Booking.arrival_date >= as_of,
            )
        ).scalars()
    )
    predictions, risk_bands = predict_future(
        eligible,
        result.pipeline,
        as_of,
        positive_rate=float(result.metrics["positive_rate"]),
        threshold=float(result.metrics["threshold"]),
    )

    model_id = uuid.uuid4()
    version = (
        session.execute(
            select(func.max(CancellationModelRun.version)).where(
                CancellationModelRun.hotel_id == hotel.id
            )
        ).scalar()
        or 0
    ) + 1
    artifact_path = save_artifact(
        "cancellation",
        str(model_id),
        {
            "pipeline": result.pipeline,
            "model_name": result.model_name,
            "feature_schema": result.feature_schema,
            "metrics": result.metrics,
            "training_cutoff": as_of.isoformat(),
        },
    )
    session.execute(
        CancellationModelRun.__table__.insert().values(
            id=model_id,
            organization_id=hotel.organization_id,
            hotel_id=hotel.id,
            trained_by=profile_id,
            version=version,
            model_name=result.model_name,
            training_cutoff=as_of,
            feature_schema=result.feature_schema,
            metrics=result.metrics,
            predictions={
                "bookings": predictions,
                "risk_bands": risk_bands,
                "assumptions": ASSUMPTIONS,
            },
            data_labels=_data_labels(session, hotel),
            artifact_path=artifact_path,
        )
    )
    run = session.execute(
        select(CancellationModelRun).where(CancellationModelRun.id == model_id)
    ).scalar_one()
    return _summary(run, False, None)


def risk(
    session: Session,
    hotel: Hotel,
    profile_id: uuid.UUID,
    as_of: date,
    *,
    risk_level: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> CancellationResponse:
    hotel_service.require_member(session, hotel.organization_id, profile_id)
    run = session.execute(
        select(CancellationModelRun)
        .where(CancellationModelRun.hotel_id == hotel.id)
        .order_by(CancellationModelRun.version.desc())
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
    scoring_scope = (
        f"Scores cover at most the first {MAX_PREDICTIONS} eligible future confirmed "
        "bookings captured when the model was trained."
    )
    if run is None:
        return CancellationResponse(
            hotel=hotel_summary,
            assumptions=ASSUMPTIONS,
            scoring_limit=MAX_PREDICTIONS,
            scoring_scope=scoring_scope,
        )

    stale, reason = freshness(session, hotel.id, run.created_at, run.training_cutoff, as_of)
    stored = run.predictions
    all_bookings = list(stored.get("bookings", []))
    counts = {"high": 0, "medium": 0, "low": 0}
    for item in all_bookings:
        level = str(item.get("risk_level", "low"))
        if level in counts:
            counts[level] += 1
    total = len(all_bookings)
    average = (
        round(sum(float(item.get("probability", 0)) for item in all_bookings) / total, 4)
        if total
        else 0.0
    )

    filtered = all_bookings
    if risk_level in counts:
        filtered = [item for item in all_bookings if item.get("risk_level") == risk_level]
    total_matching = len(filtered)
    bookings = [RiskBooking.model_validate(item) for item in filtered[offset : offset + limit]]
    assumptions = list(stored.get("assumptions", ASSUMPTIONS))
    if "synthetic" in run.data_labels:
        assumptions.append(
            "Synthetic data limits real-world accuracy claims; "
            "calibration is not evidence of live performance."
        )
    return CancellationResponse(
        hotel=hotel_summary,
        model=_summary(run, stale, reason),
        distribution=RiskDistribution(
            high=counts["high"],
            medium=counts["medium"],
            low=counts["low"],
            total=total,
            average_probability=average,
        ),
        bookings=bookings,
        risk_bands=dict(stored.get("risk_bands", {})),
        assumptions=assumptions,
        total_matching=total_matching,
        limit=limit,
        offset=offset,
        scored_total=total,
        scoring_limit=MAX_PREDICTIONS,
        scoring_scope=scoring_scope,
    )
