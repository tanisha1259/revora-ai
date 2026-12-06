import inspect
import uuid

import pytest
from psycopg._queries import PostgresQuery
from psycopg.adapt import Transformer
from sqlalchemy.exc import DBAPIError

from scripts.verify_tenant_isolation import (
    VerificationStageError,
    _expect_blocked,
    _expect_failure,
    _grant_set_role_to_verifier,
    _run_checks,
    _run_existing_user_checks,
    _sqlstate,
    _validate_existing_auth_user_selection,
    parse_args,
    resolve_auth_users,
    validate_runtime_url,
    validate_target,
)
from scripts.verify_tenant_isolation import (
    main as verify_main,
)

REMOTE_URL = "postgresql://postgres.ref:secret@aws-0-us-east-1.pooler.supabase.com:5432/postgres"
AUTH_USER_A = uuid.UUID("11111111-1111-4111-8111-111111111111")
AUTH_USER_B = uuid.UUID("22222222-2222-4222-8222-222222222222")


class _FakeDiag:
    def __init__(self, message_primary: str) -> None:
        self.message_primary = message_primary


class _FakeOrig(Exception):
    def __init__(
        self,
        message: str = "boom",
        *,
        sqlstate: str | None = None,
        pgcode: str | None = None,
        message_primary: str | None = None,
    ) -> None:
        super().__init__(message)
        if sqlstate is not None:
            self.sqlstate = sqlstate
        if pgcode is not None:
            self.pgcode = pgcode
        if message_primary is not None:
            self.diag = _FakeDiag(message_primary)


class _FakeSavepoint:
    def __init__(self) -> None:
        self.rolled_back = False

    def rollback(self) -> None:
        self.rolled_back = True


class _FakeResult:
    def __init__(self, rowcount: int) -> None:
        self.rowcount = rowcount


class _FakeConnection:
    def __init__(self, *, error: DBAPIError | None = None, rowcount: int = 0) -> None:
        self.error = error
        self.rowcount = rowcount
        self.savepoint: _FakeSavepoint | None = None

    def begin_nested(self) -> _FakeSavepoint:
        self.savepoint = _FakeSavepoint()
        return self.savepoint

    def execute(self, statement, parameters=None):
        if self.error is not None:
            raise self.error
        return _FakeResult(self.rowcount)

    def exec_driver_sql(self, statement):
        if self.error is not None:
            raise self.error


def _dbapi_error(
    *,
    sqlstate: str | None = None,
    pgcode: str | None = None,
    message_primary: str | None = None,
) -> DBAPIError:
    return DBAPIError(
        "statement",
        {},
        _FakeOrig(
            sqlstate=sqlstate,
            pgcode=pgcode,
            message_primary=message_primary,
        ),
    )


def test_verify_target_requires_explicit_confirmation():
    with pytest.raises(SystemExit):
        validate_target(
            REMOTE_URL,
            environment="development",
            confirm=None,
            project_ref="ref",
        )


def test_verify_target_requires_development_environment():
    with pytest.raises(SystemExit):
        validate_target(
            REMOTE_URL,
            environment="production",
            confirm="1",
            project_ref="ref",
        )


def test_verify_target_requires_project_ref_for_remote_hosts():
    with pytest.raises(SystemExit):
        validate_target(
            REMOTE_URL,
            environment="development",
            confirm="1",
            project_ref=None,
        )


def test_verify_target_rejects_mismatched_project_ref():
    with pytest.raises(SystemExit):
        validate_target(
            REMOTE_URL,
            environment="development",
            confirm="1",
            project_ref="other-ref",
        )


def test_verify_target_accepts_matching_remote_project():
    target = validate_target(
        REMOTE_URL,
        environment="development",
        confirm="1",
        project_ref="ref",
    )

    assert target.host == "aws-0-us-east-1.pooler.supabase.com"
    assert target.database == "postgres"


def test_verify_target_accepts_local_database():
    target = validate_target(
        "postgresql://postgres:postgres@127.0.0.1:5432/revora_test",
        environment="test",
        confirm="1",
        project_ref=None,
    )

    assert target.host == "127.0.0.1"
    assert target.database == "revora_test"


def test_runtime_url_must_match_the_verified_target():
    target = validate_target(
        REMOTE_URL,
        environment="development",
        confirm="1",
        project_ref="ref",
    )

    runtime_url = validate_runtime_url(
        "postgresql://revora_runtime.ref:secret@aws-0-us-east-1.pooler.supabase.com:5432/postgres",
        target,
    )

    assert runtime_url.startswith("postgresql+psycopg://")
    assert "revora_runtime" in runtime_url


