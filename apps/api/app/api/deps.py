from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import DatabaseNotConfiguredError, tenant_session
from app.modules.auth.jwt import (
    AuthConfigurationError,
    AuthenticatedUser,
    TokenVerificationError,
    verify_supabase_jwt,
)

bearer_scheme = HTTPBearer(auto_error=False, description="Supabase access token")

Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_current_user(credentials: Credentials, settings: AppSettings) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(
            "Authentication is required.",
            code="unauthenticated",
            status_code=401,
        )

    try:
        return verify_supabase_jwt(credentials.credentials, settings)
    except TokenVerificationError as exc:
        raise AppError(
            "The authentication token is invalid or expired.",
            code="invalid_token",
            status_code=401,
        ) from exc
    except AuthConfigurationError as exc:
        raise AppError(
            "Authentication is not configured.",
            code="auth_not_configured",
            status_code=503,
        ) from exc


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


def get_tenant_db(user: CurrentUser) -> Iterator[Session]:
    """Yield a transaction-scoped session using only the verified JWT identity."""

    try:
        with tenant_session(user.id) as session:
            yield session
    except DatabaseNotConfiguredError as exc:
        raise AppError(
            "The database is not configured.",
            code="database_not_configured",
            status_code=503,
        ) from exc
    except SQLAlchemyError as exc:
        raise AppError(
            "The database is not available.",
            code="database_unavailable",
            status_code=503,
        ) from exc


TenantDb = Annotated[Session, Depends(get_tenant_db)]
