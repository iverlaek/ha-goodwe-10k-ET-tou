"""Number entities: window power and the planner economics.

The four window powers are the scheduler itself. The three planner settings
(battery wear, round-trip efficiency and minimum export spread) are the numbers
that decide whether charging and exporting pay off; they live here so they show
up in the device's Controls instead of only in the Configure dialog.
"""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, WINDOWS
from .coordinator import GoodweTouCoordinator
from .entity import GoodweTouEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: GoodweTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            *(TouPowerEntity(coordinator, number) for number in WINDOWS),
            TouBatteryCostEntity(coordinator),
            TouRteEntity(coordinator),
            TouExportSpreadEntity(coordinator),
            TouMaxChargePowerEntity(coordinator),
        ]
    )


class TouPowerEntity(GoodweTouEntity, NumberEntity):
    """Signed charge/discharge power of one Time-of-Use window.

    The value is a signed percentage: ``-100`` charges at full power, ``0``
    disables the window and ``+100`` discharges at full power.
    """

    _attr_native_min_value = -100
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: GoodweTouCoordinator, window: int) -> None:
        super().__init__(
            coordinator,
            f"w{window}_power",
            coordinator._t("entity.window_power", n=window),
            "mdi:battery-charging",
            domain="number",
            object_id=f"window_{window}_power",
        )
        self._window = window

    @property
    def native_value(self) -> float | None:
        window = self.coordinator.data["windows"].get(self._window)
        return float(window.signed_power) if window else None

    @property
    def icon(self) -> str:
        value = self.native_value or 0
        if value < 0:
            return "mdi:battery-arrow-down"
        if value > 0:
            return "mdi:battery-arrow-up"
        return "mdi:battery-off-outline"

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_window_power(self._window, int(value))


class TouBatteryCostEntity(GoodweTouEntity, NumberEntity):
    """Battery wear added to every purchased kWh, in cent per kWh."""

    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = "ct/kWh"
    _attr_mode = NumberMode.BOX
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "battery_cost",
            coordinator._t("entity.battery_cost"),
            "mdi:cash-minus",
            domain="number",
            object_id="battery_cost",
        )

    @property
    def native_value(self) -> float:
        return round(self.coordinator.battery_cost_per_kwh * 100, 1)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_battery_cost(value)


class TouRteEntity(GoodweTouEntity, NumberEntity):
    """Round-trip efficiency of the battery, in percent."""

    _attr_native_min_value = 10
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "rte",
            coordinator._t("entity.rte"),
            "mdi:percent",
            domain="number",
            object_id="rte",
        )

    @property
    def native_value(self) -> float:
        return round(self.coordinator.rte * 100)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_rte(value)


class TouExportSpreadEntity(GoodweTouEntity, NumberEntity):
    """Minimum export spread over the purchase price, in cent per kWh."""

    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "ct/kWh"
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "export_min_spread",
            coordinator._t("entity.export_min_spread"),
            "mdi:swap-horizontal",
            domain="number",
            object_id="export_min_spread",
        )

    @property
    def native_value(self) -> float:
        return round(self.coordinator.export_min_spread * 100)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_export_min_spread(value)


class TouMaxChargePowerEntity(GoodweTouEntity, NumberEntity):
    """The highest charge power the dynamic zero-export regulator may use.

    The inverter saturates around 7 kW, so the useful range is 0-10 kW; asking
    for 70% or 100% both hits the same hardware ceiling. Setting this to 0
    effectively pauses dynamic charging without switching it off.
    """

    _attr_native_min_value = 0
    _attr_native_max_value = 10
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = "kW"
    _attr_mode = NumberMode.BOX
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "max_charge_power",
            coordinator._t("entity.max_charge_power"),
            "mdi:flash",
            domain="number",
            object_id="max_charge_power",
        )

    @property
    def native_value(self) -> float:
        return round(self.coordinator.max_charge_power_kw, 1)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_max_charge_power(value)
