"""Temporary reproduction of the live config entry setup failure."""

from unittest.mock import patch

import pytest

pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.goodwe_tou.goodwe_udp import GoodweUdpClient

from test_integration import BASE, TOU_REGISTERS, _read_from

OPTIONS = {
    "adaptive_load": True,
    "battery_cost": 0.0,
    "capacity_kwh": 30.0,
    "charge_kw": 6.0,
    "charge_windows": 2,
    "degree_base_c": 15.5,
    "deviation_size": 2160,
    "discharge_kw": 6.0,
    "discharge_windows": 2,
    "export_hours": 1.0,
    "export_limit": 19000,
    "export_min_spread": 0.05,
    "language": "nl",
    "load_entity": "sensor.house_consumption",
    "log_size": 1000,
    "manual_window": 4,
    "min_cell_voltage": 3000,
    "min_soc": 0.0,
    "power_kw": 7.0,
    "price_entity": "sensor.average_electricity_price",
    "price_source": "tibber",
    "profile_days": 10,
    "profile_enabled": True,
    "profile_grid_entity": "sensor.meter_active_power_total",
    "profile_grid_invert": False,
    "profile_load_entity": "sensor.house_consumption",
    "pv_entity": "sensor.energy_production_today_remaining",
    "pv_factor": 0.5,
    "pv_power_entity": "sensor.pv_power",
    "recheck_minutes": 15,
    "rte": 0.9500000000000001,
    "scan_interval": 60,
    "soc_entity": "sensor.goodwe_effective_soc",
    "standby_kw": 1.2,
    "target_soc": 100.0,
    "temp_coeff": 0.05,
    "tibber_home": "",
    "tibber_prices": True,
    "weather_entity": "weather.forecast_home",
    "window_power": 100,
}


@pytest.mark.asyncio
async def test_live_options_setup(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain="goodwe_tou",
        data={"host": "192.168.20.58", "port": 8899, "comm_addr": 247},
        options=OPTIONS,
    )
    entry.add_to_hass(hass)
    store = list(TOU_REGISTERS)
    with (
        patch.object(GoodweUdpClient, "read_registers", side_effect=_read_from(store)),
        patch.object(GoodweUdpClient, "write_register"),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id), entry.state
        await hass.async_block_till_done()
