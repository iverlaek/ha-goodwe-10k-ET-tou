"""Unit tests for the pure forecast-trust helpers."""

from __future__ import annotations

import datetime as dt

from conftest import load

forecast = load("forecast")

NOW = dt.datetime(2026, 11, 29, 12, 0)


def _record(source, metric, time, predicted, actual):
    return {
        "time": time,
        "source": source,
        "metric": metric,
        "predicted": predicted,
        "actual": actual,
    }


# -- tomorrow gate and slot visibility ---------------------------------------


def test_tomorrow_gate_stays_open_after_publication():
    for hour, expected in (
        (0, False),
        (12, False),
        (13, False),
        (14, False),
        (15, True),
        (23, True),
    ):
        assert forecast.tomorrow_available(NOW.replace(hour=hour)) is expected
    # The gate uses local hour as given; it never converts an aware datetime.
    aware = dt.datetime(2026, 11, 29, 15, tzinfo=dt.UTC)
    assert forecast.tomorrow_available(aware) is True


def test_visible_slots_hide_future_days_until_the_gate():
    today = "2026-11-29T08:00:00"
    tomorrow = "2026-11-30T08:00:00"
    start = dt.datetime(2026, 11, 29, 8, 15)
    slots = [
        {"time": today, "price": "1.5"},
        {"start": start, "value": 2},
        {"time": tomorrow, "price": 3},
        {"start": tomorrow, "value": 4},
        {"time": "not-a-date", "price": 1},
        {"time": today},
        "nonsense",
    ]
    assert forecast.visible_slots(slots, NOW) == [
        {"time": today, "price": 1.5},
        {"time": start, "price": 2.0},
    ]
    assert len(forecast.visible_slots(slots, NOW.replace(hour=14))) == 2
    assert len(forecast.visible_slots(slots, NOW.replace(hour=15))) == 4
    assert len(forecast.visible_slots(slots, NOW.replace(hour=23))) == 4


# -- scoring -----------------------------------------------------------------


def test_score_records_weights_recent_solar_samples():
    records = [
        _record("meteo", "cloud", "2026-11-29T10:00:00", 80, 30),
        _record("meteo", "cloud", "2026-11-28T10:00:00", 60, 20),
        _record("meteo", "cloud", "2026-11-19T10:00:00", 100, 0),  # out of window
        _record("meteo", "cloud", "2026-11-29T10:00:00", None, 20),
    ]
    # Errors 50% (1.0 x 1.5) and 40% (0.9 x 1.5): 129 / 2.85.
    score = forecast.score_records(records, NOW)
    assert score["samples"] == 2
    assert score["mae"] == 45.3
    assert score["accuracy"] == 54.7
    assert score["metrics"]["cloud"] == {
        "accuracy": 54.7,
        "mae": 45.3,
        "samples": 2,
    }
    assert score["updated"] == NOW.isoformat()


def test_score_records_scales_metrics_caps_errors_and_floors_weights():
    records = [
        _record("meteo", "uv", "2026-11-29T20:00:00", 4, 3),  # 10%, weight 1.0
        _record("meteo", "rain", "2026-11-29T20:00:00", 10, 0),  # capped at 100%
        _record("meteo", "uv", "2026-11-20T20:00:00", 3, 3),  # 0%, weight 0.5
        _record("meteo", "uv", "2026-11-30T20:00:00", 4, 0),  # future
    ]
    score = forecast.score_records(records, NOW)
    assert score["samples"] == 3
    assert score["mae"] == 44.0
    assert score["accuracy"] == 56.0
    assert score["metrics"]["uv"]["mae"] == 6.7
    assert score["metrics"]["rain"]["mae"] == 100.0


def test_score_records_without_usable_samples():
    records = [_record("meteo", "cloud", "bad", 10, 20)]
    assert forecast.score_records(records, NOW) == {
        "accuracy": None,
        "mae": None,
        "samples": 0,
        "metrics": {},
        "updated": NOW.isoformat(),
    }


