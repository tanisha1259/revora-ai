import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {
        "status": "ok",
        "service": "Revora AI API",
        "version": "0.1.0",
    }
    assert response.headers["X-Request-ID"]


def test_version_returns_build_information(client):
    response = client.get("/version")

    assert response.status_code == 200
    assert response.json() == {
        "name": "Revora AI API",
        "version": "0.1.0",
        "environment": "development",
    }


def test_unknown_route_returns_structured_error(client):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "http_error"
    assert body["error"]["message"] == "Not Found"
    assert body["error"]["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    "origin",
    [
        "http://localhost:3000",
        "http://localhost:3001",
    ],
)
def test_cors_allows_configured_development_origins(client, origin):
    response = client.get("/health", headers={"Origin": origin})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["access-control-allow-credentials"] == "true"


def test_cors_rejects_unauthorized_origin(client):
    response = client.get(
        "/health",
        headers={"Origin": "http://malicious.example"},
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_cors_rejects_wildcard_origin():
    with pytest.raises(ValidationError):
        Settings(cors_origins=["*"])
