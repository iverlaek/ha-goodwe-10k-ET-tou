"""Cell-health aware SOC watching used by the planner."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from custom_components.goodwe_tou.const import CONF_SOC_ENTITY
from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.i18n import translate
from custom_components.goodwe_tou.optimizer import Plan, PriceSlot


def _coordinator(*, options=None, states=None, data=None):
    coord = object.__new__(GoodweTouCoordinator)
    coord._settings = {}
    coord.config_entry = SimpleNamespace(
        options=dict(options or {}),
        data={},
    )
    coord.data = dict(
        {
            "min_cell_voltage": 3400,
            "cell_spread": 20,
        }
        | (data or {})
    )
    state_map = dict(states or {})
    coord._float_state = lambda entity_id, default=None: state_map.get(entity_id, default)
    coord._cell_history = []
    coord._t = lambda key, **kwargs: translate("nl", key, **kwargs)
    return coord


def test_weak_cells_cap_watched_soc_even_when_bms_looks_healthy():
    coord = _coordinator(
        options={CONF_SOC_ENTITY: "sensor.battery_state_of_charge"},
        states={
            "sensor.battery_state_of_charge": 45.0,
            "sensor.goodwe_effective_soc": 15.0,
            "sensor.battery_discharge_limit": 120.0,
        },
        data={"min_cell_voltage": 3040, "cell_spread": 160},
    )

    soc, raw, cap, reason = coord._watched_soc(min_soc=20.0)

    assert raw == 45.0
    assert cap == 20.0
    assert reason == "weak_cells"
    assert soc == 20.0  # BMS 45% is treated as the 20% reserve: no usable energy.


def test_configured_effective_soc_is_used_and_capped():
    coord = _coordinator(
        options={CONF_SOC_ENTITY: "sensor.goodwe_effective_soc"},
        states={
            "sensor.battery_state_of_charge": 45.0,
            "sensor.goodwe_effective_soc": 15.0,
            "sensor.battery_discharge_limit": 120.0,
        },
        data={"min_cell_voltage": 3160, "cell_spread": 125},
    )

    soc, raw, cap, reason = coord._watched_soc(min_soc=20.0)

    assert raw == 15.0
    assert reason == "weak_cells"
    assert cap == 30.0
    assert soc == 15.0


def test_moderate_cell_spread_derates_soc_progressively():
    coord = _coordinator(
        data={"min_cell_voltage": 3180, "cell_spread": 110},
    )

    cap, reason = coord._cell_soc_cap(min_soc=20.0)

    assert cap == 40.0
    assert reason == "weak_cells"


def test_healthy_cells_do_not_derate_soc():
    coord = _coordinator(
        data={"min_cell_voltage": 3350, "cell_spread": 30},
    )

    cap, reason = coord._cell_soc_cap(min_soc=20.0)

    assert cap is None
    assert reason is None


def test_bms_protection_mode_treats_battery_as_at_minimum():
    coord = _coordinator(
        states={"sensor.battery_discharge_limit": 0.0},
        data={"min_cell_voltage": 3040, "cell_spread": 160},
    )

    cap, reason = coord._cell_soc_cap(min_soc=20.0)

    assert cap == 20.0
    assert reason == "protection"


@pytest.mark.asyncio
async def test_low_cell_does_not_rewrite_configured_min_soc():
    coord = _coordinator(
        data={"min_cell_voltage": 2950, "cell_spread": 220},
    )

    await coord._async_adjust_danger_zone_from_voltage()

    # The old implementation raised min_soc to the optimistic BMS SOC; now
    # cell weakness only affects the watched SOC in the planner.
    assert not hasattr(coord, "hass")


def test_warning_fires_when_cell_voltage_is_low():
    coord = _coordinator(states={"sensor.battery_discharge_limit": 120.0})
    now = dt.datetime.now(dt.UTC)

    warning = coord._evaluate_cell_warning(
        {"min_cell_voltage": 3175, "cell_spread": 30}, now
    )

    assert warning["level"] == "warning"
    assert warning["cell_low"] is True
    assert warning["cell_imbalance"] is False
    assert "CEL laag" in warning["text"]


def test_warning_fires_on_cell_imbalance():
    coord = _coordinator(states={"sensor.battery_discharge_limit": 120.0})
    now = dt.datetime.now(dt.UTC)

    warning = coord._evaluate_cell_warning(
        {"min_cell_voltage": 3300, "cell_spread": 100}, now
    )

    assert warning["level"] == "warning"
    assert warning["cell_imbalance"] is True
    assert "CELL inbalans" in warning["text"]


def test_warning_fires_on_fast_cell_drop():
    coord = _coordinator(states={"sensor.battery_discharge_limit": 120.0})
    now = dt.datetime.now(dt.UTC)
    coord._cell_history = [(now - dt.timedelta(minutes=20), 3175)]

    warning = coord._evaluate_cell_warning(
        {"min_cell_voltage": 3135, "cell_spread": 30}, now
    )

    assert warning["cell_fast_drop"] is True
    assert warning["drop_15m_mv"] == 40
    assert "snelle celdaling" in warning["text"]


def test_fast_drop_at_high_voltage_is_not_a_weak_cell_warning():
    coord = _coordinator(states={"sensor.battery_discharge_limit": 120.0})
    now = dt.datetime.now(dt.UTC)
    coord._cell_history = [(now - dt.timedelta(minutes=20), 3420)]

    warning = coord._evaluate_cell_warning(
        {"min_cell_voltage": 3360, "cell_spread": 20}, now
    )

    assert warning["level"] == "ok"
    assert warning["cell_fast_drop"] is False


def test_bms_protection_is_critical_warning():
    coord = _coordinator(states={"sensor.battery_discharge_limit": 0.0})
    now = dt.datetime.now(dt.UTC)

    warning = coord._evaluate_cell_warning(
        {"min_cell_voltage": 3048, "cell_spread": 155}, now
    )

    assert warning["level"] == "critical"
    assert warning["bms_protection"] is True
    assert warning["cell_imbalance"] is True
    assert warning["cell_low"] is True
    assert "BMS-beveiliging" in warning["text"]


def test_healthy_cells_have_no_warning():
    coord = _coordinator(states={"sensor.battery_discharge_limit": 120.0})
    now = dt.datetime.now(dt.UTC)

    warning = coord._evaluate_cell_warning(
        {"min_cell_voltage": 3350, "cell_spread": 20}, now
    )

    assert warning["level"] == "ok"
    assert warning["codes"] == []
    assert warning["text"] == ""


def test_high_price_event_uses_published_average_and_three_times_threshold():
    coord = _coordinator()
    coord.price_availability = lambda: {"tomorrow_available": True}
    now = dt.datetime(2026, 12, 30, 19, 0, tzinfo=dt.UTC)
    slots = []
    for index in range(192):
        moment = now + dt.timedelta(minutes=15 * index)
        price = 0.25
        if (
            moment.date() == dt.date(2026, 12, 31)
            and moment.hour == 10
            and moment.minute == 0
        ):
            price = 0.90  # > 3 x ~0.256 published average
        slots.append(PriceSlot(time=moment, price=price))

    event = coord._high_price_event(slots, now)

    assert event is not None
    assert event["start"] == dt.datetime(2026, 12, 31, 10, 0, tzinfo=dt.UTC)
    assert event["threshold"] == pytest.approx(event["average"] * 3)
    assert 0.75 < event["threshold"] < 0.80
    assert event["peak"] == pytest.approx(0.90)
    assert event["runs"] == [
        {
            "start": dt.datetime(2026, 12, 31, 10, 0, tzinfo=dt.UTC),
            "stop": dt.datetime(2026, 12, 31, 10, 15, tzinfo=dt.UTC),
        }
    ]


def test_high_price_event_ignores_unpublished_forecast_days():
    coord = _coordinator()
    coord.price_availability = lambda: {"tomorrow_available": False}
    now = dt.datetime(2026, 12, 30, 19, 0, tzinfo=dt.UTC)
    slots = []
    for index in range(192):
        moment = now + dt.timedelta(minutes=15 * index)
        price = 0.25
        if moment.date() == dt.date(2026, 12, 31):
            price = 0.90
        slots.append(PriceSlot(time=moment, price=price))

    assert coord._high_price_event(slots, now) is None


def test_high_price_event_can_include_simulated_future_peak_days():
    coord = _coordinator()
    coord.price_availability = lambda: {"tomorrow_available": True}
    now = dt.datetime(2026, 12, 30, 19, 0, tzinfo=dt.UTC)
    slots = []
    for index in range(192):
        moment = now + dt.timedelta(minutes=15 * index)
        price = 0.25
        if (
            moment.date() == dt.date(2027, 1, 1)
            and moment.hour == 18
            and moment.minute == 0
        ):
            price = 1.25  # simulated peak on day+2, above 3x published average
        slots.append(PriceSlot(time=moment, price=price))

    # Without the simulated-day override the 3rd day is unpublished and ignored.
    assert coord._high_price_event(slots, now) is None
    event = coord._high_price_event(
        slots, now, {dt.date(2027, 1, 1)}
    )
    assert event is not None
    assert event["start"] == dt.datetime(2027, 1, 1, 18, 0, tzinfo=dt.UTC)
    assert event["runs"][0]["start"] == dt.datetime(
        2027, 1, 1, 18, 0, tzinfo=dt.UTC
    )


def test_cell_balance_plan_waits_for_moderate_prices_then_charges_long():
    coord = _coordinator()
    now = dt.datetime(2026, 12, 30, 19, 0, tzinfo=dt.UTC)
    slots = []
    for index in range(96):
        moment = now + dt.timedelta(minutes=15 * index)
        hours = index * 0.25
        if hours < 4:
            price = 0.35  # evening peak: must not charge here
        elif hours < 12:
            price = 0.20  # moderate block
        else:
            price = 0.30
        slots.append(PriceSlot(time=moment, price=price))

    plan = coord._cell_balance_plan(
        slots=slots,
        now=now,
        soc_now=15.0,
        capacity_kwh=30.0,
        charge_kw=7.0,
        rte=0.95,
        target_soc=100.0,
        base_plan=Plan(lang="nl"),
        warning_text="BMS-waarschuwing: CEL laag (3175 mV)",
        charge_percent=70,
    )

    assert plan is not None
    assert plan.windows[0].mode == "charge"
    assert plan.windows[0].power == 1  # standby until below day average -10%
    assert plan.windows[0].start == dt.time(19, 0)
    assert plan.windows[0].stop == dt.time(23, 0)
    charge_windows = [w for w in plan.windows if w.power == 70]
    assert charge_windows
    # Conservative routine charge at 70% -> 11h charge from 23:00, then 4h hold.
    assert charge_windows[0].start == dt.time(23, 0)
    assert charge_windows[0].stop == dt.time(23, 59)
    assert any(w.start == dt.time(0, 0) and w.stop == dt.time(10, 0) for w in charge_windows)
    hold_windows = [w for w in plan.windows if w.power == 1 and w.start == dt.time(10, 0)]
    assert hold_windows and hold_windows[0].stop == dt.time(14, 0)
    assert any(w.forced for w in plan.windows)
    assert any("BMS-waarschuwing" in note for note in plan.notes)
    assert any("laden" in r.text.lower() or "laad" in r.text.lower() for r in plan.reasons)
    assert plan.slot_schedule[0]["mode"] == "charge"
    assert plan.slot_schedule[0]["power"] == 1
    assert next(
        entry for entry in plan.slot_schedule
        if dt.datetime.fromisoformat(str(entry["time"])) >= now + dt.timedelta(hours=4)
    )["power"] == 70
    assert next(
        entry for entry in plan.slot_schedule
        if dt.datetime.fromisoformat(str(entry["time"])) >= now + dt.timedelta(hours=15)
    )["power"] == 1
