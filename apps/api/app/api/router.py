from fastapi import APIRouter

from app.api.routes import (
    agent,
    analytics,
    auth,
    bookings,
    cancellations,
    forecasting,
    hotels,
    integrations,
    organizations,
    pricing,
    reservations,
    system,
)

api_router = APIRouter()
api_router.include_router(system.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(hotels.router)
api_router.include_router(bookings.router)
api_router.include_router(bookings.template_router)
api_router.include_router(reservations.router)
api_router.include_router(reservations.freshness_router)
api_router.include_router(integrations.router)
api_router.include_router(integrations.events_router)
api_router.include_router(analytics.router)
api_router.include_router(forecasting.router)
api_router.include_router(cancellations.router)
api_router.include_router(pricing.router)
api_router.include_router(agent.router)
