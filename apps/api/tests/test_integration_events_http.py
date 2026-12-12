"""HTTP regression tests for API-key booking ingestion parameter binding.

The original defect was that ``_event_values`` bound a Python ``dict`` to a raw
``text()`` parameter. psycopg has no default dumper for ``dict``, so execution
failed client-side with a ``ProgrammingError`` lacking a SQLSTATE and the API
translated it into a 503 ``database_unavailable``. These tests drive the real
endpoint and the real ``get_integration_db`` dependency, faking only database
primitives, and fail if any bound parameter is a mapping.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import ProgrammingError as SqlAlchemyProgrammingError
from sqlalchemy.sql import Select, TextClause

from app.api import deps
from app.api.routes import integrations as integration_routes
from app.core.config import Settings, get_settings
from app.main import app
from app.modules.bookings.models import Booking, IntegrationEvent

HOTEL_ID = uuid.uuid4()
ORG_ID = uuid.uuid4()
CREDENTIAL_ID = uuid.uuid4()
HOTEL = SimpleNamespace(
    id=HOTEL_ID,
    organization_id=ORG_ID,
    name="Harbor",
    timezone="UTC",
    currency="EUR",
    room_capacity=100,
    location="Lisbon",
)


class _FakeResult:
    def __init__(self, value: object | None = None) -> None:
        self._value = value

    def scalar_one_or_none(self) -> object | None:
        return self._value

    def scalar_one(self) -> object:
        assert self._value is not None
        return self._value

    def scalars(self) -> list[object]:
        return [] if self._value is None else [self._value]


class _FakeSession:
    """Minimal session that rejects non-adaptable parameters like psycopg."""

    def __init__(self) -> None:
        self.booking: Booking | None = None
        self.event: IntegrationEvent | None = None
        self.bound_parameters: list[dict[str, object]] = []
        self.committed = False

    def __enter__(self) -> _FakeSession:
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        return None

    def execute(self, statement: object, params: dict[str, object] | None = None) -> _FakeResult:
        values = params or {}
        self.bound_parameters.append(values)
        for value in values.values():
            if isinstance(value, dict):
                # Exactly how psycopg reports an unsupported ``dict`` adapter.
                raise SqlAlchemyProgrammingError(
                    "INSERT INTO integration_events ...",
                    values,
                    orig=psycopg.ProgrammingError("cannot adapt type 'dict'"),
                )

        if isinstance(statement, TextClause):
            sql = " ".join(statement.text.split())
            if sql.startswith("INSERT INTO public.bookings"):
                self.booking = Booking(
                    id=values["id"],
                    organization_id=values["organization_id"],
                    hotel_id=values["hotel_id"],
                    external_booking_id=values["external_booking_id"],
                    source="integration",
                    data_label="uploaded",
                    status=values["status"],
                    adr=values["adr"],
                )
            elif sql.startswith("INSERT INTO public.integration_events"):
                self.event = IntegrationEvent(
                    id=values["id"],
                    organization_id=values["organization_id"],
                    hotel_id=values["hotel_id"],
                    credential_id=values["credential_id"],
                    event_id=values["event_id"],
                    event_type=values["event_type"],
                    event_timestamp=values["event_timestamp"],
                    source=values["source"],
                    external_booking_id=values["external_booking_id"],
                    status=values["status"],
                    message=values["message"],
                    payload=values["payload"],
                    booking_id=values["booking_id"],
                    processed_at=datetime.now(UTC),
                )
            return _FakeResult()

        entity = None
        if isinstance(statement, Select) and statement.column_descriptions:
            entity = statement.column_descriptions[0].get("entity")
        if entity is IntegrationEvent:
            return _FakeResult(self.event)
        if entity is Booking:
            return _FakeResult(self.booking)
        return _FakeResult()


@pytest.fixture
def ingestion_client(monkeypatch):
    session = _FakeSession()
    settings = Settings(rate_limit_enabled=False)

    monkeypatch.setattr(deps, "get_session_factory", lambda: lambda: session)
    monkeypatch.setattr(
        deps,
        "resolve_integration_identity",
        lambda _session, _key_hash: {
            "credential_id": CREDENTIAL_ID,
            "hotel_id": HOTEL_ID,
            "organization_id": ORG_ID,
            "credential_name": "Demo PMS",
        },
    )
    monkeypatch.setattr(deps, "set_integration_identity", lambda *_args: None)
    monkeypatch.setattr(integration_routes.hotel_service, "get_hotel", lambda *_args: HOTEL)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            yield client, session
    finally:
        app.dependency_overrides.pop(get_settings, None)


def _event_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "event_id": "evt-http-1",
        "event_type": "booking.created",
        "event_timestamp": "2026-06-10T12:00:00Z",
        "source": "Demo PMS",
        "external_booking_id": "B-HTTP-1",
        "booking_date": "2026-06-01",
        "arrival_date": "2026-06-10",
        "departure_date": "2026-06-12",
        "status": "confirmed",
        "room_quantity": 1,
        "adr": "10000.00",
        "market_segment": "Leisure",
        "room_type": "Deluxe",
        "channel": "Direct",
    }
    payload.update(overrides)
    return payload


def test_booking_event_binds_json_text_and_processes(ingestion_client):
    client, session = ingestion_client

    response = client.post(
        "/integrations/bookings/events",
        headers={"X-Integration-Key": "rvr_test_key"},
        json=_event_payload(),
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "processed"
    assert session.committed is True
    assert session.event is not None

    # The regression guard: every bound value is a driver-adaptable primitive,
    # and the JSON payload is already serialized text.
    for values in session.bound_parameters:
        assert not any(isinstance(value, (dict, list)) for value in values.values())
    assert isinstance(session.event.payload, str)
    stored = json.loads(session.event.payload)
    assert stored["adr"] == "10000.00"
    assert stored["event_id"] == "evt-http-1"


def test_booking_event_rejects_invalid_key(ingestion_client, monkeypatch):
    client, _session = ingestion_client
    monkeypatch.setattr(deps, "resolve_integration_identity", lambda *_args: None)

    response = client.post(
        "/integrations/bookings/events",
        headers={"X-Integration-Key": "rvr_invalid"},
        json=_event_payload(),
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_integration_key"
