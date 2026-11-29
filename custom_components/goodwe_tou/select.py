"""Select entities: the operating-mode selector and the constant return mode.

The operating mode replaces the old on/off "auto-recheck" switch. A switch can
only say on or off, but there are multiple strategies to choose from, so a
``select`` is the natural fit: picking an option immediately puts the inverter
into that strategy (work mode, windows and re-check all follow).
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONSTANT_RETURN_MODES, DOMAIN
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
            TouModeSelect(coordinator),
            TouConstantReturnSelect(coordinator),
        ]
    )


class TouModeSelect(GoodweTouEntity, SelectEntity):
    """The single operating-mode selector for the inverter.

    The options are translated to the language the integration speaks; the
    coordinator keeps the untranslated key, so changing the language never moves
    the entity or changes its stored state.
    """

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "mode",
            coordinator._t("entity.mode"),
            "mdi:state-machine",
            domain="select",
            object_id="mode",
        )

    @property
    def options(self) -> list[str]:
        return self.coordinator.mode_options()

    @property
    def current_option(self) -> str | None:
        return self.coordinator.mode_label

    async def async_select_option(self, option: str) -> None:
        mode = self.coordinator.mode_from_label(option)
        if mode is None:
            return
        await self.coordinator.async_set_mode(mode)
        self.async_write_ha_state()


class TouConstantReturnSelect(GoodweTouEntity, SelectEntity):
    """The mode a constant charge/discharge run returns to when it finishes."""

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "constant_return",
            coordinator._t("entity.constant_return"),
            "mdi:backup-restore",
            domain="select",
            object_id="constant_return",
        )

    @property
    def options(self) -> list[str]:
        return [self.coordinator._t(f"mode.option.{key}") for key in CONSTANT_RETURN_MODES]

    @property
    def current_option(self) -> str | None:
        return self.coordinator._t(f"mode.option.{self.coordinator.constant_return}")

    async def async_select_option(self, option: str) -> None:
        for key in CONSTANT_RETURN_MODES:
            if self.coordinator._t(f"mode.option.{key}") == option:
                await self.coordinator.async_set_constant_return(key)
                self.async_write_ha_state()
                return
