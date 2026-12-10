from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.api.deps import get_current_user, get_tenant_db
from app.core.errors import AppError
from app.main import app
from app.modules.auth.jwt import AuthenticatedUser
from app.modules.hotels import service as hotel_service
from app.modules.pricing import service as pricing_service
from app.modules.pricing.optimizer import (
    DayInput,
    InvalidConstraintsError,
    PricingSettings,
    candidate_prices,
    optimize,
    optimize_day,
)
from app.modules.pricing.schemas import (
    PricingConfigResponse,
    PricingConstraints,
    PricingGenerateRequest,
    PricingResponse,
)


def _settings(**overrides) -> PricingSettings:
    values = {
        "min_rate": 50.0,
        "max_rate": 200.0,
        "max_change_pct": 10.0,
        "elasticity": 0.0,
        "rounding": "1",
        "strategy": "balanced",
    }
    values.update(overrides)
    return PricingSettings(**values)


def _day(**overrides) -> DayInput:
    values = {
        "date": date(2026, 1, 1),
        "forecast_room_nights": 100.0,
        "lower_bound": 80.0,
        "upper_bound": 120.0,
        "capacity": 100.0,
        "existing_rooms": 20.0,
        "existing_revenue": 2000.0,
        "reference_rate": 100.0,
    }
    values.update(overrides)
    return DayInput(**values)


class _Session:
    def __init__(self, value=None, rows=None):
        self.value = value
        self.rows = rows or []

    def execute(self, *args, **kwargs):
        return SimpleNamespace(
            scalar_one_or_none=lambda: self.value,
            scalar=lambda: None,
            scalars=lambda: self.rows,
        )


def test_candidate_prices_respect_bounds_rounding_and_reference():
    prices = candidate_prices(_settings(), 100.0)

    assert prices == sorted(prices)
    assert all(50.0 <= price <= 200.0 for price in prices)
    assert 100.0 in prices
    assert all(price == round(price) for price in prices)


def test_zero_elasticity_increases_revenue_until_the_change_cap():
    result = optimize_day(_day(), _settings(elasticity=0.0))

    assert result.baseline_revenue == 100.0 * 80 + 2000.0
    assert result.recommended_rate == 110.0
    assert result.recommended_revenue == 110.0 * 80 + 2000.0
    assert result.revenue_change == 800.0


def test_capacity_caps_expected_incremental_rooms():
    day = _day(
        forecast_room_nights=200.0,
        lower_bound=180.0,
        upper_bound=220.0,
        existing_rooms=0.0,
        existing_revenue=0.0,
        capacity=100.0,
    )
    result = optimize_day(day, _settings(elasticity=0.0, max_change_pct=20.0))

    assert result.expected_incremental_rooms == 100.0
    assert result.capacity_limited is True
    assert result.recommended_rate == 120.0
    assert result.recommended_revenue == 12000.0


def test_existing_reservations_are_never_repriced():
    result = optimize_day(
        _day(existing_rooms=80.0, existing_revenue=8000.0),
        _settings(elasticity=0.0),
    )

    assert result.baseline_revenue == 100.0 * 20 + 8000.0
    assert result.recommended_revenue == 110.0 * 20 + 8000.0
    assert result.revenue_change == 200.0


def test_zero_demand_holds_the_reference_rate():
    result = optimize_day(
        _day(
            forecast_room_nights=0.0,
            lower_bound=0.0,
            upper_bound=0.0,
            existing_rooms=0.0,
            existing_revenue=0.0,
        ),
        _settings(),
    )

    assert result.recommended_rate == result.reference_rate
    assert result.recommended_revenue == 0.0


def test_optimization_is_deterministic():
    first = optimize([_day()], _settings(elasticity=0.8))
    second = optimize([_day()], _settings(elasticity=0.8))

    assert first == second


def test_invalid_constraints_are_rejected():
    with pytest.raises(InvalidConstraintsError):
        optimize_day(_day(), _settings(min_rate=200.0, max_rate=100.0))


def test_strategies_use_different_demand_bases_and_change_caps():
    day = _day(capacity=200.0, existing_rooms=0.0, existing_revenue=0.0)

    conservative = optimize_day(
        day, _settings(elasticity=0.0, strategy="conservative", max_change_pct=20.0)
    )
    balanced = optimize_day(
        day, _settings(elasticity=0.0, strategy="balanced", max_change_pct=20.0)
    )
    aggressive = optimize_day(
        day, _settings(elasticity=0.0, strategy="aggressive", max_change_pct=20.0)
    )

    assert conservative.recommended_rate == 110.0
    assert balanced.recommended_rate == 120.0
    assert aggressive.recommended_rate == 120.0
    assert conservative.recommended_revenue < balanced.recommended_revenue
    assert balanced.recommended_revenue < aggressive.recommended_revenue


