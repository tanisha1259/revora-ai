"""Authentication helpers for Supabase-issued JWTs."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from functools import lru_cache

import jwt
from jwt import PyJWKClient

from app.core.config import Settings

ASYMMETRIC_ALGORITHMS = {
    "RS256",
    "RS384",
    "RS512",
    "ES256",
    "ES384",
    "ES512",
    "EdDSA",
}
SYMMETRIC_ALGORITHMS = {"HS256", "HS384", "HS512"}
ALLOWED_ALGORITHMS = ASYMMETRIC_ALGORITHMS | SYMMETRIC_ALGORITHMS


class TokenVerificationError(Exception):
    """The bearer token is missing, malformed, expired, or otherwise invalid."""


class AuthConfigurationError(Exception):
    """JWT verification is not configured for this environment."""


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str | None = None
    full_name: str | None = None


@lru_cache(maxsize=4)
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_keys=True, lifespan=300, timeout=10)


def _metadata_name(metadata: object) -> str | None:
    if not isinstance(metadata, dict):
        return None
    for key in ("full_name", "name"):
        value = metadata.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()[:120]
    return None


def verify_supabase_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """Verify a Supabase access token and return only verified identity claims.

    Both legacy HS256 projects (shared JWT secret) and projects using asymmetric
    signing keys (JWKS) are supported. The algorithm is taken from the token
    header but restricted to an explicit allowlist.
    """

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise TokenVerificationError("The bearer token is malformed.") from exc

    algorithm = header.get("alg")
    if not isinstance(algorithm, str) or algorithm not in ALLOWED_ALGORITHMS:
        raise TokenVerificationError("The bearer token uses an unsupported algorithm.")

    if algorithm in SYMMETRIC_ALGORITHMS:
        secret = settings.get_supabase_jwt_secret()
        if not secret:
            raise AuthConfigurationError(
                "Supabase JWT verification requires REVORA_SUPABASE_JWT_SECRET "
                "for legacy HS256 tokens."
            )
        signing_key = secret
    else:
        jwks_url = settings.resolved_supabase_jwks_url
        if not jwks_url:
            raise AuthConfigurationError(
                "Supabase JWT verification requires REVORA_SUPABASE_URL "
                "or REVORA_SUPABASE_JWKS_URL."
            )
        try:
            signing_key = _jwks_client(jwks_url).get_signing_key_from_jwt(token).key
        except jwt.PyJWTError as exc:
            raise TokenVerificationError(
                "The bearer token signing key could not be resolved."
            ) from exc

    issuer = settings.resolved_supabase_issuer
    if not issuer:
        raise AuthConfigurationError(
            "Supabase JWT verification requires REVORA_SUPABASE_URL or REVORA_SUPABASE_JWT_ISSUER."
        )

    try:
        payload = jwt.decode(
            token,
            signing_key,
            algorithms=[algorithm],
            audience=settings.supabase_jwt_audience,
            issuer=issuer,
            leeway=10,
            options={"require": ["exp", "iat", "sub", "aud", "iss"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenVerificationError("The bearer token is invalid or expired.") from exc

    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise TokenVerificationError("The bearer token has no subject.")
    try:
        user_id = uuid.UUID(subject)
    except ValueError as exc:
        raise TokenVerificationError("The bearer token subject is not a valid UUID.") from exc

    email = payload.get("email")
    return AuthenticatedUser(
        id=user_id,
        email=email if isinstance(email, str) else None,
        full_name=_metadata_name(payload.get("user_metadata")),
    )
