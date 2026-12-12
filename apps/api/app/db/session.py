import logging
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

APPLICATION_NAME = "revora-ai-api"


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when a database operation is requested without configuration."""


class DatabaseUnavailableError(RuntimeError):
    """Raised when the configured database cannot be reached."""


def create_database_engine(settings: Settings) -> Engine:
    """Create the runtime engine without opening a connection."""

    database_url = settings.get_database_url()
    if not database_url:
        raise DatabaseNotConfiguredError("The runtime database URL is not configured.")

    engine = create_engine(
        database_url,
        pool_pre_ping=True,
        pool_reset_on_return="rollback",
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_timeout=settings.database_pool_timeout_seconds,
        pool_recycle=settings.database_pool_recycle_seconds,
        connect_args={
            "application_name": APPLICATION_NAME,
            "connect_timeout": settings.database_connect_timeout_seconds,
            "sslmode": settings.database_sslmode,
        },
    )

    @event.listens_for(engine, "connect")
    def verify_runtime_login(dbapi_connection: Any, _: Any) -> None:
        """Fail closed if the runtime URL uses a privileged database role."""

        with dbapi_connection.cursor() as cursor:
            cursor.execute("SELECT current_user")
            current_user = cursor.fetchone()[0]

        if current_user != settings.database_login_role:
            raise RuntimeError(
                "The database connection is not using the configured least-privilege role."
            )

    @event.listens_for(engine, "checkout")
    def reset_state_on_checkout(
        dbapi_connection: Any,
        _: Any,
        __: Any,
    ) -> None:
        """Clear transaction-scoped state before a pooled connection is reused."""

        reset_pooled_session_state(dbapi_connection)

    return engine


def reset_pooled_session_state(dbapi_connection: Any) -> None:
    """Reset role and tenant identity so pooled connections cannot leak them."""

    with dbapi_connection.cursor() as cursor:
        cursor.execute("RESET ROLE")
        cursor.execute("RESET app.current_user_id")
        cursor.execute("RESET app.integration_credential_id")


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the lazily created runtime engine.

    The engine is not created during module import, so importing the API never
    opens a database connection.
    """

    return create_database_engine(get_settings())


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def clear_database_caches() -> None:
    """Clear cached engine/session factory instances, primarily for tests."""

    get_session_factory.cache_clear()
    get_engine.cache_clear()


def _apply_tenant_context(connection: Any, user_id: uuid.UUID) -> None:
    if connection.dialect.name != "postgresql":
        return

    role = get_settings().database_runtime_role
    connection.exec_driver_sql(f"SET LOCAL ROLE {role}")
    connection.exec_driver_sql(
        "SELECT set_config('app.current_user_id', %s, true)",
        (str(user_id),),
    )


def _apply_integration_context(connection: Any, credential_id: uuid.UUID) -> None:
    """Apply the API-key ingestion identity for this transaction only.

    The credential id is transaction-local and is always re-derived from a
    hashed key by a SECURITY DEFINER helper before it is set.
    """

    if connection.dialect.name != "postgresql":
        return

    role = get_settings().database_runtime_role
    connection.exec_driver_sql(f"SET LOCAL ROLE {role}")
    connection.exec_driver_sql(
        "SELECT set_config('app.integration_credential_id', %s, true)",
        (str(credential_id),),
    )


@event.listens_for(Session, "after_begin")
def _apply_identity_at_transaction_start(
    session: Session,
    _: Any,
    connection: Any,
) -> None:
    """Apply the verified user identity to each new transaction.

    The runtime login role has no table privileges. Access is only possible
    after switching to the RLS-enabled application role and setting the
    transaction-local user ID. Without an identity, queries fail closed.
    """

    user_id = session.info.get("revora_user_id")
    if user_id:
        _apply_tenant_context(connection, uuid.UUID(str(user_id)))
        return
    credential_id = session.info.get("revora_integration_credential_id")
    if credential_id:
        _apply_integration_context(connection, uuid.UUID(str(credential_id)))


def set_tenant_identity(session: Session, user_id: uuid.UUID | str) -> None:
    """Set the verified user identity used by RLS for the current session."""

    normalized = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(str(user_id))
    session.info["revora_user_id"] = str(normalized)
    if session.in_transaction():
        _apply_tenant_context(session.connection(), normalized)


def set_integration_identity(session: Session, credential_id: uuid.UUID | str) -> None:
    """Set the resolved API-key credential identity for the current session."""

    normalized = (
        credential_id if isinstance(credential_id, uuid.UUID) else uuid.UUID(str(credential_id))
    )
    session.info["revora_integration_credential_id"] = str(normalized)
    if session.in_transaction():
        _apply_integration_context(session.connection(), normalized)


def resolve_integration_identity(session: Session, key_hash: str) -> dict[str, Any] | None:
    """Resolve a hashed API key through the narrow SECURITY DEFINER helper.

    The helper is executed after switching to the RLS application role. It is
    the only operation that can read a credential by hash without an
    authenticated user, and it returns no secret material.
    """

    role = get_settings().database_runtime_role
    session.execute(text(f"SET LOCAL ROLE {role}"))
    row = (
        session.execute(
            text(
                "SELECT credential_id, hotel_id, organization_id, credential_name "
                "FROM app.resolve_integration_credential(:key_hash)"
            ),
            {"key_hash": key_hash},
        )
        .mappings()
        .first()
    )
    session.rollback()
    return dict(row) if row is not None else None


@contextmanager
def tenant_session(user_id: uuid.UUID | str) -> Iterator[Session]:
    """Yield a session scoped to a verified user and commit on success."""

    factory = get_session_factory()
    with factory() as session:
        set_tenant_identity(session, user_id)
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise


def get_db_session() -> Iterator[Session]:
    """FastAPI dependency for a request-scoped session.

    The dependency never auto-commits. Callers must commit explicitly. Any
    exception rolls back the transaction and the context manager closes the
    session.
    """

    factory = get_session_factory()
    with factory() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise


def ping_database() -> float:
    """Check database connectivity and return latency in milliseconds."""

    settings = get_settings()
    if not settings.database_configured:
        raise DatabaseNotConfiguredError("The runtime database URL is not configured.")

    started_at = time.perf_counter()
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except DatabaseNotConfiguredError:
        raise
    except Exception as exc:
        logger.warning(
            "database_connectivity_check_failed error_type=%s",
            type(exc).__name__,
        )
        raise DatabaseUnavailableError("The database is not available.") from exc

    return round((time.perf_counter() - started_at) * 1000, 2)
