import re
from functools import lru_cache
from typing import Any, Literal, Self
from urllib.parse import urlparse

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

LOCAL_CORS_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}
PRODUCTION_TLS_MODES = {"require", "verify-ca", "verify-full"}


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

    # Process-local operational protection. Not subscription entitlements.
    rate_limit_enabled: bool = True
    integration_rate_limit_per_minute: int = Field(default=120, ge=1, le=10_000)
    agent_rate_limit_per_minute: int = Field(default=30, ge=1, le=1_000)
    model_rate_limit_per_minute: int = Field(default=10, ge=1, le=1_000)
    pricing_rate_limit_per_minute: int = Field(default=20, ge=1, le=1_000)

    # Optional OpenAI-compatible LLM provider (for example Groq). The agent
    # falls back to a deterministic guided-analysis mode when this is unset.
    agent_llm_api_key: SecretStr | None = None
    agent_llm_base_url: str = "https://api.groq.com/openai/v1"
    agent_llm_model: str | None = None
    agent_llm_timeout_seconds: float = Field(default=20.0, ge=2, le=120)
    agent_llm_max_tokens: int = Field(default=700, ge=64, le=4096)
    agent_llm_temperature: float = Field(default=0.1, ge=0, le=2)
    agent_max_iterations: int = Field(default=4, ge=1, le=8)
    agent_max_tool_calls: int = Field(default=8, ge=1, le=16)
    agent_max_input_chars: int = Field(default=4000, ge=100, le=20000)
    agent_max_history_messages: int = Field(default=12, ge=0, le=40)
    agent_max_runtime_seconds: float = Field(default=30.0, ge=5, le=120)
    agent_approval_ttl_minutes: int = Field(default=60, ge=5, le=1440)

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

    @model_validator(mode="after")
    def validate_production_configuration(self) -> Self:
        """Fail fast on unsafe or incomplete production configuration.

        Development and test settings stay permissive so unit tests can run
        without cloud credentials. Production requires an explicit HTTPS
        frontend origin, a runtime database URL, JWT verification material, and
        TLS to the database. Error messages name variables only.
        """

        if self.environment != "production":
            return self

        missing: list[str] = []
        if not self.database_configured:
            missing.append("REVORA_DATABASE_URL")
        if not self.supabase_auth_configured:
            missing.append("REVORA_SUPABASE_URL or a JWKS/secret plus REVORA_SUPABASE_JWT_ISSUER")
        if not self.cors_origins:
            missing.append("REVORA_CORS_ORIGINS")
        if missing:
            raise ValueError("Production configuration is incomplete: " + ", ".join(missing))

        if self.database_sslmode not in PRODUCTION_TLS_MODES:
            raise ValueError(
                "Production database connections require TLS; set "
                "REVORA_DATABASE_SSLMODE to require, verify-ca, or verify-full."
            )

        for origin in self.cors_origins:
            parsed = urlparse(origin)
            host = (parsed.hostname or "").lower()
            if (
                parsed.scheme != "https"
                or not host
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
                or parsed.username
                or parsed.password
            ):
                raise ValueError(
                    "Production CORS origins must be explicit HTTPS origins without "
                    "paths, credentials, queries, or fragments."
                )
            if host in LOCAL_CORS_HOSTS or host.endswith(".localhost"):
                raise ValueError(
                    "Production CORS origins must not point to local development hosts."
                )

        if self.supabase_url and not self.supabase_url.startswith("https://"):
            raise ValueError("REVORA_SUPABASE_URL must use HTTPS in production.")
        if self.resolved_supabase_issuer and not self.resolved_supabase_issuer.startswith(
            "https://"
        ):
            raise ValueError("The Supabase JWT issuer must use HTTPS in production.")
        if self.resolved_supabase_jwks_url and not self.resolved_supabase_jwks_url.startswith(
            "https://"
        ):
            raise ValueError("The Supabase JWKS URL must use HTTPS in production.")
        if self.agent_llm_configured and not self.agent_llm_base_url.startswith("https://"):
            raise ValueError("REVORA_AGENT_LLM_BASE_URL must use HTTPS in production.")

        return self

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

    def get_agent_llm_api_key(self) -> str | None:
        if not self.agent_llm_api_key:
            return None
        return self.agent_llm_api_key.get_secret_value()

    @property
    def agent_llm_configured(self) -> bool:
        return bool(
            self.get_agent_llm_api_key()
            and self.agent_llm_model
            and self.agent_llm_base_url.rstrip("/")
        )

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
        return bool(
            (self.get_supabase_jwt_secret() or self.resolved_supabase_jwks_url)
            and self.resolved_supabase_issuer
        )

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
