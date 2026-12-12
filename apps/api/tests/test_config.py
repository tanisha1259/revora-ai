import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_database_url_is_normalized_to_psycopg_3():
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:password@example.test:5432/postgres",
    )

    assert (
        settings.get_database_url()
        == "postgresql+psycopg://user:password@example.test:5432/postgres"
    )
    assert settings.database_configured is True


def test_database_url_accepts_postgres_scheme():
    settings = Settings(
        _env_file=None,
        database_url="postgres://user:password@example.test:5432/postgres",
    )

    assert settings.get_database_url() == (
        "postgresql+psycopg://user:password@example.test:5432/postgres"
    )


def test_database_url_rejects_non_postgres_driver():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="mysql://user:password@example.test/db")


def test_database_settings_default_to_unconfigured():
    settings = Settings(_env_file=None, database_url=None)

    assert settings.database_configured is False
    assert settings.get_database_url() is None
    assert settings.database_sslmode == "require"


def test_database_role_names_must_be_identifiers():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_login_role="Revora Runtime")


def test_wildcard_cors_is_rejected():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, cors_origins=["*"])


def test_supabase_auth_configuration_is_non_secret():
    settings = Settings(
        _env_file=None,
        supabase_url="https://example.supabase.co",
        supabase_jwt_audience="authenticated",
        supabase_jwt_issuer="https://example.supabase.co/auth/v1",
    )

    assert settings.supabase_url == "https://example.supabase.co"
    assert settings.supabase_jwt_audience == "authenticated"
    assert settings.supabase_jwt_issuer == "https://example.supabase.co/auth/v1"


def _production_settings(**overrides):
    values = {
        "_env_file": None,
        "environment": "production",
        "database_url": "postgresql://user:password@db.example.test:5432/postgres",
        "supabase_url": "https://example.supabase.co",
        "cors_origins": ["https://revora.example.com"],
    }
    values.update(overrides)
    return Settings(**values)


def test_production_configuration_accepts_explicit_https_origin():
    settings = _production_settings()

    assert settings.environment == "production"
    assert settings.database_configured is True
    assert settings.supabase_auth_configured is True
    assert settings.cors_origins == ["https://revora.example.com"]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"database_url": None}, "REVORA_DATABASE_URL"),
        ({"supabase_url": None}, "REVORA_SUPABASE_URL"),
        (
            {
                "supabase_url": None,
                "supabase_jwt_secret": "placeholder-secret",
                "supabase_jwt_issuer": None,
            },
            "REVORA_SUPABASE_JWT_ISSUER",
        ),
        ({"cors_origins": []}, "REVORA_CORS_ORIGINS"),
        ({"cors_origins": ["http://revora.example.com"]}, "HTTPS origins"),
        ({"cors_origins": ["https://localhost:3000"]}, "local development hosts"),
        ({"cors_origins": ["https://revora.example.com/app"]}, "HTTPS origins"),
        ({"database_sslmode": "disable"}, "require TLS"),
        ({"supabase_url": "http://example.supabase.co"}, "HTTPS"),
        (
            {
                "supabase_url": None,
                "supabase_jwt_secret": "placeholder-secret",
                "supabase_jwt_issuer": "http://example.supabase.co/auth/v1",
            },
            "issuer must use HTTPS",
        ),
        (
            {
                "agent_llm_api_key": "placeholder-key",
                "agent_llm_model": "placeholder-model",
                "agent_llm_base_url": "http://llm.example.com/v1",
            },
            "HTTPS",
        ),
    ],
)
def test_production_configuration_rejects_unsafe_values(overrides, message):
    with pytest.raises(ValidationError, match=message):
        _production_settings(**overrides)


def test_development_configuration_does_not_require_production_secrets():
    settings = Settings(_env_file=None, environment="development")

    assert settings.database_configured is False
    assert settings.cors_origins == ["http://localhost:3000", "http://localhost:3001"]
