from app.core.config import Settings
from app.core.errors import AppError
from app.db.session import (
    DatabaseNotConfiguredError,
    DatabaseUnavailableError,
    ping_database,
)
from app.modules.system.schemas import HealthResponse, ReadinessResponse, VersionResponse


def get_health(settings: Settings) -> HealthResponse:
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
    )


def get_version(settings: Settings) -> VersionResponse:
    return VersionResponse(
        name=settings.app_name,
        version=settings.app_version,
        environment=settings.environment,
    )


def get_readiness() -> ReadinessResponse:
    """Check database connectivity without exposing internal details."""

    try:
        latency_ms = ping_database()
    except DatabaseNotConfiguredError as exc:
        raise AppError(
            "Database is not configured.",
            code="database_not_configured",
            status_code=503,
        ) from exc
    except DatabaseUnavailableError as exc:
        raise AppError(
            "Database is not available.",
            code="database_unavailable",
            status_code=503,
        ) from exc

    return ReadinessResponse(
        status="ok",
        database="ok",
        latency_ms=latency_ms,
    )
