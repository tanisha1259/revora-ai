from app.db.session import DatabaseNotConfiguredError, DatabaseUnavailableError
from app.modules.system import service


def test_readiness_returns_ok_when_database_ping_succeeds(client, monkeypatch):
    monkeypatch.setattr(service, "ping_database", lambda: 4.25)

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "database": "ok",
        "latency_ms": 4.25,
    }
    assert response.headers["X-Request-ID"]


def test_readiness_returns_generic_error_when_database_is_not_configured(client, monkeypatch):
    def fail_ping():
        raise DatabaseNotConfiguredError("postgresql://secret@example.test/database")

    monkeypatch.setattr(service, "ping_database", fail_ping)

    response = client.get("/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "database_not_configured"
    assert body["error"]["message"] == "Database is not configured."
    assert body["error"]["details"] is None
    assert "postgresql://" not in response.text


def test_readiness_hides_internal_database_errors(client, monkeypatch):
    def fail_ping():
        raise DatabaseUnavailableError("password=secret host=example.test")

    monkeypatch.setattr(service, "ping_database", fail_ping)

    response = client.get("/ready")

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "database_unavailable"
    assert body["error"]["message"] == "Database is not available."
    assert body["error"]["details"] is None
    assert "password" not in response.text
    assert "example.test" not in response.text


def test_health_does_not_depend_on_database(client, monkeypatch):
    def fail_ping():
        raise AssertionError("Health must not touch the database.")

    monkeypatch.setattr(service, "ping_database", fail_ping)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
