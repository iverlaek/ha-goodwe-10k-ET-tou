"""Cell-health aware SOC watching used by the planner."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from custom_components.goodwe_tou.const import CONF_SOC_ENTITY
from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator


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
