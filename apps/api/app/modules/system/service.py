from app.core.config import Settings
from app.modules.system.schemas import HealthResponse, VersionResponse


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
