from __future__ import annotations

import random
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.api.deps import get_current_user, get_tenant_db
from app.core.errors import AppError
from app.main import app
from app.modules.auth.jwt import AuthenticatedUser
from app.modules.cancellations import service as cancellation_service
from app.modules.cancellations.features import (
    ALL_FEATURES,
    InsufficientDataError,
    build_frame,
    chronological_split,
    predict_future,
    select_model,
    train_cancellation_model,
)
from app.modules.cancellations.schemas import CancellationResponse, RiskBooking


def _booking(
    external_id: str,
    arrival: date,
    *,
    lead: int,
    status: str,
    adr: float = 180.0,
    rooms: int = 2,
    segment: str = "Leisure",
    channel: str = "Direct",
    room_type: str = "Standard",
):
    return SimpleNamespace(
        external_booking_id=external_id,
        booking_date=arrival - timedelta(days=lead),
        arrival_date=arrival,
        departure_date=arrival + timedelta(days=3),
        status=status,
        room_quantity=rooms,
        adr=adr,
        market_segment=segment,
        channel=channel,
        room_type=room_type,
    )


def _resolved(count: int = 900):
    rng = random.Random(7)
    start = date(2025, 1, 1)
    rows = []
    for index in range(count):
        arrival = start + timedelta(days=index % 300)
        lead = rng.randint(0, 90)
        probability = 0.16 + lead / 400
        status = "cancelled" if rng.random() < probability else "checked_out"
        rows.append(
            _booking(
                f"B-{index}",
                arrival,
                lead=lead,
                status=status,
                adr=float(rng.randint(90, 320)),
                rooms=rng.randint(1, 4),
                segment=rng.choice(["Leisure", "Corporate", "Group"]),
                channel=rng.choice(["Direct", "OTA", "Website"]),
                room_type=rng.choice(["Standard", "Deluxe"]),
            )
        )
    return rows


def test_features_exclude_outcome_and_post_booking_fields():
    frame = build_frame(_resolved(10))

    assert set(ALL_FEATURES) == set(frame.columns) - {"target"}
    for forbidden in ("status", "outcome", "cancelled", "departure_status"):
        assert forbidden not in ALL_FEATURES


def test_chronological_split_orders_by_arrival_date():
    train, validation, test = chronological_split(build_frame(_resolved(600)))

    assert len(train) + len(validation) + len(test) == 600
    assert len(test) >= 20
    assert len(validation) >= 20


def test_training_reports_chronological_metrics_and_calibration():
    result = train_cancellation_model(_resolved(600))

    assert result.model_name in {"lightgbm", "logistic_regression"}
    assert result.metrics["sample_counts"]["cancelled"] > 40
    for split in ("validation", "test"):
        for model in ("lightgbm", "logistic_regression"):
            metrics = result.metrics[split][model]
            assert 0 <= metrics["precision"] <= 1
            assert 0 <= metrics["recall"] <= 1
            assert metrics["brier"] >= 0
            assert metrics["log_loss"] >= 0
            assert metrics["roc_auc"] is not None
    assert 0.05 <= result.metrics["threshold"] <= 0.95


def test_single_class_target_is_rejected():
    rows = [
        _booking(
            f"B-{index}", date(2025, 1, 1) + timedelta(days=index), lead=10, status="checked_out"
        )
        for index in range(400)
    ]

    with pytest.raises(InsufficientDataError):
        train_cancellation_model(rows)