def test_sensitivity_varies_elasticity_but_holds_the_plan():
    result = optimize([_day(capacity=200.0)], _settings(elasticity=1.0))

    assert [row["elasticity"] for row in result.sensitivity] == [0.5, 1.0, 1.5]
    assert len({row["baseline_revenue"] for row in result.sensitivity}) == 1


def test_common_scenario_comparison_holds_forecast_demand_fixed():
    from app.modules.pricing.optimizer import common_scenario_comparison

    day = _day(
        forecast_room_nights=100.0,
        lower_bound=60.0,
        upper_bound=140.0,
        capacity=200.0,
        existing_rooms=0.0,
        existing_revenue=0.0,
    )

    rows = common_scenario_comparison([day], _settings(elasticity=0.0, max_change_pct=20.0))

    assert [row["strategy"] for row in rows] == ["conservative", "balanced", "aggressive"]
    assert {row["common_demand_basis"] for row in rows} == {"forecast_room_nights"}
    assert {row["native_demand_basis"] for row in rows} == {
        "lower_bound",
        "forecast_room_nights",
        "upper_bound",
    }
    # Under a common demand base the strategies differ only by their change cap,
    # so revenue cannot decrease as the cap widens.
    revenues = [row["recommended_revenue"] for row in rows]
    assert revenues[0] <= revenues[1] <= revenues[2]


def test_forecast_coverage_rejects_past_only_forecast(monkeypatch):
    as_of = date(2026, 2, 10)
    run = SimpleNamespace(
        id=uuid.uuid4(),
        version=1,
        created_at=datetime(2026, 2, 1, tzinfo=UTC),
        training_cutoff=date(2026, 1, 31),
        predictions={
            "forecast": [
                {"date": "2026-02-07", "forecast_room_nights": 10},
                {"date": "2026-02-08", "forecast_room_nights": 11},
            ]
        },
    )
    hotel = SimpleNamespace(id=uuid.uuid4())

    with pytest.raises(AppError) as error:
        pricing_service._latest_forecast(_Session(value=run), hotel, as_of, 7)

    assert error.value.code == "forecast_horizon_unavailable"
    assert "current local date" in error.value.message


def test_forecast_coverage_rejects_incomplete_future_horizon(monkeypatch):
    as_of = date(2026, 2, 10)
    points = [{"date": (as_of + timedelta(days=offset)).isoformat()} for offset in range(3)]
    run = SimpleNamespace(
        id=uuid.uuid4(),
        version=1,
        created_at=datetime(2026, 2, 1, tzinfo=UTC),
        training_cutoff=date(2026, 1, 31),
        predictions={"forecast": points},
    )
    hotel = SimpleNamespace(id=uuid.uuid4())

    with pytest.raises(AppError) as error:
        pricing_service._latest_forecast(_Session(value=run), hotel, as_of, 7)

    assert error.value.code == "forecast_horizon_unavailable"
    assert "full requested horizon" in error.value.message


def test_forecast_coverage_aligns_to_local_current_date(monkeypatch):
    as_of = date(2026, 2, 10)
    points = [
        {
            "date": (as_of + timedelta(days=offset)).isoformat(),
            "forecast_room_nights": 50 + offset,
        }
        for offset in range(7)
    ]
    run = SimpleNamespace(
        id=uuid.uuid4(),
        version=3,
        created_at=datetime(2026, 2, 1, tzinfo=UTC),
        training_cutoff=date(2026, 1, 31),
        predictions={"forecast": points},
    )
    monkeypatch.setattr(pricing_service, "freshness", lambda *args, **kwargs: (False, None))

    _run, covered, stale, reason = pricing_service._latest_forecast(
        _Session(value=run), SimpleNamespace(id=uuid.uuid4()), as_of, 7
    )

    assert stale is False and reason is None
    assert [point["date"] for point in covered] == [
        (as_of + timedelta(days=offset)).isoformat() for offset in range(7)
    ]


def test_generation_requires_owner_or_admin(monkeypatch):
    def deny(*args, **kwargs):
        raise AppError("forbidden", code="forbidden", status_code=403)

    monkeypatch.setattr(hotel_service, "require_management", deny)
    hotel = SimpleNamespace(id=uuid.uuid4(), organization_id=uuid.uuid4())
    payload = PricingGenerateRequest(
        horizon_days=30,
        constraints=PricingConstraints(
            min_rate=50,
            max_rate=200,
            max_change_pct=10,
            elasticity=1,
            rounding="1",
            strategy="balanced",
        ),
    )

    with pytest.raises(AppError) as error:
        pricing_service.generate(object(), hotel, uuid.uuid4(), date(2026, 1, 1), payload)

    assert error.value.status_code == 403


