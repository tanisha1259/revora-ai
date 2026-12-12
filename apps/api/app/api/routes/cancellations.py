"""Cancellation risk API routes."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Query

from app.api.deps import AppSettings, CurrentUser, TenantDb
from app.core.rate_limit import enforce_rate_limit
from app.modules.cancellations import service
from app.modules.cancellations.schemas import CancellationModelSummary, CancellationResponse
from app.modules.hotels import service as hotel_service
from app.modules.ml.lifecycle import hotel_today

router = APIRouter(prefix="/hotels/{hotel_id}/cancellation", tags=["cancellations"])


@router.post(
    "/train", response_model=CancellationModelSummary, summary="Train a cancellation model"
)
def train_cancellation(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    settings: AppSettings,
) -> CancellationModelSummary:
    if settings.rate_limit_enabled:
        enforce_rate_limit("model", str(user.id), settings.model_rate_limit_per_minute, 60)
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.train(session, hotel, user.id, hotel_today(hotel.timezone))
    session.commit()
    return result


@router.get("", response_model=CancellationResponse, summary="Current cancellation risk")
def get_cancellation_risk(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    risk_level: Literal["high", "medium", "low"] | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> CancellationResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.risk(
        session,
        hotel,
        user.id,
        hotel_today(hotel.timezone),
        risk_level=risk_level,
        limit=limit,
        offset=offset,
    )
