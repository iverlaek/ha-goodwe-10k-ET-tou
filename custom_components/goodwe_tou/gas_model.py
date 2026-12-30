"""Temperature-driven daily gas model.

The model estimates a non-negative base use (hot water/cooking) plus a heating
slope against degree days. Recent samples are weighted more heavily so the
current heating season shapes the forecast instead of a year of mild-season
zeroes. Everything here is pure so it can be tested without Home Assistant.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from typing import Any

DEFAULT_BASE_TEMP_C = 18.0
MIN_SAMPLES = 8
MODEL_WINDOW_DAYS = 30.0
RECENCY_HALF_LIFE_DAYS = 14.0
MIN_SAMPLE_WEIGHT = 0.05


def fit_heating_model(
    samples: Iterable[tuple[dt.date, float, float]],
    today: dt.date,
    *,
    base_temp_c: float = DEFAULT_BASE_TEMP_C,
    min_samples: int = MIN_SAMPLES,
    max_age_days: float = MODEL_WINDOW_DAYS,
    half_life_days: float = RECENCY_HALF_LIFE_DAYS,
) -> dict[str, Any]:
    """Fit ``max(0, base_m3) + slope * max(0, base_temp - temp)``.

    ``samples`` are ``(day, mean_outdoor_temp_c, gas_m3)`` tuples. Today and
    future days are ignored because their gas total is incomplete or unknown.
    The last ``max_age_days`` are preferred so an earlier season (for example
    hot water only before the heating was switched on) does not dilute the
    current heating response. Both coefficients are constrained to be
    non-negative.
    """
    base_temp = float(base_temp_c)
    half_life = max(1.0, float(half_life_days))
    minimum = max(1, int(min_samples))
    candidates: list[tuple[int, float, float]] = []
    for day, temp, gas_m3 in samples:
        if day >= today:
            continue
        try:
            temp_f = float(temp)
            gas_f = max(0.0, float(gas_m3))
        except (TypeError, ValueError):
            continue
        age = max(0, (today - day).days)
        candidates.append((age, max(0.0, base_temp - temp_f), gas_f))

    recent = [p for p in candidates if p[0] <= max_age_days]
    selected = recent if len(recent) >= minimum else candidates
    points: list[tuple[float, float, float]] = [
        (x, gas_f, max(MIN_SAMPLE_WEIGHT, 0.5 ** (age / half_life)))
        for age, x, gas_f in selected
    ]

    if len(points) < minimum:
        return {
            "available": False,
            "base_temp_c": base_temp,
            "base_m3": 0.0,
            "slope_m3_per_degree": 0.0,
            "samples": len(points),
        }

    weight_sum = sum(weight for _, _, weight in points)
    mean_x = sum(x * weight for x, _, weight in points) / weight_sum
    mean_y = sum(y * weight for _, y, weight in points) / weight_sum
    sxx = sum(weight * (x - mean_x) ** 2 for x, _, weight in points)
    sxy = sum(
        weight * (x - mean_x) * (y - mean_y) for x, y, weight in points
    )

    slope = max(0.0, sxy / sxx) if sxx > 1e-9 else 0.0
    intercept = mean_y - slope * mean_x
    if slope == 0.0:
        intercept = max(0.0, mean_y)
    elif intercept < 0.0:
        # Never let the base use become negative. Refit the slope through the
        # origin so the model stays positive for every temperature.
        intercept = 0.0
        denominator = sum(weight * x * x for x, _, weight in points)
        slope = (
            max(
                0.0,
                sum(weight * x * y for x, y, weight in points) / denominator,
            )
            if denominator > 1e-9
            else 0.0
        )

    return {
        "available": True,
        "base_temp_c": base_temp,
        "base_m3": round(max(0.0, intercept), 4),
        "slope_m3_per_degree": round(slope, 4),
        "samples": len(points),
    }


def forecast_m3(
    temp_c: float | None, model: dict[str, Any] | None
) -> float:
    """Forecast gas m³ for a day at ``temp_c`` using a fitted model."""
    if temp_c is None or not model or not model.get("available"):
        return 0.0
    base_temp = float(model.get("base_temp_c") or DEFAULT_BASE_TEMP_C)
    return max(
        0.0,
        float(model.get("base_m3") or 0.0)
        + max(0.0, float(model.get("slope_m3_per_degree") or 0.0))
        * max(0.0, base_temp - float(temp_c)),
    )


def resolve_day_m3(
    actual_m3: float | None,
    forecast_m3_value: float,
    *,
    is_today: bool,
    prefer_actual_today: bool,
) -> tuple[float, bool]:
    """Choose the day total and whether it is still an estimate.

    Passed days use actual use when available. Today's planner view never drops
    below the gas already measured: if actual use exceeds the full-day
    forecast, the actual total wins and is no longer marked as estimated.
    """
    actual = None if actual_m3 is None else max(0.0, float(actual_m3))
    forecast_value = max(0.0, float(forecast_m3_value))
    if actual is not None and (not is_today or prefer_actual_today):
        return actual, False
    if is_today and actual is not None:
        if actual >= forecast_value:
            return actual, False
        return forecast_value, True
    return forecast_value, True
