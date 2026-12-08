"""Revenue analytics API route."""

from __future__ import annotations

import uuid
from datetime import date, timedelta

from fastapi import APIRouter

from app.api.deps import CurrentUser, TenantDb
from app.modules.bookings import service
from app.modules.bookings.schemas import AnalyticsResponse
from app.modules.hotels import service as hotel_service

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsResponse, summary="Hotel revenue analytics")
def analytics(
    hotel_id: uuid.UUID,
    user: CurrentUser,
    session: TenantDb,
    start_date: date | None = None,
    end_date: date | None = None,
) -> AnalyticsResponse:
    end = end_date or date.today()
    start = start_date or end - timedelta(days=29)
    hotel = hotel_service.get_hotel(session, hotel_id)
    return service.analytics(session, hotel, user.id, start, end)
