import re
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(value: str) -> str:
    """Normalize common PostgreSQL URLs to the Psycopg 3 SQLAlchemy driver."""

    normalized = value.strip()
    if normalized.startswith("postgres://"):
        normalized = "postgresql+psycopg://" + normalized[len("postgres://") :]
    elif normalized.startswith("postgresql://"):
        normalized = "postgresql+psycopg://" + normalized[len("postgresql://") :]

    if not normalized.startswith("postgresql+psycopg://"):
        raise ValueError("Database URLs must use PostgreSQL with the psycopg driver.")

    return normalized


def _validate_role_identifier(value: str) -> str:
    role = value.strip()
    if not re.fullmatch(r"[a-z_][a-z0-9_]*", role):
        raise ValueError("Database role names must be lowercase PostgreSQL identifiers.")
    return role


class Settings(BaseSettings):
    """Application settings loaded from environment variables and an optional .env file."""

    app_name: str = "Revora AI API"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    log_level: str = "INFO"
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:3000",
            "http://localhost:3001",
        ]
    )

    supabase_url: str | None = None
    supabase_jwt_audience: str = "authenticated"
    supabase_jwt_issuer: str | None = None
    supabase_jwt_secret: SecretStr | None = None
    supabase_jwks_url: str | None = None

    database_url: SecretStr | None = None
    migration_database_url: SecretStr | None = None
    database_login_role: str = "revora_runtime"
    database_runtime_role: str = "revora_app"
    database_sslmode: Literal[
        "disable",
        "allow",
        "prefer",
        "require",
        "verify-ca",
        "verify-full",
    ] = "require"
    database_connect_timeout_seconds: int = Field(default=10, ge=1, le=60)
    database_pool_size: int = Field(default=5, ge=1, le=20)
    database_max_overflow: int = Field(default=5, ge=0, le=20)
    database_pool_timeout_seconds: int = Field(default=30, ge=1, le=120)
    database_pool_recycle_seconds: int = Field(default=1800, ge=60)
    model_artifact_dir: str = "var/model-artifacts"

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, origins: list[str]) -> list[str]:
        normalized: list[str] = []
        for origin in origins:
            value = origin.strip().rstrip("/")
            if not value:
                continue
            if value == "*":
                raise ValueError(
                    "Wildcard CORS origins are not allowed. Configure explicit origins."
                )
            normalized.append(value)
        return normalized

    @field_validator("database_url", "migration_database_url", mode="before")
    @classmethod
    def validate_database_url(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, SecretStr):
            value = value.get_secret_value()
        if not isinstance(value, str):
            raise ValueError("Database URLs must be strings.")
        if not value.strip():
            return None
        return normalize_database_url(value)

    @field_validator("database_login_role", "database_runtime_role")
    @classmethod
    def validate_role_name(cls, value: str) -> str:
        return _validate_role_identifier(value)

    def get_database_url(self) -> str | None:
        return self.database_url.get_secret_value() if self.database_url else None

    def get_migration_database_url(self) -> str | None:
        if not self.migration_database_url:
            return None
        return self.migration_database_url.get_secret_value()

    def get_supabase_jwt_secret(self) -> str | None:
        if not self.supabase_jwt_secret:
            return None
        return self.supabase_jwt_secret.get_secret_value()

    @property
    def resolved_supabase_issuer(self) -> str | None:
        if self.supabase_jwt_issuer:
            return self.supabase_jwt_issuer.rstrip("/")
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1"
        return None

    @property
    def resolved_supabase_jwks_url(self) -> str | None:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
        return None

    @property
    def supabase_auth_configured(self) -> bool:
        return bool(self.get_supabase_jwt_secret() or self.resolved_supabase_jwks_url)

    @property
    def database_configured(self) -> bool:
        return self.database_url is not None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="REVORA_",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
