"""Leakage-safe daily demand features, training, and recursive forecasts."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

import lightgbm as lgb
import numpy as np
import pandas as pd

MIN_HISTORY_DAYS = 180
MIN_TRAIN_ROWS = 90
VALIDATION_DAYS = 60
TEST_DAYS = 60
HORIZON_DAYS = 90
RANDOM_STATE = 42

FEATURE_COLUMNS = [
    "dow",
    "month",
    "day_of_month",
    "week_of_year",
    "is_weekend",
    "sin_doy",
    "cos_doy",
    "sin_week",
    "cos_week",
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "rolling_mean_7",
    "rolling_mean_14",
    "rolling_mean_28",
    "rolling_std_7",
]

REALIZED_STATUSES = {"checked_in", "checked_out"}


class InsufficientDataError(ValueError):
    """Not enough resolved demand history to train a model."""


class BookingLike(Protocol):
    arrival_date: date
    departure_date: date
    status: str
    room_quantity: int


@dataclass(frozen=True)
class TrainingResult:
    model_name: str
    selected_reason: str
    metrics: dict[str, object]
    feature_schema: dict[str, object]
    history: list[dict[str, object]]
    forecast: list[dict[str, object]]
    model: object | None
    uncertainty_half_width: float


def daily_realized_series(bookings: Iterable[BookingLike], as_of: date) -> list[tuple[date, float]]:
    """Expand realized stay nights that ended before ``as_of`` into a daily series."""

    nights: dict[date, float] = defaultdict(float)
    for booking in bookings:
        if booking.status not in REALIZED_STATUSES:
            continue
        start = booking.arrival_date
        end = min(booking.departure_date, as_of)
        if end <= start:
            continue
        rooms = float(max(1, booking.room_quantity))
        day = start
        while day < end:
            nights[day] += rooms
            day += timedelta(days=1)

    if not nights:
        return []
    first = min(nights)
    last = as_of - timedelta(days=1)
    return [
        (first + timedelta(days=offset), nights.get(first + timedelta(days=offset), 0.0))
        for offset in range((last - first).days + 1)
    ]


def _row(target: date, history: list[float]) -> dict[str, float]:
    week = target.isocalendar().week / 53.0
    doy = target.timetuple().tm_yday / 366.0
    recent = history[-28:]
    std7 = float(np.std(history[-7:])) if len(history) >= 7 else 0.0
    return {
        "dow": float(target.weekday()),
        "month": float(target.month),
        "day_of_month": float(target.day),
        "week_of_year": float(target.isocalendar().week),
        "is_weekend": 1.0 if target.weekday() >= 5 else 0.0,
        "sin_doy": math.sin(2 * math.pi * doy),
        "cos_doy": math.cos(2 * math.pi * doy),
        "sin_week": math.sin(2 * math.pi * week),
        "cos_week": math.cos(2 * math.pi * week),
        "lag_1": history[-1],
        "lag_7": history[-7],
        "lag_14": history[-14],
        "lag_28": history[-28],
        "rolling_mean_7": float(np.mean(recent[-7:])),
        "rolling_mean_14": float(np.mean(recent[-14:])),
        "rolling_mean_28": float(np.mean(recent)),
        "rolling_std_7": std7,
    }


def training_frame(series: list[tuple[date, float]]) -> pd.DataFrame:
    """Build one-step-ahead rows where every feature uses only earlier days."""

    values = [value for _, value in series]
    rows: list[dict[str, float]] = []
    targets: list[float] = []
    dates: list[date] = []
    for index in range(28, len(series)):
        rows.append(_row(series[index][0], values[:index]))
        targets.append(values[index])
        dates.append(series[index][0])
    frame = pd.DataFrame(rows, columns=FEATURE_COLUMNS)
    frame["target"] = targets
    frame["date"] = dates
    return frame


def chronological_split(frame: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if len(frame) < MIN_TRAIN_ROWS + VALIDATION_DAYS + TEST_DAYS:
        raise InsufficientDataError(
            "At least 180 days of realized history are required for chronological evaluation."
        )
    test_start = len(frame) - TEST_DAYS
    validation_start = test_start - VALIDATION_DAYS
    train = frame.iloc[:validation_start]
    validation = frame.iloc[validation_start:test_start]
    test = frame.iloc[test_start:]
    if len(train) < MIN_TRAIN_ROWS:
        raise InsufficientDataError("Not enough training rows after the chronological split.")
    return train, validation, test


def error_metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, float]:
    actual = np.asarray(actual, dtype=float)
    predicted = np.asarray(predicted, dtype=float)
    errors = actual - predicted
    denominator = float(np.abs(actual).sum())
    return {
        "mae": round(float(np.abs(errors).mean()), 4),
        "rmse": round(float(np.sqrt(np.square(errors).mean())), 4),
        "wape": round(float(np.abs(errors).sum() / denominator), 4) if denominator else 0.0,
    }


def seasonal_naive(history: list[float]) -> float:
    return history[-7] if len(history) >= 7 else (history[-1] if history else 0.0)


def _fit_lightgbm(train: pd.DataFrame, validation: pd.DataFrame) -> lgb.LGBMRegressor:
    model = lgb.LGBMRegressor(
        objective="regression",
        n_estimators=500,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=10,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=RANDOM_STATE,
        n_jobs=1,
        verbosity=-1,
    )
    model.fit(
        train[FEATURE_COLUMNS],
        train["target"],
        eval_set=[(validation[FEATURE_COLUMNS], validation["target"])],
        eval_metric="l1",
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )
    return model


def recursive_forecast(
    model: object | None,
    history: list[float],
    capacity: int,
    as_of: date,
    horizon_days: int,
    half_width: float,
) -> list[dict[str, object]]:
    """Forecast forward, feeding each prediction back as the next lag input."""

    buffer = list(history)
    points: list[dict[str, object]] = []
    for step in range(1, horizon_days + 1):
        target = as_of + timedelta(days=step - 1)
        row = _row(target, buffer)
        if model is None:
            predicted = seasonal_naive(buffer)
        else:
            predicted = float(model.predict(pd.DataFrame([row], columns=FEATURE_COLUMNS))[0])
        predicted = max(0.0, predicted)
        baseline = max(0.0, seasonal_naive(buffer))
        margin = half_width * math.sqrt(step)
        occupancy = predicted / capacity if capacity else 0.0
        points.append(
            {
                "date": target.isoformat(),
                "predicted_room_nights": round(predicted, 2),
                "lower_bound": round(max(0.0, predicted - margin), 2),
                "upper_bound": round(predicted + margin, 2),
                "baseline_room_nights": round(baseline, 2),
                "predicted_occupancy": round(occupancy, 4),
                "capacity_limited": occupancy >= 0.95,
            }
        )
        buffer.append(predicted)
    return points


def train_demand_model(
    series: list[tuple[date, float]], capacity: int, as_of: date
) -> TrainingResult:
    if len(series) < MIN_HISTORY_DAYS:
        raise InsufficientDataError(
            "At least 180 days of realized room-night history are required."
        )

    frame = training_frame(series)
    train, validation, test = chronological_split(frame)
    model = _fit_lightgbm(train, validation)

    validation_model = model.predict(validation[FEATURE_COLUMNS])
    test_model = model.predict(test[FEATURE_COLUMNS])
    validation_baseline = validation["lag_7"].to_numpy()
    test_baseline = test["lag_7"].to_numpy()

    validation_metrics = {
        "lightgbm": error_metrics(validation["target"].to_numpy(), validation_model),
        "seasonal_naive": error_metrics(validation["target"].to_numpy(), validation_baseline),
    }
    test_metrics = {
        "lightgbm": error_metrics(test["target"].to_numpy(), test_model),
        "seasonal_naive": error_metrics(test["target"].to_numpy(), test_baseline),
    }

    selected_model = "lightgbm"
    selected_reason = "LightGBM matched or improved on the seasonal naive test WAPE."
    if test_metrics["seasonal_naive"]["wape"] < test_metrics["lightgbm"]["wape"]:
        selected_model = "seasonal_naive"
        selected_reason = "Seasonal naive had lower test WAPE; the baseline is used for forecasts."

    residual_source = validation_model if selected_model == "lightgbm" else validation_baseline
    residuals = np.abs(validation["target"].to_numpy() - residual_source)
    half_width = float(np.quantile(residuals, 0.9)) if len(residuals) else 0.0

    history_values = [value for _, value in series]
    forecast_model = model if selected_model == "lightgbm" else None
    forecast = recursive_forecast(
        forecast_model, history_values, capacity, as_of, HORIZON_DAYS, half_width
    )
    history_points = [
        {
            "date": day.isoformat(),
            "room_nights": round(value, 2),
            "occupancy": round(value / capacity, 4) if capacity else 0.0,
        }
        for day, value in series[-90:]
    ]

    return TrainingResult(
        model_name=selected_model,
        selected_reason=selected_reason,
        metrics={
            "validation": validation_metrics,
            "test": test_metrics,
            "selected_model": selected_model,
            "selected_reason": selected_reason,
            "uncertainty_half_width": round(half_width, 4),
        },
        feature_schema={
            "features": FEATURE_COLUMNS,
            "lags": [1, 7, 14, 28],
            "rolling_windows": [7, 14, 28],
            "prediction_origin_rules": "Only days strictly before the target date are used.",
        },
        history=history_points,
        forecast=forecast,
        model=forecast_model,
        uncertainty_half_width=half_width,
    )