def test_runtime_url_rejects_a_different_database():
    target = validate_target(
        REMOTE_URL,
        environment="development",
        confirm="1",
        project_ref="ref",
    )

    with pytest.raises(SystemExit):
        validate_runtime_url(
            "postgresql://revora_runtime.ref:secret@aws-0-us-east-1.pooler.supabase.com:5432/other",
            target,
        )


def test_runtime_url_rejects_a_privileged_role():
    target = validate_target(
        REMOTE_URL,
        environment="development",
        confirm="1",
        project_ref="ref",
    )

    with pytest.raises(SystemExit):
        validate_runtime_url(
            "postgresql://postgres.ref:secret@aws-0-us-east-1.pooler.supabase.com:5432/postgres",
            target,
        )


def test_expect_failure_accepts_the_expected_denial_sqlstate():
    failures: list[str] = []

    _expect_failure(
        _FakeConnection(error=_dbapi_error(sqlstate="42501")),
        "statement",
        {},
        "cross-tenant insert",
        failures,
        expected_sqlstates={"42501"},
    )

    assert failures == []


def test_expect_failure_reports_unexpected_database_errors():
    failures: list[str] = []

    _expect_failure(
        _FakeConnection(error=_dbapi_error(sqlstate="42P01")),
        "statement",
        {},
        "cross-tenant insert",
        failures,
        expected_sqlstates={"42501"},
    )

    assert len(failures) == 1
    assert "unexpected database error" in failures[0]
    assert "42P01" in failures[0]


def test_expect_blocked_accepts_zero_rows_and_expected_denials():
    zero_rows: list[str] = []
    _expect_blocked(
        _FakeConnection(rowcount=0),
        "statement",
        {},
        "self role elevation",
        zero_rows,
        expected_sqlstates={"42501"},
    )
    assert zero_rows == []

    expected_error: list[str] = []
    _expect_blocked(
        _FakeConnection(error=_dbapi_error(sqlstate="23514")),
        "statement",
        {},
        "last-owner removal",
        expected_error,
        expected_sqlstates={"23514"},
    )
    assert expected_error == []


def test_expect_blocked_reports_unexpected_database_errors():
    failures: list[str] = []

    _expect_blocked(
        _FakeConnection(error=_dbapi_error(sqlstate="23503")),
        "statement",
        {},
        "last-owner removal",
        failures,
        expected_sqlstates={"23514"},
    )

    assert len(failures) == 1
    assert "unexpected database error" in failures[0]
    assert "23503" in failures[0]


def test_sqlstate_falls_back_to_pgcode():
    assert _sqlstate(_dbapi_error(pgcode="42501")) == "42501"


def test_existing_auth_users_are_accepted_from_flags():
    args = parse_args(["--auth-user-a", str(AUTH_USER_A), "--auth-user-b", str(AUTH_USER_B)])

    assert resolve_auth_users(args) == (AUTH_USER_A, AUTH_USER_B)


def test_existing_auth_users_are_accepted_from_the_environment(monkeypatch):
    monkeypatch.setenv("REVORA_VERIFY_AUTH_USER_A", str(AUTH_USER_A))
    monkeypatch.setenv("REVORA_VERIFY_AUTH_USER_B", str(AUTH_USER_B))

    assert resolve_auth_users(parse_args([])) == (AUTH_USER_A, AUTH_USER_B)


def test_existing_auth_user_mode_is_optional(monkeypatch):
    monkeypatch.delenv("REVORA_VERIFY_AUTH_USER_A", raising=False)
    monkeypatch.delenv("REVORA_VERIFY_AUTH_USER_B", raising=False)

    assert resolve_auth_users(parse_args([])) is None


def test_existing_auth_users_must_be_provided_together(monkeypatch):
    monkeypatch.delenv("REVORA_VERIFY_AUTH_USER_A", raising=False)
    monkeypatch.delenv("REVORA_VERIFY_AUTH_USER_B", raising=False)

    with pytest.raises(SystemExit):
        resolve_auth_users(parse_args(["--auth-user-a", str(AUTH_USER_A)]))