# -- source choice -----------------------------------------------------------


def test_scores_summary_prefers_accuracy_then_source_order():
    tied = [
        _record("meteo", "cloud", "2026-11-29T10:00:00", 60, 20),  # 40% error
        _record("solcast", "pv_kwh", "2026-11-29T10:00:00", 2.8, 2.0),  # 40%
        _record("solar", "uv", "2026-11-29T10:00:00", 5, 1),  # 40%
    ]
    summary = forecast.scores_summary(tied, NOW)
    assert set(summary["sources"]) == {"meteo", "solcast", "solar"}
    assert summary["chosen"] == "meteo"
    assert forecast.scores_summary(tied[1:], NOW)["chosen"] == "solcast"
    assert forecast.scores_summary(tied[2:], NOW)["chosen"] == "solar"
    assert summary["updated"] == NOW.isoformat()

    better_solar = tied[2:] + [
        _record("solar", "cloud", "2026-11-29T10:00:00", 40, 20),  # 20%
    ]
    assert forecast.scores_summary(tied[:1] + better_solar, NOW)["chosen"] == "solar"


def test_scores_summary_ignores_sources_without_scores():
    records = [
        _record("meteo", "cloud", "2026-11-29T10:00:00", None, 20),
        _record("solcast", "cloud", "2026-11-29T10:00:00", 30, 30),
    ]
    summary = forecast.scores_summary(records, NOW)
    assert summary["sources"]["meteo"]["accuracy"] is None
    assert summary["chosen"] == "solcast"
    assert forecast.scores_summary([], NOW)["chosen"] is None


# -- deviation explanations --------------------------------------------------


def _quiet():
    return (5.0, 5.0, 3.0, 3.0, 30.0, 30.0, 0.0, 0.0)


def test_deviation_reason_reports_each_significant_deviation():
    args = list(_quiet())
    args[0] = 6.2  # 1.2 kWh above plan
    assert forecast.deviation_reason(*args) == (
        "house consumed more than expected (1.2 kWh above plan)"
    )

    args = list(_quiet())
    args[0] = 3.0  # 2.0 kWh below plan
    assert forecast.deviation_reason(*args) == (
        "house consumed less than expected (2.0 kWh below plan)"
    )

    args = list(_quiet())
    args[2], args[3] = 1.2, 3.0
    assert forecast.deviation_reason(*args) == (
        "predicted sunshine did not reach the house (PV 1.8 kWh lower than forecast)"
    )

    args = list(_quiet())
    args[4], args[5] = 82, 30
    assert forecast.deviation_reason(*args) == (
        "more cloud cover than forecast (82% vs 30%)"
    )

    args = list(_quiet())
    args[6], args[7] = 2.1, 0.4
    assert forecast.deviation_reason(*args) == (
        "rain arrived earlier/heavier than forecast (2.1 mm vs 0.4 mm)"
    )


def test_as_local_makes_naive_moments_comparable_with_aware_ones():
    now = dt.datetime.now(dt.UTC).astimezone()
    moment = dt.datetime(2026, 11, 29, 12, 0)

    localised = forecast.as_local(moment)

    assert localised.tzinfo is not None
    # These comparisons used to raise TypeError on the coordinator.
    assert localised <= now
    assert localised < forecast.as_local(moment + dt.timedelta(minutes=1))
    # Already-aware values pass through unchanged.
    assert forecast.as_local(now) is now


def test_deviation_reason_ignores_small_changes_and_unknown_values():
    assert forecast.deviation_reason(*_quiet()) == (
        "forecast matched the measured values closely"
    )
    args = list(_quiet())
    args[0] = 5.2  # 0.2 kWh above plan is not significant
    args[4] = 50  # 20 points of cloud is the threshold, not above it
    assert forecast.deviation_reason(*args) == (
        "forecast matched the measured values closely"
    )
    assert forecast.deviation_reason(None, None, None, None, None, None, None, None) == (
        "forecast matched the measured values closely"
    )
