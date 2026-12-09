"""Leakage-safe cancellation features, training, and risk predictions."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Protocol

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

RANDOM_STATE = 42
MIN_ROWS = 200
MIN_CLASS_COUNT = 20
THRESHOLD = 0.5
MAX_PREDICTIONS = 500
EVALUATION_VERSION = "validation-selected-v1"

NUMERIC_FEATURES = [
    "lead_time_days",
    "length_of_stay",
    "adr",
    "room_quantity",
    "arrival_dow",
    "arrival_month",
    "arrival_week",
    "arrival_is_weekend",
    "booking_dow",
    "booking_month",
]
CATEGORICAL_FEATURES = ["market_segment", "channel", "room_type"]
ALL_FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

RESOLVED_STATUSES = {"cancelled", "checked_in", "checked_out"}
ELIGIBLE_STATUSES = {"confirmed"}


class InsufficientDataError(ValueError):
    """Not enough resolved bookings or class balance to train."""


class BookingLike(Protocol):
    external_booking_id: str
    booking_date: date
    arrival_date: date
    departure_date: date
    status: str
    room_quantity: int
    adr: object
    market_segment: str
    room_type: str
    channel: str


@dataclass(frozen=True)
class TrainingResult:
    model_name: str
    selected_reason: str
    metrics: dict[str, object]
    feature_schema: dict[str, object]
    pipeline: Pipeline


def _record(booking: BookingLike) -> dict[str, object]:
    lead_time = max(0, (booking.arrival_date - booking.booking_date).days)
    stay = max(1, (booking.departure_date - booking.arrival_date).days)
    return {
        "lead_time_days": float(lead_time),
        "length_of_stay": float(stay),
        "adr": float(booking.adr),
        "room_quantity": float(booking.room_quantity),
        "arrival_dow": float(booking.arrival_date.weekday()),
        "arrival_month": float(booking.arrival_date.month),
        "arrival_week": float(booking.arrival_date.isocalendar().week),
        "arrival_is_weekend": 1.0 if booking.arrival_date.weekday() >= 5 else 0.0,
        "booking_dow": float(booking.booking_date.weekday()),
        "booking_month": float(booking.booking_date.month),
        "market_segment": booking.market_segment,
        "channel": booking.channel,
        "room_type": booking.room_type,
        "target": 1 if booking.status == "cancelled" else 0,
    }


def build_frame(bookings: Iterable[BookingLike]) -> pd.DataFrame:
    ordered = sorted(
        bookings,
        key=lambda booking: (booking.arrival_date, booking.booking_date),
    )
    records = [_record(booking) for booking in ordered]
    return pd.DataFrame(records, columns=ALL_FEATURES + ["target"]).reset_index(drop=True)


def _preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("num", StandardScaler(), NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
        ]
    )


def chronological_split(
    frame: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    if len(frame) < MIN_ROWS:
        raise InsufficientDataError(f"At least {MIN_ROWS} resolved bookings are required.")
    test_size = max(20, int(len(frame) * 0.2))
    validation_size = max(20, int(len(frame) * 0.15))
    train_end = len(frame) - test_size - validation_size
    if train_end < MIN_ROWS // 2:
        raise InsufficientDataError("Not enough resolved bookings after the time split.")
    return (
        frame.iloc[:train_end],
        frame.iloc[train_end : train_end + validation_size],
        frame.iloc[train_end + validation_size :],
    )


def _require_classes(name: str, values: pd.Series) -> None:
    counts = values.value_counts()
    if len(counts) < 2 or int(counts.min()) < MIN_CLASS_COUNT:
        raise InsufficientDataError(
            f"The {name} split needs at least {MIN_CLASS_COUNT} cancellations and stays."
        )


def best_threshold(actual: np.ndarray, probability: np.ndarray) -> float:
    """Choose the F1-maximising threshold on validation data only."""

    candidates = np.arange(0.05, 0.96, 0.01)
    scores = [
        f1_score(actual, (probability >= candidate).astype(int), zero_division=0)
        for candidate in candidates
    ]
    return round(float(candidates[int(np.argmax(scores))]), 2)


def classification_metrics(
    actual: np.ndarray, probability: np.ndarray, threshold: float = THRESHOLD
) -> dict[str, float | None]:
    predicted = (probability >= threshold).astype(int)
    both = len(np.unique(actual)) == 2
    return {
        "precision": round(float(precision_score(actual, predicted, zero_division=0)), 4),
        "recall": round(float(recall_score(actual, predicted, zero_division=0)), 4),
        "f1": round(float(f1_score(actual, predicted, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(actual, probability)), 4) if both else None,
        "pr_auc": round(float(average_precision_score(actual, probability)), 4) if both else None,
        "brier": round(float(brier_score_loss(actual, probability)), 4),
        "log_loss": round(
            float(log_loss(actual, np.clip(probability, 1e-6, 1 - 1e-6), labels=[0, 1])), 4
        ),
    }


def select_model(
    validation_metrics: dict[str, dict[str, float | None]],
    _test_metrics: dict[str, dict[str, float | None]],
) -> tuple[str, str]:
    """Choose using validation PR-AUC only; test metrics are intentionally ignored."""

    selected = "lightgbm"
    reason = (
        "LightGBM matched or improved on the logistic baseline validation PR-AUC; "
        "the test window did not select the model."
    )
    model_pr = validation_metrics["lightgbm"]["pr_auc"]
    baseline_pr = validation_metrics["logistic_regression"]["pr_auc"]
    if model_pr is not None and baseline_pr is not None and baseline_pr > model_pr:
        selected = "logistic_regression"
        reason = (
            "Logistic regression had higher validation PR-AUC; the baseline is used for "
            "risk scores. The test window did not select the model."
        )
    return selected, reason


def train_cancellation_model(bookings: Iterable[BookingLike]) -> TrainingResult:
    frame = build_frame(bookings)
    train, validation, test = chronological_split(frame)
    _require_classes("training", train["target"])
    _require_classes("validation", validation["target"])
    _require_classes("test", test["target"])

    preprocessor = _preprocessor()
    train_matrix = preprocessor.fit_transform(train[ALL_FEATURES])
    validation_matrix = preprocessor.transform(validation[ALL_FEATURES])
    test_matrix = preprocessor.transform(test[ALL_FEATURES])

    lightgbm = lgb.LGBMClassifier(
        objective="binary",
        n_estimators=400,
        learning_rate=0.05,
        num_leaves=31,
        min_child_samples=20,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=RANDOM_STATE,
        n_jobs=1,
        verbosity=-1,
    )
    lightgbm.fit(
        train_matrix,
        train["target"],
        eval_set=[(validation_matrix, validation["target"])],
        eval_metric="binary_logloss",
        callbacks=[lgb.early_stopping(50, verbose=False)],
    )

    logistic = LogisticRegression(max_iter=1000, random_state=RANDOM_STATE)
    logistic.fit(train_matrix, train["target"])

    validation_probability = lightgbm.predict_proba(validation_matrix)[:, 1]
    threshold = best_threshold(validation["target"].to_numpy(), validation_probability)
    validation_metrics = {
        "lightgbm": classification_metrics(
            validation["target"].to_numpy(), validation_probability, threshold
        ),
        "logistic_regression": classification_metrics(
            validation["target"].to_numpy(),
            logistic.predict_proba(validation_matrix)[:, 1],
            threshold,
        ),
    }
    test_metrics = {
        "lightgbm": classification_metrics(
            test["target"].to_numpy(), lightgbm.predict_proba(test_matrix)[:, 1], threshold
        ),
        "logistic_regression": classification_metrics(
            test["target"].to_numpy(), logistic.predict_proba(test_matrix)[:, 1], threshold
        ),
    }

    selected, reason = select_model(validation_metrics, test_metrics)

    chosen = lightgbm if selected == "lightgbm" else logistic
    pipeline = Pipeline([("prep", preprocessor), ("model", chosen)])
    positive_rate = float(frame["target"].mean())

    return TrainingResult(
        model_name=selected,
        selected_reason=reason,
        metrics={
            "validation": validation_metrics,
            "test": test_metrics,
            "selected_model": selected,
            "selected_reason": reason,
            "threshold": threshold,
            "positive_rate": round(positive_rate, 4),
            "sample_counts": {
                "train": int(len(train)),
                "validation": int(len(validation)),
                "test": int(len(test)),
                "cancelled": int(frame["target"].sum()),
            },
            "evaluation_version": EVALUATION_VERSION,
            "selection_split": "validation",
        },
        feature_schema={
            "numeric": NUMERIC_FEATURES,
            "categorical": CATEGORICAL_FEATURES,
            "excluded": ["status", "outcome", "departure outcome", "any post-booking field"],
            "note": "Only fields known at booking time are used.",
        },
        pipeline=pipeline,
    )


def _clean_feature(name: str) -> str:
    value = name.split("__", 1)[-1]
    if value.startswith("market_segment_"):
        return "segment: " + value.removeprefix("market_segment_")
    if value.startswith("channel_"):
        return "channel: " + value.removeprefix("channel_")
    if value.startswith("room_type_"):
        return "room type: " + value.removeprefix("room_type_")
    return value.replace("_", " ")


def _contributions(pipeline: Pipeline, matrix: np.ndarray) -> np.ndarray:
    model = pipeline.named_steps["model"]
    if hasattr(model, "coef_"):
        return np.asarray(model.coef_[0]) * matrix
    try:
        values = model.predict(matrix, pred_contrib=True)
        return np.asarray(values)[:, :-1]
    except (AttributeError, ValueError):
        return np.zeros_like(matrix)


def _risk_level(probability: float, high: float, medium: float) -> str:
    if probability >= high:
        return "high"
    if probability >= medium:
        return "medium"
    return "low"


def predict_future(
    bookings: Iterable[BookingLike],
    pipeline: Pipeline,
    as_of: date,
    *,
    positive_rate: float,
    threshold: float = THRESHOLD,
    max_predictions: int = MAX_PREDICTIONS,
) -> tuple[list[dict[str, object]], dict[str, float]]:
    eligible = [
        booking
        for booking in bookings
        if booking.status in ELIGIBLE_STATUSES and booking.arrival_date >= as_of
    ][:max_predictions]
    if not eligible:
        return [], {"high": 1.0, "medium": 1.0}

    frame = build_frame(eligible)
    matrix = pipeline.named_steps["prep"].transform(frame[ALL_FEATURES])
    probabilities = pipeline.predict_proba(frame[ALL_FEATURES])[:, 1]
    high_band = max(positive_rate * 1.5, float(np.quantile(probabilities, 0.9)))
    medium_band = max(positive_rate, float(np.quantile(probabilities, 0.7)))
    bands = {"high": round(high_band, 4), "medium": round(medium_band, 4)}
    contributions = _contributions(pipeline, np.asarray(matrix))
    names = [_clean_feature(name) for name in pipeline.named_steps["prep"].get_feature_names_out()]

    predictions: list[dict[str, object]] = []
    for index, booking in enumerate(eligible):
        raw = contributions[index]
        top = np.argsort(np.abs(raw))[-3:][::-1]
        factors = [
            {
                "feature": names[position],
                "direction": "increases risk" if raw[position] > 0 else "reduces risk",
                "contribution": round(float(raw[position]), 4),
            }
            for position in top
            if abs(float(raw[position])) > 1e-6
        ]
        probability = float(probabilities[index])
        predictions.append(
            {
                "booking_id": booking.external_booking_id,
                "arrival_date": booking.arrival_date.isoformat(),
                "departure_date": booking.departure_date.isoformat(),
                "stay_nights": max(1, (booking.departure_date - booking.arrival_date).days),
                "lead_time_days": max(0, (booking.arrival_date - booking.booking_date).days),
                "room_quantity": int(booking.room_quantity),
                "adr": round(float(booking.adr), 2),
                "market_segment": booking.market_segment,
                "channel": booking.channel,
                "room_type": booking.room_type,
                "probability": round(probability, 4),
                "risk_level": _risk_level(probability, high_band, medium_band),
                "factors": factors,
                "threshold": threshold,
            }
        )
    predictions.sort(key=lambda item: float(item["probability"]), reverse=True)
    return predictions, bands
