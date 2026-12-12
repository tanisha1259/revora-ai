from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppError, sqlstate_from
from app.core.rate_limit import enforce_rate_limit
from app.db.session import (
    DatabaseNotConfiguredError,
    get_session_factory,
    resolve_integration_identity,
    set_integration_identity,
    tenant_session,
)
from app.modules.auth.jwt import (
    AuthConfigurationError,
    AuthenticatedUser,
    TokenVerificationError,
    verify_supabase_jwt,
)
from app.modules.integrations.service import hash_key

logger = logging.getLogger(__name__)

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
        logger.error(
            "tenant_db_failed sqlstate=%s error_type=%s",
            sqlstate_from(exc),
            type(exc).__name__,
        )
        raise AppError(
            "The database is not available.",
            code="database_unavailable",
            status_code=503,
        ) from exc


TenantDb = Annotated[Session, Depends(get_tenant_db)]


IntegrationKey = Annotated[str | None, Header(alias="X-Integration-Key")]


@dataclass(frozen=True)
class IntegrationContext:
    """Resolved API-key identity for a hotel-scoped booking ingestion request."""

    session: Session
    credential_id: uuid.UUID
    hotel_id: uuid.UUID
    organization_id: uuid.UUID
    credential_name: str


def get_integration_db(
    settings: AppSettings,
    raw_key: IntegrationKey = None,
) -> Iterator[IntegrationContext]:
    """Yield a session limited to one credential's hotel booking ingestion.

    The presented key is hashed and resolved through the SECURITY DEFINER
    helper. The transaction only receives the resolved credential id, never the
    plaintext key, and RLS restricts every statement to that hotel.
    """

    if not raw_key:
        raise AppError(
            "An integration API key is required.",
            code="unauthenticated",
            status_code=401,
        )

    try:
        factory = get_session_factory()
        with factory() as session:
            key_hash = hash_key(raw_key)
            if settings.rate_limit_enabled:
                # Keyed by the presented key hash so valid credentials are
                # limited per credential and invalid attempts are still bounded.
                enforce_rate_limit(
                    "integration",
                    key_hash,
                    settings.integration_rate_limit_per_minute,
                    60,
                )
            row = resolve_integration_identity(session, key_hash)
            if row is None:
                raise AppError(
                    "The integration API key is invalid or revoked.",
                    code="invalid_integration_key",
                    status_code=401,
                )
            credential_id = uuid.UUID(str(row["credential_id"]))
            set_integration_identity(session, credential_id)
            try:
                yield IntegrationContext(
                    session=session,
                    credential_id=credential_id,
                    hotel_id=uuid.UUID(str(row["hotel_id"])),
                    organization_id=uuid.UUID(str(row["organization_id"])),
                    credential_name=str(row["credential_name"]),
                )
                session.commit()
            except Exception:
                session.rollback()
                raise
    except DatabaseNotConfiguredError as exc:
        raise AppError(
            "The database is not configured.",
            code="database_not_configured",
            status_code=503,
        ) from exc
    except SQLAlchemyError as exc:
        # Never log SQL, bound parameters, key hashes, or database URLs.
        logger.error(
            "integration_db_failed sqlstate=%s error_type=%s driver_error_type=%s",
            sqlstate_from(exc),
            type(exc).__name__,
            type(getattr(exc, "orig", None)).__name__,
        )
        raise AppError(
            "The database is not available.",
            code="database_unavailable",
            status_code=503,
        ) from exc


IntegrationDb = Annotated[IntegrationContext, Depends(get_integration_db)]
