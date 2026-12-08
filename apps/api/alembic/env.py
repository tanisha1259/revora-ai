from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine, pool

from app.core.config import get_settings, normalize_database_url
from app.db.base import Base
from app.modules.bookings import models as booking_models  # noqa: F401
from app.modules.cancellations import models as cancellation_models  # noqa: F401
from app.modules.forecasting import models as forecasting_models  # noqa: F401
from app.modules.hotels import models as hotel_models  # noqa: F401
from app.modules.tenancy import models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _normalize_database_url(value: str) -> str:
    try:
        return normalize_database_url(value)
    except ValueError as exc:
        raise RuntimeError(
            "The database URL must use PostgreSQL with the psycopg driver."
        ) from exc


def get_database_url() -> str | None:
    """Resolve the migration URL without ever logging credentials."""

    override = config.attributes.get("database_url")
    if override:
        return _normalize_database_url(str(override))

    settings = get_settings()
    configured_url = settings.get_migration_database_url()
    if configured_url:
        return configured_url

    ini_url = config.get_main_option("sqlalchemy.url")
    if ini_url and ini_url != "postgresql+psycopg://":
        return _normalize_database_url(ini_url)

    return None


def run_migrations_offline() -> None:
    """Render SQL without connecting to a database."""

    url = get_database_url() or "postgresql+psycopg://"
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against the privileged migration connection."""

    url = get_database_url()
    if not url:
        raise RuntimeError(
            "Set REVORA_MIGRATION_DATABASE_URL before running online migrations."
        )

    settings = get_settings()
    connectable = create_engine(
        url,
        poolclass=pool.NullPool,
        connect_args={
            "application_name": "revora-ai-migrations",
            "connect_timeout": settings.database_connect_timeout_seconds,
            "sslmode": settings.database_sslmode,
        },
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