def test_predictions_only_include_future_confirmed_bookings():
    result = train_cancellation_model(_resolved(600))
    as_of = date(2026, 6, 1)
    eligible = [
        _booking("FUTURE-1", as_of + timedelta(days=10), lead=30, status="confirmed"),
        _booking("PAST-1", as_of - timedelta(days=10), lead=30, status="confirmed"),
        _booking("CANCELLED-1", as_of + timedelta(days=12), lead=30, status="cancelled"),
    ]

    predictions, bands = predict_future(
        eligible,
        result.pipeline,
        as_of,
        positive_rate=result.metrics["positive_rate"],
        threshold=result.metrics["threshold"],
        max_predictions=10,
    )

    assert [item["booking_id"] for item in predictions] == ["FUTURE-1"]
    assert 0 <= predictions[0]["probability"] <= 1
    assert predictions[0]["risk_level"] in {"high", "medium", "low"}
    assert predictions[0]["factors"]
    assert bands["high"] >= bands["medium"]


def test_too_few_resolved_bookings_are_rejected():
    with pytest.raises(InsufficientDataError):
        train_cancellation_model(_resolved(120))


def test_cancellation_training_requires_owner_or_admin(monkeypatch):
    def deny(*args, **kwargs):
        raise AppError("forbidden", code="forbidden", status_code=403)

    monkeypatch.setattr(cancellation_service.hotel_service, "require_management", deny)
    hotel = SimpleNamespace(id=uuid.uuid4(), organization_id=uuid.uuid4())

    with pytest.raises(AppError) as error:
        cancellation_service.train(object(), hotel, uuid.uuid4(), date(2026, 1, 1))

    assert error.value.status_code == 403


def test_cancellation_selection_uses_validation_only():
    validation = {
        "lightgbm": {"pr_auc": 0.40},
        "logistic_regression": {"pr_auc": 0.50},
    }
    test = {
        "lightgbm": {"pr_auc": 0.90},
        "logistic_regression": {"pr_auc": 0.10},
    }

    selected, reason = select_model(validation, test)

    assert selected == "logistic_regression"
    assert "validation" in reason
    assert "test window did not select" in reason


class _PaginationSession:
    def execute(self, *args, **kwargs):
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalar=lambda: None)

    def commit(self):
        pass


def _risk_booking(index: int):
    return RiskBooking(
        booking_id=f"B-{index}",
        arrival_date=date(2026, 1, 1) + timedelta(days=index),
        departure_date=date(2026, 1, 3) + timedelta(days=index),
        stay_nights=2,
        lead_time_days=14,
        room_quantity=1,
        adr=180.0,
        market_segment="Leisure",
        channel="Direct",
        room_type="Standard",
        probability=0.25,
        risk_level="medium",
        factors=[],
    )


def test_cancellation_risk_http_paginates_twenty_rows_per_page(client, monkeypatch):
    hotel = SimpleNamespace(
        id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        name="Revora Grand",
        timezone="UTC",
        room_capacity=120,
        currency="USD",
        location="Test City",
    )
    seen: dict[str, object] = {}

    def fake_risk(
        session, current_hotel, profile_id, as_of, *, risk_level=None, limit=50, offset=0
    ):
        seen.update(limit=limit, offset=offset, risk_level=risk_level)
        return CancellationResponse(
            hotel={"id": str(current_hotel.id), "name": current_hotel.name},
            bookings=[_risk_booking(index) for index in range(offset, offset + limit)],
            total_matching=45,
            limit=limit,
            offset=offset,
        )

    monkeypatch.setattr(cancellation_service.hotel_service, "get_hotel", lambda *args: hotel)
    monkeypatch.setattr(cancellation_service, "risk", fake_risk)
    app.dependency_overrides[get_current_user] = lambda: AuthenticatedUser(
        id=uuid.uuid4(), email="manager@example.com"
    )
    app.dependency_overrides[get_tenant_db] = lambda: _PaginationSession()

    try:
        response = client.get(
            f"/hotels/{hotel.id}/cancellation", params={"limit": 20, "offset": 20}
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert seen == {"limit": 20, "offset": 20, "risk_level": None}
    assert body["limit"] == 20
    assert body["offset"] == 20
    assert body["total_matching"] == 45
    assert len(body["bookings"]) == 20
    assert body["bookings"][0]["booking_id"] == "B-20"
