"""Read-only freshness indicators comparing bookings with stored model runs."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.bookings.models import Booking
from app.modules.bookings.schemas import DataFreshnessResponse
from app.modules.cancellations.models import CancellationModelRun
from app.modules.forecasting.models import DemandModelRun
from app.modules.hotels.models import Hotel
from app.modules.pricing.models import PricingRecommendationRun


def data_freshness(session: Session, hotel: Hotel) -> DataFreshnessResponse:
    latest_booking = session.execute(
        select(func.max(Booking.updated_at)).where(Booking.hotel_id == hotel.id)
    ).scalar_one()
    forecast_at = session.execute(
        select(DemandModelRun.created_at)
        .where(DemandModelRun.hotel_id == hotel.id)
        .order_by(DemandModelRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    cancellation_at = session.execute(
        select(CancellationModelRun.created_at)
        .where(CancellationModelRun.hotel_id == hotel.id)
        .order_by(CancellationModelRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    pricing_at = session.execute(
        select(PricingRecommendationRun.created_at)
        .where(PricingRecommendationRun.hotel_id == hotel.id)
        .order_by(PricingRecommendationRun.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    def newer(run_at):
        return bool(latest_booking and run_at and latest_booking > run_at)

    return DataFreshnessResponse(
        latest_booking_change_at=latest_booking,
        forecast_trained_at=forecast_at,
        cancellation_trained_at=cancellation_at,
        pricing_generated_at=pricing_at,
        bookings_newer_than_forecast=newer(forecast_at),
        bookings_newer_than_cancellation=newer(cancellation_at),
        bookings_newer_than_pricing=newer(pricing_at),
    )