def test_existing_auth_users_must_be_distinct():
    args = parse_args(["--auth-user-a", str(AUTH_USER_A), "--auth-user-b", str(AUTH_USER_A)])

    with pytest.raises(SystemExit):
        resolve_auth_users(args)


def test_existing_auth_users_must_be_valid_uuids():
    args = parse_args(["--auth-user-a", "not-a-uuid", "--auth-user-b", str(AUTH_USER_B)])

    with pytest.raises(SystemExit):
        resolve_auth_users(args)


def test_existing_auth_user_selection_accepts_clean_distinct_users():
    _validate_existing_auth_user_selection(
        AUTH_USER_A,
        AUTH_USER_B,
        found_auth_users={AUTH_USER_A, AUTH_USER_B},
        existing_profile_ids=set(),
        has_existing_membership=False,
    )


@pytest.mark.parametrize(
    ("found_auth_users", "existing_profile_ids", "has_existing_membership"),
    [
        ({AUTH_USER_A}, set(), False),
        ({AUTH_USER_A, AUTH_USER_B}, {AUTH_USER_A}, False),
        ({AUTH_USER_A, AUTH_USER_B}, set(), True),
    ],
)
def test_existing_auth_user_selection_fails_closed(
    found_auth_users,
    existing_profile_ids,
    has_existing_membership,
):
    with pytest.raises(SystemExit):
        _validate_existing_auth_user_selection(
            AUTH_USER_A,
            AUTH_USER_B,
            found_auth_users=found_auth_users,
            existing_profile_ids=existing_profile_ids,
            has_existing_membership=has_existing_membership,
        )


def test_existing_auth_user_selection_rejects_duplicate_users():
    with pytest.raises(SystemExit):
        _validate_existing_auth_user_selection(
            AUTH_USER_A,
            AUTH_USER_A,
            found_auth_users={AUTH_USER_A},
            existing_profile_ids=set(),
            has_existing_membership=False,
        )


class _RecordingConnection:
    def __init__(self) -> None:
        self.statements: list[str] = []

    def exec_driver_sql(self, statement: str, parameters=None) -> None:
        self.statements.append(statement)


def test_temporary_role_grant_sql_has_no_driver_placeholders():
    connection = _RecordingConnection()

    _grant_set_role_to_verifier(connection)

    assert len(connection.statements) == 1
    # SQLAlchemy's exec_driver_sql passes an empty parameter set here, and
    # psycopg still parses percent signs in that case. This reproduces the
    # client-side "only '%s', '%b', '%t' are allowed" failure.
    PostgresQuery(Transformer()).convert(connection.statements[0], {})


class _FailingEngine:
    def __init__(self, error: DBAPIError) -> None:
        self.error = error

    def connect(self):
        raise self.error

    def dispose(self) -> None:
        pass


def test_run_checks_reports_the_stage_and_sqlstate():
    engine = _FailingEngine(_dbapi_error(sqlstate="42501"))

    with pytest.raises(VerificationStageError) as info:
        _run_checks(engine, runtime_url=None)

    assert info.value.stage == "starting privileged verification transaction"
    assert info.value.sqlstate == "42501"


def test_existing_user_mode_never_inserts_into_auth_users():
    source = inspect.getsource(_run_existing_user_checks)

    assert "INSERT INTO auth.users" not in source


def test_main_reports_the_stage_and_sqlstate_without_secrets(monkeypatch, capsys):
    monkeypatch.setenv(
        "REVORA_VERIFY_DATABASE_URL",
        "postgresql://postgres:postgres@127.0.0.1:5432/revora_test",
    )
    monkeypatch.setenv("REVORA_VERIFY_ENVIRONMENT", "test")
    monkeypatch.setenv("REVORA_VERIFY_CONFIRM", "1")
    monkeypatch.delenv("REVORA_VERIFY_RUNTIME_URL", raising=False)
    monkeypatch.delenv("REVORA_VERIFY_AUTH_USER_A", raising=False)
    monkeypatch.delenv("REVORA_VERIFY_AUTH_USER_B", raising=False)

    def fail(*args, **kwargs):
        raise VerificationStageError("seeding temporary auth users", "42501")

    monkeypatch.setattr("scripts.verify_tenant_isolation._run_checks", fail)

    assert verify_main([]) == 1

    captured = capsys.readouterr()
    assert "seeding temporary auth users" in captured.err
    assert "42501" in captured.err
    assert "--auth-user-a" in captured.err
    assert "postgres:postgres" not in captured.err
