"""Deterministic constrained price optimization and revenue simulation.

This module is framework-independent. It never reads from a database and never
uses randomness. Every recommendation is derived from the supplied demand,
existing reservations, capacity, reference rates, and explicit elasticity
assumptions.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from math import isfinite

STRATEGIES = ("conservative", "balanced", "aggressive")
ROUNDING_STEPS = {"none": 0.0, "0.5": 0.5, "1": 1.0, "5": 5.0, "10": 10.0}
DEMAND_BASIS = {
    "conservative": "lower_bound",
    "balanced": "forecast_room_nights",
    "aggressive": "upper_bound",
}
CHANGE_CAP = {"conservative": 0.5, "balanced": 1.0, "aggressive": 1.0}
MIN_UPLIFT = {"conservative": 0.005, "balanced": 0.0025, "aggressive": 0.0}
CANDIDATE_COUNT = 41
SENSITIVITY_FACTORS = (0.5, 1.0, 1.5)


class InvalidConstraintsError(ValueError):
    """Pricing settings or reference rates cannot produce a valid plan."""


@dataclass(frozen=True)
class PricingSettings:
    min_rate: float
    max_rate: float
    max_change_pct: float
    elasticity: float
    rounding: str
    strategy: str


@dataclass(frozen=True)
class DayInput:
    date: date
    forecast_room_nights: float
    lower_bound: float
    upper_bound: float
    capacity: float
    existing_rooms: float
    existing_revenue: float
    reference_rate: float

    def demand_for(self, strategy: str, basis: str | None = None) -> float:
        field = basis or DEMAND_BASIS[strategy]
        value = getattr(self, field)
        return max(0.0, float(value))


@dataclass(frozen=True)
class DayResult:
    date: date
    reference_rate: float
    recommended_rate: float
    change_pct: float
    demand_basis: str
    demand_multiplier: float
    forecast_room_nights: float
    existing_rooms: float
    expected_incremental_rooms: float
    expected_occupancy: float
    baseline_revenue: float
    recommended_revenue: float
    revenue_change: float
    capacity_limited: bool
    explanation: str


@dataclass(frozen=True)
class OptimizationResult:
    reference_rate: float
    average_reference_rate: float
    average_recommended_rate: float
    baseline_revenue: float
    recommended_revenue: float
    revenue_change: float
    revenue_change_pct: float
    days_priced: int
    capacity_limited_days: int
    held_days: int
    recommendations: list[DayResult]
    sensitivity: list[dict[str, float]]


def validate_settings(settings: PricingSettings) -> None:
    """Validate constraints and raise a stable value error for any invalid input."""

    numbers = (
        settings.min_rate,
        settings.max_rate,
        settings.max_change_pct,
        settings.elasticity,
    )
    if not all(isfinite(value) for value in numbers):
        raise InvalidConstraintsError("Pricing constraints must be finite numbers.")
    if settings.min_rate <= 0:
        raise InvalidConstraintsError("The minimum rate must be greater than zero.")
    if settings.max_rate <= settings.min_rate:
        raise InvalidConstraintsError("The maximum rate must be greater than the minimum rate.")
    if not 0 <= settings.max_change_pct <= 100:
        raise InvalidConstraintsError("The maximum daily change must be between 0% and 100%.")
    if not 0 <= settings.elasticity <= 10:
        raise InvalidConstraintsError("Elasticity must be between 0 and 10.")
    if settings.rounding not in ROUNDING_STEPS:
        raise InvalidConstraintsError("Rounding must be one of none, 0.5, 1, 5, or 10.")
    if settings.strategy not in STRATEGIES:
        raise InvalidConstraintsError("Strategy must be conservative, balanced, or aggressive.")


def clamp_rate(value: float, settings: PricingSettings) -> float:
    return min(max(float(value), settings.min_rate), settings.max_rate)


def demand_multiplier(candidate: float, reference: float, elasticity: float) -> float:
    """Elastic demand response relative to the reference rate."""

    if reference <= 0 or candidate <= 0 or elasticity == 0:
        return 1.0
    return (candidate / reference) ** (-elasticity)


def round_price(value: float, rounding: str) -> float:
    step = ROUNDING_STEPS.get(rounding, 0.0)
    if step <= 0:
        return round(value, 2)
    return round(round(value / step) * step, 2)


def candidate_prices(settings: PricingSettings, reference: float) -> list[float]:
    """Return bounded, rounded candidate prices that always include the reference."""

    reference = clamp_rate(reference, settings)
    cap = CHANGE_CAP[settings.strategy] * settings.max_change_pct / 100.0
    low = max(settings.min_rate, reference * (1 - cap))
    high = min(settings.max_rate, reference * (1 + cap))
    if high < low:
        low = high = reference

    step = (high - low) / (CANDIDATE_COUNT - 1)
    raw = {low + step * index for index in range(CANDIDATE_COUNT)}
    rounded = {round_price(min(high, max(low, value)), settings.rounding) for value in raw}
    rounded = {min(settings.max_rate, max(settings.min_rate, value)) for value in rounded}
    rounded.add(round_price(reference, settings.rounding))
    rounded = {min(settings.max_rate, max(settings.min_rate, value)) for value in rounded}
    return sorted(value for value in rounded if value > 0)


def _simulate(
    day: DayInput,
    settings: PricingSettings,
    price: float,
    elasticity: float,
    demand_basis: float,
) -> tuple[float, float, float, float, float]:
    reference = clamp_rate(day.reference_rate, settings)
    incremental_base = max(0.0, demand_basis - day.existing_rooms)
    available = max(0.0, day.capacity - day.existing_rooms)
    multiplier = demand_multiplier(price, reference, elasticity)
    expected_rooms = min(incremental_base * multiplier, available)
    incremental_revenue = price * expected_rooms
    return expected_rooms, incremental_revenue, multiplier, incremental_base, available


def _explain(
    day: DayInput,
    settings: PricingSettings,
    recommended: float,
    reference: float,
    multiplier: float,
    expected_rooms: float,
    baseline_revenue: float,
    recommended_revenue: float,
    capacity_limited: bool,
    held: bool,
    demand_basis: str | None = None,
) -> str:
    if day.existing_rooms >= day.capacity > 0:
        return (
            "Existing reservations fill the available rooms; no incremental demand can be priced."
        )
    incremental_base = max(
        0.0, day.demand_for(settings.strategy, demand_basis) - day.existing_rooms
    )
    if incremental_base <= 0:
        return (
            "No incremental demand remains beyond existing reservations; hold the reference rate."
        )
    if held or abs(recommended - reference) < 0.005:
        return (
            f"Hold at {reference:.2f}: no bounded candidate improved simulated revenue "
            f"by the {settings.strategy} threshold."
        )
    direction = "Raise" if recommended > reference else "Lower"
    change = (recommended / reference - 1) * 100 if reference else 0.0
    text = (
        f"{direction} {reference:.2f} to {recommended:.2f} ({change:+.1f}%): "
        f"elasticity {settings.elasticity:.2f} implies {multiplier:.2f}x incremental "
        f"demand; {expected_rooms:.1f} expected incremental rooms; simulated revenue "
        f"{recommended_revenue:,.2f} versus {baseline_revenue:,.2f} at the reference rate."
    )
    if capacity_limited:
        text += " Room capacity caps expected incremental demand."
    return text


def optimize_day(
    day: DayInput, settings: PricingSettings, *, demand_basis: str | None = None
) -> DayResult:
    validate_settings(settings)
    actual_basis = demand_basis or DEMAND_BASIS[settings.strategy]
    reference = clamp_rate(day.reference_rate, settings)
    demand_value = day.demand_for(settings.strategy, actual_basis)
    baseline_rooms, baseline_incremental, _, _, _ = _simulate(
        day, settings, reference, settings.elasticity, demand_value
    )
    baseline_revenue = day.existing_revenue + baseline_incremental
    capacity_limited = (
        baseline_rooms + day.existing_rooms >= day.capacity > 0
        and demand_value - day.existing_rooms >= day.capacity - day.existing_rooms
    )

    best_price = reference
    best_revenue = baseline_revenue
    best_multiplier = 1.0
    best_rooms = baseline_rooms
    for price in candidate_prices(settings, reference):
        rooms, incremental, multiplier, _, _ = _simulate(
            day, settings, price, settings.elasticity, demand_value
        )
        revenue = day.existing_revenue + incremental
        if revenue > best_revenue + 1e-9:
            best_price = price
            best_revenue = revenue
            best_multiplier = multiplier
            best_rooms = rooms
        elif abs(revenue - best_revenue) <= 1e-9 and abs(price - reference) < abs(
            best_price - reference
        ):
            best_price = price
            best_multiplier = multiplier
            best_rooms = rooms

    held = False
    recommended_price = best_price
    recommended_revenue = best_revenue
    if best_revenue <= baseline_revenue * (1 + MIN_UPLIFT[settings.strategy]) + 1e-9:
        held = True
        recommended_price = reference
        recommended_revenue = baseline_revenue
        recommended_multiplier = 1.0
        recommended_rooms = baseline_rooms
    else:
        recommended_multiplier = best_multiplier
        recommended_rooms = best_rooms

    expected_occupancy = (
        (day.existing_rooms + recommended_rooms) / day.capacity if day.capacity else 0.0
    )
    capacity_limited = capacity_limited or (
        day.capacity > 0 and demand_value - day.existing_rooms > day.capacity - day.existing_rooms
    )
    explanation = _explain(
        day,
        settings,
        recommended_price,
        reference,
        recommended_multiplier,
        recommended_rooms,
        baseline_revenue,
        recommended_revenue,
        capacity_limited,
        held,
        actual_basis,
    )
    return DayResult(
        date=day.date,
        reference_rate=round(reference, 2),
        recommended_rate=round(recommended_price, 2),
        change_pct=round((recommended_price / reference - 1), 4) if reference else 0.0,
        demand_basis=actual_basis,
        demand_multiplier=round(recommended_multiplier, 4),
        forecast_room_nights=round(day.forecast_room_nights, 2),
        existing_rooms=round(day.existing_rooms, 2),
        expected_incremental_rooms=round(recommended_rooms, 2),
        expected_occupancy=round(expected_occupancy, 4),
        baseline_revenue=round(baseline_revenue, 2),
        recommended_revenue=round(recommended_revenue, 2),
        revenue_change=round(recommended_revenue - baseline_revenue, 2),
        capacity_limited=capacity_limited,
        explanation=explanation,
    )


def _sensitivity(
    days: list[DayInput],
    results: list[DayResult],
    settings: PricingSettings,
    demand_basis: str | None = None,
) -> list[dict[str, float]]:
    scenarios: list[dict[str, float]] = []
    values = sorted(
        {round(max(0.0, settings.elasticity * factor), 2) for factor in SENSITIVITY_FACTORS}
    )
    for elasticity in values:
        baseline_total = 0.0
        recommended_total = 0.0
        for day, result in zip(days, results, strict=True):
            demand_value = day.demand_for(settings.strategy, demand_basis)
            reference = clamp_rate(day.reference_rate, settings)
            baseline_rooms = min(
                max(0.0, demand_value - day.existing_rooms),
                max(0.0, day.capacity - day.existing_rooms),
            )
            _, incremental, _, _, _ = _simulate(
                day, settings, result.recommended_rate, elasticity, demand_value
            )
            baseline_total += day.existing_revenue + reference * baseline_rooms
            recommended_total += day.existing_revenue + incremental
        scenarios.append(
            {
                "elasticity": elasticity,
                "baseline_revenue": round(baseline_total, 2),
                "recommended_revenue": round(recommended_total, 2),
                "revenue_change": round(recommended_total - baseline_total, 2),
            }
        )
    return scenarios


def optimize(
    days: list[DayInput], settings: PricingSettings, *, demand_basis: str | None = None
) -> OptimizationResult:
    """Evaluate every bounded candidate for each day and pick the best revenue."""
    validate_settings(settings)
    if not days:
        raise InvalidConstraintsError("At least one forecast day is required.")

    results = [optimize_day(day, settings, demand_basis=demand_basis) for day in days]
    baseline_total = sum(item.baseline_revenue for item in results)
    recommended_total = sum(item.recommended_revenue for item in results)
    incremental_baseline = sum(
        max(0.0, day.demand_for(settings.strategy, demand_basis) - day.existing_rooms)
        for day in days
    )
    if incremental_baseline > 0:
        overall_reference = (
            sum(
                item.reference_rate
                * max(
                    0.0,
                    day.demand_for(settings.strategy, demand_basis) - day.existing_rooms,
                )
                for item, day in zip(results, days, strict=True)
            )
            / incremental_baseline
        )
    else:
        overall_reference = sum(item.reference_rate for item in results) / len(results)

    return OptimizationResult(
        reference_rate=round(overall_reference, 2),
        average_reference_rate=round(
            sum(item.reference_rate for item in results) / len(results), 2
        ),
        average_recommended_rate=round(
            sum(item.recommended_rate for item in results) / len(results), 2
        ),
        baseline_revenue=round(baseline_total, 2),
        recommended_revenue=round(recommended_total, 2),
        revenue_change=round(recommended_total - baseline_total, 2),
        revenue_change_pct=round(
            (recommended_total / baseline_total - 1) if baseline_total else 0.0, 4
        ),
        days_priced=len(results),
        capacity_limited_days=sum(1 for item in results if item.capacity_limited),
        held_days=sum(
            1 for item in results if abs(item.recommended_rate - item.reference_rate) < 0.005
        ),
        recommendations=results,
        sensitivity=_sensitivity(days, results, settings, demand_basis),
    )


COMMON_EVALUATION_BASIS = "forecast_room_nights"


def common_scenario_comparison(
    days: list[DayInput], settings: PricingSettings
) -> list[dict[str, object]]:
    """Compare every strategy on the same forecast demand scenario.

    Strategy-specific demand bases are still reported as the native view, but the
    common comparison holds the demand base at the forecast centre so rate caps
    and thresholds are the only differences between strategies.
    """

    validate_settings(settings)
    if not days:
        raise InvalidConstraintsError("At least one forecast day is required.")

    rows: list[dict[str, object]] = []
    for strategy in STRATEGIES:
        scenario_settings = replace(settings, strategy=strategy)
        common = optimize(days, scenario_settings, demand_basis=COMMON_EVALUATION_BASIS)
        native = optimize(days, scenario_settings)
        rows.append(
            {
                "strategy": strategy,
                "native_demand_basis": DEMAND_BASIS[strategy],
                "common_demand_basis": COMMON_EVALUATION_BASIS,
                "average_recommended_rate": common.average_recommended_rate,
                "baseline_revenue": common.baseline_revenue,
                "recommended_revenue": common.recommended_revenue,
                "revenue_change": common.revenue_change,
                "revenue_change_pct": common.revenue_change_pct,
                "held_days": common.held_days,
                "native_revenue_change_pct": native.revenue_change_pct,
            }
        )
    return rows
