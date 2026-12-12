import uuid

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db import session as db_session


class FakeSession:
    def __init__(self) -> None:
        self.info: dict[str, str] = {}
        self.rolled_back = False
        self.committed = False
        self.closed = False
        self._in_transaction = False

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        self.closed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def commit(self) -> None:
        self.committed = True

    def in_transaction(self) -> bool:
        return self._in_transaction

    def connection(self):
        raise AssertionError("The fake session should not expose a connection.")


class FakeDialect:
    name = "postgresql"


class FakeConnection:
    def __init__(self) -> None:
        self.dialect = FakeDialect()
        self.calls: list[tuple[str, tuple[str, ...] | None]] = []

    def exec_driver_sql(self, sql: str, parameters=None) -> None:
        self.calls.append((sql, parameters))


class FakeCursor:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def execute(self, sql: str) -> None:
        self.calls.append(sql)

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        pass


class FakeDBAPIConnection:
    def __init__(self) -> None:
        self._cursor = FakeCursor()

    def cursor(self) -> FakeCursor:
        return self._cursor


class FakePingConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def execute(self, statement) -> None:
        self.statements.append(str(statement))


class FakePingEngine:
    def __init__(self) -> None:
        self.connection = FakePingConnection()

    def connect(self) -> FakePingConnection:
        return self.connection


def test_engine_requires_database_url():
    with pytest.raises(db_session.DatabaseNotConfiguredError):
        db_session.create_database_engine(Settings(_env_file=None, database_url=None))


def test_engine_uses_configured_pool_and_psycopg_driver():
    settings = Settings(
        _env_file=None,
        database_url="postgresql://user:password@localhost:5432/postgres",
        database_pool_size=2,
        database_max_overflow=1,
    )

    engine = db_session.create_database_engine(settings)
    try:
        assert engine.dialect.name == "postgresql"
        assert engine.url.drivername == "postgresql+psycopg"
        assert engine.pool.size() == 2
    finally:
        engine.dispose()


def test_tenant_identity_is_stored_on_the_session():
    session = FakeSession()
    user_id = uuid.uuid4()

    db_session.set_tenant_identity(session, user_id)

    assert session.info["revora_user_id"] == str(user_id)


def test_tenant_context_switches_to_rls_role_and_sets_transaction_identity(monkeypatch):
    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: Settings(_env_file=None, database_runtime_role="revora_app"),
    )
    connection = FakeConnection()
    user_id = uuid.uuid4()

    db_session._apply_tenant_context(connection, user_id)

    assert connection.calls[0] == ("SET LOCAL ROLE revora_app", None)
    assert connection.calls[1][0] == "SELECT set_config('app.current_user_id', %s, true)"
    assert connection.calls[1][1] == (str(user_id),)


def test_request_scoped_session_rolls_back_and_closes(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr(db_session, "get_session_factory", lambda: lambda: session)
    generator = db_session.get_db_session()

    assert next(generator) is session
    with pytest.raises(RuntimeError):
        generator.throw(RuntimeError("boom"))

    assert session.rolled_back is True
    assert session.closed is True


def test_tenant_session_commits_on_success(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr(db_session, "get_session_factory", lambda: lambda: session)

    with db_session.tenant_session(uuid.uuid4()) as active_session:
        assert active_session is session
        assert "revora_user_id" in active_session.info

    assert session.committed is True
    assert session.closed is True


def test_tenant_session_rolls_back_on_error(monkeypatch):
    session = FakeSession()
    monkeypatch.setattr(db_session, "get_session_factory", lambda: lambda: session)

    with pytest.raises(RuntimeError):
        with db_session.tenant_session(uuid.uuid4()):
            raise RuntimeError("boom")

    assert session.rolled_back is True
    assert session.committed is False
    assert session.closed is True


def test_ping_database_requires_configuration(monkeypatch):
    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: Settings(_env_file=None, database_url=None),
    )

    with pytest.raises(db_session.DatabaseNotConfiguredError):
        db_session.ping_database()


def test_ping_database_wraps_connection_errors(monkeypatch):
    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            database_url="postgresql://user:password@localhost:5432/postgres",
        ),
    )

    def fail_engine():
        raise SQLAlchemyError("internal detail that must not be returned")

    monkeypatch.setattr(db_session, "get_engine", fail_engine)

    with pytest.raises(db_session.DatabaseUnavailableError):
        db_session.ping_database()


def test_pooled_session_state_is_reset_before_reuse():
    connection = FakeDBAPIConnection()

    db_session.reset_pooled_session_state(connection)

    assert connection.cursor().calls == [
        "RESET ROLE",
        "RESET app.current_user_id",
        "RESET app.integration_credential_id",
    ]


def test_ping_database_uses_only_a_privilege_free_probe(monkeypatch):
    monkeypatch.setattr(
        db_session,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            database_url="postgresql://user:password@localhost:5432/postgres",
        ),
    )
    engine = FakePingEngine()
    monkeypatch.setattr(db_session, "get_engine", lambda: engine)

    latency = db_session.ping_database()

    assert latency >= 0
    assert engine.connection.statements == ["SELECT 1"]