def test_generation_requires_a_forecast(monkeypatch):
    monkeypatch.setattr(hotel_service, "require_management", lambda *args, **kwargs: "owner")
    monkeypatch.setattr(pricing_service, "acquire_run_lock", lambda *args, **kwargs: None)
    hotel = SimpleNamespace(
        id=uuid.uuid4(), organization_id=uuid.uuid4(), currency="USD", room_capacity=100
    )
    payload = PricingGenerateRequest(
        horizon_days=30,
        constraints=PricingConstraints(
            min_rate=50,
            max_rate=200,
            max_change_pct=10,
            elasticity=1,
            rounding="1",
            strategy="balanced",
        ),
    )

    with pytest.raises(AppError) as error:
        pricing_service.generate(_Session(None), hotel, uuid.uuid4(), date(2026, 1, 1), payload)

    assert error.value.code == "forecast_unavailable"


def test_reference_profile_rejects_insufficient_history():
    hotel = SimpleNamespace(id=uuid.uuid4(), currency="USD")

    with pytest.raises(AppError) as error:
        pricing_service._reference_profile(_Session(rows=[]), hotel, date(2026, 1, 10))

    assert error.value.code == "insufficient_history"


def _cancellation_run(roc_auc: float, brier: float, probabilities: list[dict] | None = None):
    return SimpleNamespace(
        id=uuid.uuid4(),
        version=1,
        model_name="lightgbm",
        training_cutoff=date(2026, 1, 1),
        created_at=datetime(2026, 1, 2, tzinfo=UTC),
        metrics={
            "selected_model": "lightgbm",
            "positive_rate": 0.2,
            "test": {"lightgbm": {"roc_auc": roc_auc, "brier": brier}},
        },
        predictions={"bookings": probabilities or []},
    )


def test_weak_cancellation_model_is_disabled(monkeypatch):
    monkeypatch.setattr(pricing_service, "freshness", lambda *args, **kwargs: (False, None))
    hotel = SimpleNamespace(id=uuid.uuid4())
    context = pricing_service._cancellation_context(
        _Session(_cancellation_run(0.5, 0.2, [{"booking_id": "B1", "probability": 0.2}])),
        hotel,
        date(2026, 1, 10),
    )

    assert context["reliable"] is False
    assert context["probabilities"] == {}


def test_calibrated_cancellation_model_is_applied(monkeypatch):
    monkeypatch.setattr(pricing_service, "freshness", lambda *args, **kwargs: (False, None))
    hotel = SimpleNamespace(id=uuid.uuid4())
    context = pricing_service._cancellation_context(
        _Session(_cancellation_run(0.85, 0.08, [{"booking_id": "B1", "probability": 0.4}])),
        hotel,
        date(2026, 1, 10),
    )

    assert context["reliable"] is True
    assert context["probabilities"] == {"B1": 0.4}


def test_existing_reservations_apply_only_reliable_cancellation():
    hotel = SimpleNamespace(id=uuid.uuid4(), currency="USD")
    booking = SimpleNamespace(
        external_booking_id="B1",
        currency="USD",
        room_quantity=4,
        adr=100,
        arrival_date=date(2026, 1, 2),
        departure_date=date(2026, 1, 4),
    )

    retained = pricing_service._existing_reservations(
        _Session(rows=[booking]),
        hotel,
        date(2026, 1, 1),
        7,
        {
            "reliable": True,
            "probabilities": {"B1": 0.5},
            "fallback_probability": 0.5,
        },
    )
    unadjusted = pricing_service._existing_reservations(
        _Session(rows=[booking]),
        hotel,
        date(2026, 1, 1),
        7,
        {"reliable": False, "probabilities": {}, "fallback_probability": 0.0},
    )

    assert retained["expected_rooms"] == 4.0
    assert retained["revenue_by_day"][date(2026, 1, 2)] == 200.0
    assert unadjusted["expected_rooms"] == 8.0
    assert unadjusted["revenue_by_day"][date(2026, 1, 3)] == 400.0


def test_membership_is_required_to_read_pricing(monkeypatch):
    def deny(*args, **kwargs):
        raise AppError("Organization not found.", code="organization_not_found", status_code=404)

    monkeypatch.setattr(hotel_service, "require_member", deny)
    hotel = SimpleNamespace(id=uuid.uuid4(), organization_id=uuid.uuid4())

    with pytest.raises(AppError) as error:
        pricing_service.recommendation(_Session(), hotel, uuid.uuid4(), 30)

    assert error.value.status_code == 404


class _RouteSession:
    def execute(self, *args, **kwargs):
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalar=lambda: None)

    def commit(self):
        pass


