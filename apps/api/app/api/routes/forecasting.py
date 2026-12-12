"""Demand forecasting API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query

from app.api.deps import AppSettings, CurrentUser, TenantDb
from app.core.rate_limit import enforce_rate_limit
from app.modules.forecasting import service
from app.modules.forecasting.schemas import ForecastModelSummary, ForecastResponse
from app.modules.hotels import service as hotel_service
from app.modules.ml.lifecycle import hotel_today

router = APIRouter(prefix="/hotels/{hotel_id}/forecast", tags=["forecasting"])


@router.post("/train", response_model=ForecastModelSummary, summary="Train a demand model")
def train_forecast(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    settings: AppSettings,
) -> ForecastModelSummary:
    if settings.rate_limit_enabled:
        enforce_rate_limit("model", str(user.id), settings.model_rate_limit_per_minute, 60)
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.train(session, hotel, user.id, hotel_today(hotel.timezone))
    session.commit()
    return result


@router.get("", response_model=ForecastResponse, summary="Latest demand forecast")
def get_forecast(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    horizon_days: int = Query(default=30, ge=7, le=90),
) -> ForecastResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.forecast(session, hotel, user.id, horizon_days, hotel_today(hotel.timezone))
