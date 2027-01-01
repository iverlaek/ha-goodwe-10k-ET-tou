"""Adaptive extra safety margin after low-voltage alarms."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from custom_components.goodwe_tou.const import (
    CONF_EXTRA_SAFETY_MARGIN,
    CONF_EXTRA_SAFETY_MARGIN_AT,
    CONF_EXTRA_SAFETY_MARGIN_SOC,
    CONF_EXTRA_SAFETY_MARGIN_VOLTAGE,
    CONF_MIN_SOC,
)
from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.i18n import translate


class _Entry:
    def __init__(self, options=None):
        self.options = dict(options or {})
        self.data = {}


class _ConfigEntries:
    def __init__(self):
        self.updated = []

    def async_update_entry(self, entry, *, options=None, **kwargs):
        if options is not None:
            entry.options = dict(options)
        self.updated.append(dict(entry.options))


class _Hass:
    def __init__(self, states=None):
        self.config_entries = _ConfigEntries()
        self.states = states or {}
        self.tasks = []

    def async_create_task(self, coro):
        self.tasks.append(coro)
        return coro

    async def async_add_executor_job(self, fn, *args):
        return fn(*args)


class _Store:
    def __init__(self):
        self.saved = None

    async def async_save(self, data):
        self.saved = list(data)


def _coordinator(options=None, *, states=None, hass=None):
    coord = object.__new__(GoodweTouCoordinator)
    coord._settings = {}
    coord.config_entry = _Entry(options or {})
    coord.data = {"min_cell_voltage": 3300, "cell_spread": 20}
    coord._t = lambda key, **kwargs: translate("nl", key, **kwargs)
    state_map = dict(states or {})
    coord._float_state = lambda entity_id, default=None: state_map.get(entity_id, default)
    coord._cell_history = []
    coord._activity = []
    coord._activity_store = _Store()
    coord._mirror_activity_files = lambda: None
    coord.recorded = []
    coord._record = lambda action, **kwargs: coord.recorded.append((action, kwargs))
    coord._publish = lambda data: None
    coord.hass = hass or _Hass(state_map)
    return coord


@pytest.mark.asyncio
async def test_extra_safety_margin_raises_to_alarm_soc_and_survives_restart():
    coord = _coordinator({CONF_MIN_SOC: 20})

    await coord._async_raise_extra_safety_margin(3, soc=23.0, voltage=3175)

    assert coord.config_entry.options[CONF_MIN_SOC] == 20
    assert coord.config_entry.options[CONF_EXTRA_SAFETY_MARGIN] == 3
    assert coord.config_entry.options[CONF_EXTRA_SAFETY_MARGIN_SOC] == 23.0
    assert coord.config_entry.options[CONF_EXTRA_SAFETY_MARGIN_VOLTAGE] == 3175
    assert CONF_EXTRA_SAFETY_MARGIN_AT in coord.config_entry.options
    assert coord._effective_min_soc() == 23.0
    assert coord._safety_margin_label() == "20+3% extra safety margin"
    action, kwargs = coord.recorded[-1]
    assert action == "safety_margin"
    assert "20+3% extra safety margin" in kwargs["reason"]

    # Simulate a Home Assistant restart: a fresh coordinator reads the same
    # persisted config-entry options.
    restarted = _coordinator(dict(coord.config_entry.options))
    assert restarted._extra_safety_margin() == 3.0
    assert restarted._effective_min_soc() == 23.0
    assert restarted._safety_margin_label() == "20+3% extra safety margin"


@pytest.mark.asyncio
async def test_low_voltage_alarm_raises_persistent_margin_only_upward():
    states = {"sensor.battery_state_of_charge": 23.0, "sensor.battery_discharge_limit": 120.0}
    coord = _coordinator({CONF_MIN_SOC: 20}, states=states)

    coord._maybe_raise_extra_safety_margin(
        {"cell_low": True, "min_cell_voltage_mv": 3175}
    )
    assert len(coord.hass.tasks) == 1
    await coord.hass.tasks.pop()
    assert coord.config_entry.options[CONF_EXTRA_SAFETY_MARGIN] == 3

    # A later alarm at a lower SOC does not lower the hard margin.
    states["sensor.battery_state_of_charge"] = 22.0
    coord2 = _coordinator(dict(coord.config_entry.options), states=states)
    coord2._maybe_raise_extra_safety_margin(
        {"cell_low": True, "min_cell_voltage_mv": 3150}
    )
    assert coord2.hass.tasks == []
    assert coord2.config_entry.options[CONF_EXTRA_SAFETY_MARGIN] == 3

    # Non-low-voltage warnings do not touch the margin.
    coord3 = _coordinator({CONF_MIN_SOC: 20}, states={"sensor.battery_state_of_charge": 30.0})
    coord3._maybe_raise_extra_safety_margin(
        {"cell_low": False, "cell_imbalance": True, "min_cell_voltage_mv": 3300}
    )
    assert coord3.hass.tasks == []
    assert CONF_EXTRA_SAFETY_MARGIN not in coord3.config_entry.options


def test_plan_min_soc_adds_extra_margin_once():
    coord = _coordinator({CONF_MIN_SOC: 20, CONF_EXTRA_SAFETY_MARGIN: 3})
    assert coord._effective_min_soc() == 23.0
    assert coord._plan_min_soc({}) == 23.0
    # Explicit min_soc override is already the final floor (planner card passes
    # the plan's effective min SOC to forecast_soc).
    assert coord._plan_min_soc({CONF_MIN_SOC: 23}) == 23.0
    assert coord._plan_min_soc({CONF_MIN_SOC: 20}) == 20.0
    assert coord._safety_margin_label() == "20+3% extra safety margin"

    no_extra = _coordinator({CONF_MIN_SOC: 20})
    assert no_extra._safety_margin_label() == ""
