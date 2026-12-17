"""Select entities for staged system configuration settings."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    BATTERY_CHEMISTRIES,
    BATTERY_COUPLINGS,
    CONF_BATTERY_CHEMISTRY,
    CONF_BATTERY_COUPLED,
    CONF_PRICE_SOURCE,
    DOMAIN,
    PRICE_SOURCES,
    PRICE_SOURCE_ENTITY,
    PRICE_SOURCE_ENTSOE,
)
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
            BatteryChemistrySelect(coordinator),
            BatteryCouplingSelect(coordinator),
            PriceSourceSelect(coordinator),
        ]
    )


class _SettingSelect(GoodweTouEntity, SelectEntity):
    """A staged config-entry setting exposed as a select."""

    _key: str
    _values: tuple[str, ...]

    @property
    def options(self) -> list[str]:
        return [self.coordinator._t(f"setting.{self._key}.{value}") for value in self._values]

    @property
    def current_option(self) -> str | None:
        value = str(self.coordinator.setting_value(self._key))
        if value not in self._values:
            value = self._values[0]
        return self.coordinator._t(f"setting.{self._key}.{value}")

    async def async_select_option(self, option: str) -> None:
        for value in self._values:
            if self.coordinator._t(f"setting.{self._key}.{value}") == option:
                await self.coordinator.async_stage_setting(self._key, value)
                self.async_write_ha_state()
                return


class BatteryChemistrySelect(_SettingSelect):
    """Battery cell chemistry; used for conservative charge-curve defaults."""

    _key = CONF_BATTERY_CHEMISTRY
    _values = BATTERY_CHEMISTRIES

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "battery_chemistry",
            None,
            "mdi:flask",
            domain="select",
            object_id="battery_chemistry",
            translation_key="battery_chemistry",
        )


class BatteryCouplingSelect(_SettingSelect):
    """Whether batteries share one connection or sit on separate connections/phases."""

    _key = CONF_BATTERY_COUPLED
    _values = BATTERY_COUPLINGS

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "battery_coupled",
            None,
            "mdi:connection",
            domain="select",
            object_id="battery_coupled",
            translation_key="battery_coupled",
        )

class PriceSourceSelect(_SettingSelect):
    """Which price source the planner uses (Tibber / ENTSO-e entity)."""

    _key = CONF_PRICE_SOURCE
    _values = PRICE_SOURCES

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "price_source",
            None,
            "mdi:currency-eur",
            domain="select",
            object_id="price_source",
            translation_key="price_source",
        )

    @property
    def current_option(self) -> str | None:
        value = str(self.coordinator.setting_value(self._key))
        if value == PRICE_SOURCE_ENTITY:
            value = PRICE_SOURCE_ENTSOE
        if value not in self._values:
            value = self._values[0]
        return self.coordinator._t(f"setting.{self._key}.{value}")



class _SettingSelect(GoodweTouEntity, SelectEntity):
    """A staged config-entry setting exposed as a select."""

    _key: str
    _values: tuple[str, ...]

    @property
    def options(self) -> list[str]:
        return [self.coordinator._t(f"setting.{self._key}.{value}") for value in self._values]

    @property
    def current_option(self) -> str | None:
        value = str(self.coordinator.setting_value(self._key))
        if value not in self._values:
            value = self._values[0]
        return self.coordinator._t(f"setting.{self._key}.{value}")

    async def async_select_option(self, option: str) -> None:
        for value in self._values:
            if self.coordinator._t(f"setting.{self._key}.{value}") == option:
                await self.coordinator.async_stage_setting(self._key, value)
                self.async_write_ha_state()
                return


class BatteryChemistrySelect(_SettingSelect):
    """Battery cell chemistry; used for conservative charge-curve defaults."""

    _key = CONF_BATTERY_CHEMISTRY
    _values = BATTERY_CHEMISTRIES

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "battery_chemistry",
            None,
            "mdi:flask",
            domain="select",
            object_id="battery_chemistry",
            translation_key="battery_chemistry",
        )


class BatteryCouplingSelect(_SettingSelect):
    """Whether batteries share one connection or sit on separate connections/phases."""

    _key = CONF_BATTERY_COUPLED
    _values = BATTERY_COUPLINGS

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "battery_coupled",
            None,
            "mdi:connection",
            domain="select",
            object_id="battery_coupled",
            translation_key="battery_coupled",
        )

class PriceSourceSelect(_SettingSelect):
    """Which price source the planner uses (Tibber / ENTSO-e entity)."""

    _key = CONF_PRICE_SOURCE
    _values = PRICE_SOURCES

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "price_source",
            None,
            "mdi:currency-eur",
            domain="select",
            object_id="price_source",
            translation_key="price_source",
        )

    @property
    def current_option(self) -> str | None:
        value = str(self.coordinator.setting_value(self._key))
        if value == PRICE_SOURCE_ENTITY:
            value = PRICE_SOURCE_ENTSOE
        if value not in self._values:
            value = self._values[0]
        return self.coordinator._t(f"setting.{self._key}.{value}")

