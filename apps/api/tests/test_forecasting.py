from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.core.errors import AppError
from app.modules.forecasting import service as forecast_service
from app.modules.forecasting.features import (
    FEATURE_COLUMNS,
    InsufficientDataError,
    chronological_split,
    daily_realized_series,
    recursive_forecast,
    rolling_origin_recursive_backtest,
    select_model,
    train_demand_model,
    training_frame,
)
from app.modules.hotels import service as hotel_service
from app.modules.ml.lifecycle import acquire_training_lock


def _booking(arrival: date, nights: int, rooms: int, status: str = "checked_out"):
    return SimpleNamespace(
        arrival_date=arrival,
        departure_date=arrival + timedelta(days=nights),
        status=status,
        room_quantity=rooms,
    )


def _series(days: int = 320):
    start = date(2024, 1, 1)
    return [
        (
            start + timedelta(days=offset),
            40 + 18 * math.sin(offset / 30) + (8 if offset % 7 in (5, 6) else 0),
        )
        for offset in range(days)
    ]


def test_daily_realized_series_excludes_future_and_unrealized_rooms():
    as_of = date(2026, 1, 10)
    bookings = [
        _booking(date(2026, 1, 8), 3, 2),
        _booking(date(2026, 1, 9), 5, 4, status="cancelled"),
        _booking(date(2026, 1, 5), 2, 3, status="confirmed"),
        _booking(date(2026, 1, 9), 1, 1, status="checked_in"),
    ]

    series = daily_realized_series(bookings, as_of)

    assert series[0] == (date(2026, 1, 8), 2.0)
    assert series[-1] == (date(2026, 1, 9), 3.0)
    assert all(day < as_of for day, _ in series)
    assert sum(value for _, value in series) == 5.0


def test_training_rows_use_only_prior_days():
    series = _series(200)
    frame = training_frame(series)

    first = frame.iloc[0]
    assert first["date"] == series[28][0]
    assert first["target"] == series[28][1]
    assert first["lag_1"] == series[27][1]
    assert first["lag_7"] == series[21][1]
    assert first["lag_28"] == series[0][1]
    assert "target" not in FEATURE_COLUMNS
    assert list(frame.columns) == FEATURE_COLUMNS + ["target", "date"]


def test_chronological_split_preserves_time_order():
    frame = training_frame(_series(320))
    train, validation, test = chronological_split(frame)

    assert train["date"].max() < validation["date"].min()
    assert validation["date"].max() < test["date"].min()
    assert len(test) == 60
    assert len(validation) == 60


def test_training_requires_enough_history():
    with pytest.raises(InsufficientDataError):
        train_demand_model(_series(100), 100, date(2026, 1, 1))


def test_forecast_is_nonnegative_and_reports_baseline_and_capacity_flags():
    series = _series(320)
    as_of = series[-1][0] + timedelta(days=1)

    result = train_demand_model(series, capacity=30, as_of=as_of)

    assert result.metrics["validation"]["lightgbm"]["wape"] >= 0
    assert result.metrics["test"]["seasonal_naive"]["mae"] >= 0
    assert result.metrics["selected_model"] in {"lightgbm", "seasonal_naive"}
    assert len(result.forecast) == 90
    assert all(point["predicted_room_nights"] >= 0 for point in result.forecast)
    assert all(point["baseline_room_nights"] >= 0 for point in result.forecast)
    assert all(
        point["lower_bound"] <= point["predicted_room_nights"] <= point["upper_bound"]
        for point in result.forecast
    )
    assert any(point["capacity_limited"] for point in result.forecast)


def test_recursive_forecast_feeds_predictions_back_as_lags():
    history = [50.0] * 40
    points = recursive_forecast(None, history, 100, date(2026, 1, 1), 14, 4.0)

    assert len(points) == 14
    # Seasonal naive uses the same weekday from one week earlier, so the first
    # two weeks are flat once predictions are fed back.
    assert {point["predicted_room_nights"] for point in points} == {50.0}
    assert points[-1]["upper_bound"] > points[0]["upper_bound"]


def test_training_requires_owner_or_admin(monkeypatch):
    def deny(*args, **kwargs):
        raise AppError("forbidden", code="forbidden", status_code=403)

    monkeypatch.setattr(hotel_service, "require_management", deny)
    hotel = SimpleNamespace(id=uuid.uuid4(), organization_id=uuid.uuid4())

    with pytest.raises(AppError) as error:
        forecast_service.train(object(), hotel, uuid.uuid4(), date(2026, 1, 1))

    assert error.value.status_code == 403


def test_training_lock_rejects_concurrent_runs():
    class Session:
        def execute(self, *args, **kwargs):
            return SimpleNamespace(scalar=lambda: False)

    with pytest.raises(AppError) as error:
        acquire_training_lock(Session(), uuid.uuid4(), "demand")

    assert error.value.code == "training_in_progress"


def test_model_selection_uses_validation_only():
    validation = {
        "lightgbm": {"wape": 0.30},
        "seasonal_naive": {"wape": 0.20},
    }
    test = {
        "lightgbm": {"wape": 0.05},
        "seasonal_naive": {"wape": 0.50},
    }

    selected, reason = select_model(validation, test)

    assert selected == "seasonal_naive"
    assert "validation" in reason
    assert "test window did not select" in reason


def test_recursive_backtest_scores_multiple_origins_when_history_allows():
    series = _series(320)
    as_of = series[-1][0] + timedelta(days=1)

    result = rolling_origin_recursive_backtest(series, None, 100, as_of)

    assert result["available"] is True
    assert result["origin_count"] >= 1
    assert result["lightgbm"]["wape"] >= 0
    assert result["lightgbm"]["wape"] == result["seasonal_naive"]["wape"]
