"""Constrained pricing API routes."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import AppSettings, CurrentUser, TenantDb
from app.core.rate_limit import enforce_rate_limit
from app.modules.hotels import service as hotel_service
from app.modules.ml.lifecycle import hotel_today
from app.modules.pricing import service
from app.modules.pricing.schemas import (
    PricingConfigResponse,
    PricingConfigUpdate,
    PricingGenerateRequest,
    PricingResponse,
    PricingScenarioResponse,
)

router = APIRouter(prefix="/hotels/{hotel_id}/pricing", tags=["pricing"])


@router.get("", response_model=PricingResponse, summary="Pricing configuration and latest run")
def get_pricing(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    horizon_days: int = Query(default=30, ge=7, le=90),
) -> PricingResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.recommendation(session, hotel, user.id, horizon_days)


@router.get(
    "/scenarios",
    response_model=PricingScenarioResponse,
    summary="Compare pricing strategies on a common demand scenario",
)
def pricing_scenarios(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    horizon_days: int = Query(default=30, ge=7, le=90),
) -> PricingScenarioResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.simulate_scenarios(
        session, hotel, user.id, hotel_today(hotel.timezone), horizon_days
    )


@router.put("/config", response_model=PricingConfigResponse, summary="Save pricing constraints")
def update_config(
    hotel_id: uuid.UUID,
    payload: PricingConfigUpdate,
    user: CurrentUser,
    session: TenantDb,
) -> PricingConfigResponse:
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.update_config(session, hotel, user.id, payload)
    session.commit()
    return result


@router.post(
    "/recommendations",
    response_model=PricingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a constrained pricing recommendation run",
)
def generate_pricing(
    hotel_id: uuid.UUID,
    payload: PricingGenerateRequest,
    user: CurrentUser,
    session: TenantDb,
    settings: AppSettings,
) -> PricingResponse:
    if settings.rate_limit_enabled:
        enforce_rate_limit("pricing", str(user.id), settings.pricing_rate_limit_per_minute, 60)
    hotel = hotel_service.get_hotel(session, hotel_id)
    result = service.generate(session, hotel, user.id, hotel_today(hotel.timezone), payload)
    session.commit()
    return result
