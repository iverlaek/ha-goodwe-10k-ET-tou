"""Number entities: window power and the planner's condition settings."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_BATTERY_COST_PER_KWH,
    CONF_EXPORT_MIN_SPREAD,
    CONF_MAX_CHARGE_POWER,
    CONF_RTE,
    DOMAIN,
    WINDOWS,
)
from .coordinator import GoodweTouCoordinator
from .entity import GoodweTouEntity

#: key, entity-id suffix, name, icon, unit, min, max, step. The suffix and key
#: are pinned: older installs left these entity ids in the registry, and the
#: planner card still reads them by id.
SETTINGS = (
    (
        CONF_EXPORT_MIN_SPREAD,
        "export_min_spread",
        "Minimale export-spread",
        "mdi:swap-horizontal",
        "ct/kWh",
        0,
        100,
        1,
    ),
    (
        CONF_BATTERY_COST_PER_KWH,
        "battery_cost",
        "Batterijkosten",
        "mdi:cash-minus",
        "ct/kWh",
        0,
        100,
        0.5,
    ),
    (
        CONF_RTE,
        "rte",
        "Batterijrendement (RTE)",
        "mdi:percent",
        PERCENTAGE,
        10,
        100,
        1,
    ),
    (
        CONF_MAX_CHARGE_POWER,
        "max_charge_power",
        "Maximaal laadvermogen",
        "mdi:flash",
        UnitOfPower.KILO_WATT,
        0,
        10,
        0.1,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: GoodweTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(TouPowerEntity(coordinator, number) for number in WINDOWS)
    async_add_entities(SettingNumberEntity(coordinator, *setting) for setting in SETTINGS)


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


class SettingNumberEntity(GoodweTouEntity, NumberEntity):
    """A planner condition. Changing it stages a value until Apply is pressed."""

    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: GoodweTouCoordinator,
        key: str,
        object_id: str,
        name: str,
        icon: str,
        unit: str,
        minimum: float,
        maximum: float,
        step: float,
    ) -> None:
        super().__init__(
            coordinator,
            key,
            name,
            icon,
            domain="number",
            object_id=object_id,
        )
        self._key = key
        self._attr_native_unit_of_measurement = unit
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step

    @property
    def native_value(self) -> float:
        return float(self.coordinator.setting_value(self._key))

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_stage_setting(self._key, float(value))
