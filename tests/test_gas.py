"""Pure unit tests for the temperature-driven gas model."""

from __future__ import annotations

import datetime as dt

from conftest import load

gas_model = load("gas_model")


def _recent_cold_samples(today: dt.date, count: int = 14):
    samples = []
    for i in range(1, count + 1):
        temp = 9.0 - (i % 5)  # 5..9 °C
        m3 = 0.4 + 0.3 * (18.0 - temp)
        samples.append((today - dt.timedelta(days=i), temp, m3))
    return samples


def test_recent_days_dominate_old_mild_season():
    today = dt.date(2026, 12, 30)
    old = [
        (today - dt.timedelta(days=180 + i), 16.0, 0.1) for i in range(30)
    ]
    model = gas_model.fit_heating_model(old + _recent_cold_samples(today), today)

    assert model["available"] is True
    assert model["base_m3"] >= 0.0
    assert gas_model.forecast_m3(8.55, model) > 2.5


def test_base_use_is_never_negative():
    today = dt.date(2026, 12, 30)
    samples = [
        (today - dt.timedelta(days=200 + i), 17.0, 0.0) for i in range(30)
    ] + _recent_cold_samples(today)
    model = gas_model.fit_heating_model(samples, today)

    assert model["available"] is True
    assert model["base_m3"] >= 0.0
    assert gas_model.forecast_m3(5.0, model) >= 0.0


def test_pre_heating_period_is_ignored_when_recent_window_is_full():
    today = dt.date(2026, 12, 30)
    recent = _recent_cold_samples(today, count=20)
    earlier = [
        (today - dt.timedelta(days=35 + i), 8.0, 0.1) for i in range(10)
    ]

    assert gas_model.fit_heating_model(recent, today) == gas_model.fit_heating_model(
        earlier + recent, today
    )


def test_today_is_excluded_from_training():
    today = dt.date(2026, 12, 30)
    samples = _recent_cold_samples(today)
    without_today = gas_model.fit_heating_model(samples, today)
    with_today = gas_model.fit_heating_model(
        samples + [(today, 9.0, 99.0)], today
    )

    assert with_today == without_today


def test_today_planner_never_drops_below_realised_gas():
    m3, estimated = gas_model.resolve_day_m3(
        2.116, 1.2765, is_today=True, prefer_actual_today=False
    )

    assert m3 == 2.116
    assert estimated is False


def test_today_forecast_above_actual_stays_estimated():
    m3, estimated = gas_model.resolve_day_m3(
        1.0, 1.5, is_today=True, prefer_actual_today=False
    )

    assert m3 == 1.5
    assert estimated is True


def test_passed_day_uses_actual_and_cost_view_prefers_today_actual():
    assert gas_model.resolve_day_m3(
        2.0, 1.5, is_today=False, prefer_actual_today=False
    ) == (2.0, False)
    assert gas_model.resolve_day_m3(
        1.2, 1.5, is_today=True, prefer_actual_today=True
    ) == (1.2, False)
