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
