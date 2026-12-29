"""Text entities: window day selection."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_PRICING_SWITCHOVER_DATE, CONF_SALDERING_END_DATE, DEFAULT_PRICING_SWITCHOVER_DATE, DEFAULT_SALDERING_END_DATE, DOMAIN, WINDOWS
from .coordinator import GoodweTouCoordinator
from .entity import GoodweTouEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: GoodweTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[TextEntity] = [TouDaysEntity(coordinator, number) for number in WINDOWS]
    entities.append(SalderingEndDateEntity(coordinator))
    entities.append(PricingSwitchoverDateEntity(coordinator))
    async_add_entities(entities)


class TouDaysEntity(GoodweTouEntity, TextEntity):
    """Active days of one Time-of-Use window.

    Accepts ``all``, ``weekdays``, ``weekend``, ``none`` or a comma separated
    list of day names such as ``mon,tue,wed,thu,fri``.
    """

    _attr_native_min = 0
    _attr_native_max = 64
    _attr_mode = TextMode.TEXT
    _attr_pattern = r"^[A-Za-z0-9,\- ]*$"

    def __init__(self, coordinator: GoodweTouCoordinator, window: int) -> None:
        super().__init__(
            coordinator,
            f"w{window}_days",
            coordinator._t("entity.window_days", n=window),
            "mdi:calendar-week",
            domain="text",
            object_id=f"window_{window}_days",
        )
        self._window = window

    @property
    def native_value(self) -> str | None:
        window = self.coordinator.data["windows"].get(self._window)
        return window.days if window else None

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.async_set_window_days(self._window, value)


class SalderingEndDateEntity(GoodweTouEntity, TextEntity):
    """Saldering end date (YYYY-MM-DD) used for post-2027 export pricing."""

    _attr_native_min = 0
    _attr_native_max = 16
    _attr_mode = TextMode.TEXT
    _attr_pattern = r"^\d{4}-\d{2}-\d{2}$"

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            CONF_SALDERING_END_DATE,
            coordinator._t("entity.saldering_end_date"),
            "mdi:calendar-end",
            domain="text",
            object_id="saldering_end_date",
        )

    @property
    def native_value(self) -> str | None:
        value = self.coordinator.setting_value(CONF_SALDERING_END_DATE)
        return str(value) if value else DEFAULT_SALDERING_END_DATE

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.async_stage_setting(CONF_SALDERING_END_DATE, str(value).strip())


class PricingSwitchoverDateEntity(GoodweTouEntity, TextEntity):
    """Date (YYYY-MM-DD) when next-year price/tax config becomes active."""

    _attr_native_min = 0
    _attr_native_max = 16
    _attr_mode = TextMode.TEXT
    _attr_pattern = r"^\d{4}-\d{2}-\d{2}$"

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            CONF_PRICING_SWITCHOVER_DATE,
            coordinator._t("entity.pricing_switchover_date"),
            "mdi:calendar-sync",
            domain="text",
            object_id="pricing_switchover_date",
        )

    @property
    def native_value(self) -> str | None:
        value = self.coordinator.setting_value(CONF_PRICING_SWITCHOVER_DATE)
        return str(value) if value else DEFAULT_PRICING_SWITCHOVER_DATE

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.async_stage_setting(CONF_PRICING_SWITCHOVER_DATE, str(value).strip())