@pytest.fixture
def pricing_http_client(client, monkeypatch):
    hotel = SimpleNamespace(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        name="Revora Grand",
        timezone="UTC",
        room_capacity=120,
        currency="USD",
        location="Test City",
    )
    monkeypatch.setattr(hotel_service, "get_hotel", lambda session, hotel_id: hotel)
    monkeypatch.setattr(hotel_service, "require_member", lambda *args, **kwargs: "owner")
    monkeypatch.setattr(pricing_service, "_latest_config", lambda *args, **kwargs: None)
    monkeypatch.setattr(pricing_service, "_data_labels", lambda *args, **kwargs: [])

    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=uuid.uuid4(), email="manager@example.com"
    )
    app.dependency_overrides[get_tenant_db] = lambda: _RouteSession()
    yield client, hotel
    app.dependency_overrides.clear()


@pytest.mark.parametrize("horizon", [7, 14, 30, 90])
def test_pricing_http_accepts_every_supported_horizon(pricing_http_client, horizon):
    http, hotel = pricing_http_client

    response = http.get(f"/hotels/{hotel.id}/pricing", params={"horizon_days": horizon})

    assert response.status_code == 200
    body = response.json()
    assert body["run"] is None
    assert body["summary"] is None
    assert body["recommendations"] == []
    assert body["config"]["persisted"] is False
    assert body["config"]["constraints"]["strategy"] == "balanced"


def test_pricing_http_first_time_initialization_returns_defaults(pricing_http_client):
    http, hotel = pricing_http_client

    response = http.get(f"/hotels/{hotel.id}/pricing")

    assert response.status_code == 200
    body = response.json()
    assert body["config"]["constraints"]["min_rate"] == 1.0
    assert body["config"]["constraints"]["max_rate"] == 100000.0
    assert body["config"]["constraints"]["max_change_pct"] == 10.0
    assert body["config"]["constraints"]["elasticity"] == 1.0
    assert body["config"]["constraints"]["rounding"] == "1"
    assert body["run"] is None


def test_pricing_http_rejects_unsupported_horizon(pricing_http_client):
    http, hotel = pricing_http_client

    response = http.get(f"/hotels/{hotel.id}/pricing", params={"horizon_days": 60})

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "invalid_horizon"


def test_pricing_http_rejects_out_of_range_horizon(pricing_http_client):
    http, hotel = pricing_http_client

    response = http.get(f"/hotels/{hotel.id}/pricing", params={"horizon_days": 5})

    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"
    assert body["error"]["details"][0]["loc"] == ["query", "horizon_days"]


def test_pricing_http_config_save_accepts_valid_constraints(pricing_http_client, monkeypatch):
    http, hotel = pricing_http_client
    seen: dict[str, object] = {}

    def fake_update(session, current_hotel, profile_id, constraints):
        seen["constraints"] = constraints
        return PricingConfigResponse(
            constraints=constraints,
            persisted=True,
            can_manage=True,
            updated_at=datetime.now(UTC),
        )

    monkeypatch.setattr(pricing_service, "update_config", fake_update)
    payload = {
        "min_rate": 80,
        "max_rate": 400,
        "max_change_pct": 12,
        "elasticity": 1.2,
        "rounding": "5",
        "strategy": "conservative",
    }

    response = http.put(f"/hotels/{hotel.id}/pricing/config", json=payload)

    assert response.status_code == 200
    assert response.json()["persisted"] is True
    assert seen["constraints"].strategy == "conservative"


def test_pricing_http_config_save_rejects_inverted_rate_bounds(pricing_http_client):
    http, hotel = pricing_http_client
    payload = {
        "min_rate": 400,
        "max_rate": 80,
        "max_change_pct": 12,
        "elasticity": 1.2,
        "rounding": "5",
        "strategy": "balanced",
    }

    response = http.put(f"/hotels/{hotel.id}/pricing/config", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_pricing_http_generation_accepts_horizon_and_constraints(pricing_http_client, monkeypatch):
    http, hotel = pricing_http_client
    seen: dict[str, object] = {}

    def fake_generate(session, current_hotel, profile_id, as_of, payload):
        seen["horizon"] = payload.horizon_days
        return PricingResponse(
            hotel={"id": str(current_hotel.id), "name": current_hotel.name},
            config=PricingConfigResponse(
                constraints=payload.constraints, persisted=True, can_manage=True
            ),
            run=None,
            summary=None,
            recommendations=[],
            sensitivity=[],
            assumptions=[],
            warnings=[],
            data_labels=[],
        )

    monkeypatch.setattr(pricing_service, "generate", fake_generate)
    payload = {
        "horizon_days": 90,
        "constraints": {
            "min_rate": 80,
            "max_rate": 400,
            "max_change_pct": 12,
            "elasticity": 1.2,
            "rounding": "5",
            "strategy": "aggressive",
        },
    }

    response = http.post(f"/hotels/{hotel.id}/pricing/recommendations", json=payload)

    assert response.status_code == 201
    assert seen["horizon"] == 90
    assert response.json()["config"]["constraints"]["strategy"] == "aggressive"
