"""Forecast-trust helpers for price and weather predictions.

Tomorrow's prices and forecasts are published in the early afternoon, so the
frontend must not offer future-day slots before then. Once forecasts have run for
a while, their recorded predictions can be compared with what actually happened
to see which source deserves the most trust, and a short explanation can say why
a day deviated from the plan.

Everything here is pure (no Home Assistant imports) so it is easy to test. Times
and ``now`` are already local; no timezone conversion happens here.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Mapping, Sequence
from typing import Any

#: Local hour from which tomorrow's published data stays visible (15:00 onward).
TOMORROW_HOUR = 15
#: Absolute error of 100% for each metric's normalisation scale.
METRIC_SCALES = {"cloud": 100.0, "uv": 10.0, "rain": 5.0, "pv_kwh": 2.0}
#: Source preference when two sources have the same accuracy.
SOURCE_ORDER = ("meteo", "solcast", "solar")


def tomorrow_available(now: dt.datetime) -> bool:
    """Whether tomorrow's slots are published at ``now`` (local 15:00 onward)."""
    return now.hour >= TOMORROW_HOUR


def _moment(value: Any) -> dt.datetime | None:
    """Parse a slot/record time (datetime or ISO string), or return ``None``."""
    if isinstance(value, dt.datetime):
        return value
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value)
        except ValueError:
            return None
    return None


def as_local(value: dt.datetime) -> dt.datetime:
    """Attach the local timezone to a naive datetime so comparisons are safe.

    Forecast strings and recorder timestamps are offset-aware, but dates built
    with ``datetime.combine`` are not. Mixing the two raises ``TypeError`` when
    they are compared, so every stored moment passes through here first.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.datetime.now(dt.UTC).astimezone().tzinfo)
    return value


def _number(value: Any) -> float | None:
    """Convert a finite number, returning ``None`` for missing/invalid values."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def visible_slots(
    slots: Sequence[Mapping[str, Any]],
    now: dt.datetime,
    *,
    max_days: int = 1,
    hide_tomorrow: bool = True,
) -> list[dict[str, Any]]:
    """Normalise slots to ``{time, price}`` and hide future days until the afternoon.

    Both ``{time, price}`` and ``{start, value}`` inputs are accepted; the time is
    kept exactly as supplied (ISO string or datetime) and the order is preserved.
    Unusable entries are skipped rather than raising. Published tomorrow slots
    stay visible as soon as the source provides them; the planner supplies a
    copy of today's prices only when they are absent. ``max_days`` lets the
    planner include forecast days beyond tomorrow (e.g. Jeroen's 6-day outlook).
    """
    today = now.date()
    tomorrow = today + dt.timedelta(days=1)
    horizon = today + dt.timedelta(days=max(1, int(max_days)))
    visible: list[dict[str, Any]] = []
    for slot in slots:
        if not isinstance(slot, Mapping):
            continue
        raw_time = slot.get("time", slot.get("start"))
        moment = _moment(raw_time)
        price = _number(slot.get("price", slot.get("value")))
        if moment is None or price is None:
            continue
        if moment.date() > horizon:
            continue
        if hide_tomorrow and moment.date() == tomorrow and now.hour < TOMORROW_HOUR:
            continue
        visible.append({"time": raw_time, "price": price})
    return visible


def _score(entries: Sequence[tuple[float, float]]) -> dict[str, Any]:
    """Accuracy and mean error (%) from ``(error, weight)`` pairs."""
    if not entries:
        return {"accuracy": None, "mae": None, "samples": 0}
    total_weight = sum(weight for _, weight in entries)
    mae = sum(error * weight for error, weight in entries) / total_weight
    return {
        "accuracy": round(100.0 - mae, 1),
        "mae": round(mae, 1),
        "samples": len(entries),
    }


def score_records(
    records: Sequence[Mapping[str, Any]],
    now: dt.datetime,
    days: int = 10,
) -> dict[str, Any]:
    """Score predictions against actuals over the last ``days`` calendar days.

    Each absolute error is divided by its metric's scale (cloud 100, uv 10,
    rain 5, pv_kwh 2) and capped at 100%. Older days count less (1.0 today down
    to a floor of 0.5) and solar hours (07:00-19:00) count 1.5x. Records without
    a usable time, metric or pair of values are ignored.
    """
    cutoff = now.date() - dt.timedelta(days=max(1, int(days)) - 1)
    entries: list[tuple[float, float]] = []
    by_metric: dict[str, list[tuple[float, float]]] = {}
    for record in records:
        if not isinstance(record, Mapping):
            continue
        moment = _moment(record.get("time"))
        if moment is None or not cutoff <= moment.date() <= now.date():
            continue
        metric = record.get("metric")
        scale = METRIC_SCALES.get(metric) if isinstance(metric, str) else None
        predicted = _number(record.get("predicted"))
        actual = _number(record.get("actual"))
        if scale is None or predicted is None or actual is None:
            continue
        error = min(100.0, abs(predicted - actual) / scale * 100.0)
        weight = max(0.5, 1.0 - 0.1 * (now.date() - moment.date()).days)
        if 7 <= moment.hour < 19:
            weight *= 1.5
        entries.append((error, weight))
        by_metric.setdefault(metric, []).append((error, weight))

    result = _score(entries)
    result["metrics"] = {
        metric: _score(values) for metric, values in by_metric.items()
    }
    result["updated"] = now.isoformat()
    return result


def scores_summary(
    records: Sequence[Mapping[str, Any]],
    now: dt.datetime,
    days: int = 10,
) -> dict[str, Any]:
    """Score each source separately and pick the most accurate one.

    Sources without usable samples are ignored; exact ties prefer meteo, then
    solcast, then solar. ``chosen`` is ``None`` when no source has a score.
    """
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for record in records:
        if not isinstance(record, Mapping):
            continue
        source = record.get("source")
        if isinstance(source, str) and source:
            grouped.setdefault(source, []).append(record)

    scores = {
        source: score_records(items, now, days) for source, items in grouped.items()
    }

    def rank(source: str) -> tuple[float, int]:
        return (
            -float(scores[source]["accuracy"]),
            SOURCE_ORDER.index(source) if source in SOURCE_ORDER else len(SOURCE_ORDER),
        )

    ranked = [source for source in scores if scores[source]["accuracy"] is not None]
    return {
        "sources": scores,
        "chosen": min(ranked, key=rank) if ranked else None,
        "updated": now.isoformat(),
    }


def _text(value: float) -> str:
    return f"{value:g}"


