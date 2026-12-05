from fastapi import APIRouter

from app.core.config import get_settings
from app.modules.system.schemas import HealthResponse, VersionResponse
from app.modules.system.service import get_health, get_version

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
def health() -> HealthResponse:
    return get_health(get_settings())


@router.get("/version", response_model=VersionResponse, summary="Build information")
def version() -> VersionResponse:
    return get_version(get_settings())
