from fastapi import APIRouter

from app.core.config import get_settings
from app.modules.system.schemas import HealthResponse, ReadinessResponse, VersionResponse
from app.modules.system.service import get_health, get_readiness, get_version

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health() -> HealthResponse:
    return get_health(get_settings())


@router.get("/version", response_model=VersionResponse, summary="Build information")
def version() -> VersionResponse:
    return get_version(get_settings())


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Database readiness check",
    responses={
        503: {
            "description": "Database is not configured or unavailable.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "database_unavailable",
                            "message": "Database is not available.",
                            "details": None,
                            "request_id": "...",
                        }
                    }
                }
            },
        }
    },
)
def readiness() -> ReadinessResponse:
    return get_readiness()
