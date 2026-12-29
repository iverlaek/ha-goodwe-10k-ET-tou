"""Switch entities: ECO mode and the automatic quarter-hour re-check."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import (
    CALIBRATION_MODE_ASSUMED,
    CALIBRATION_MODE_WINDOW,
    CONF_NET_EXPORTER,
    DEFAULT_NET_EXPORTER,
    DOMAIN,
    ECO_WORK_MODE,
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
            TouEcoSwitch(coordinator),
            TouAutoReplanSwitch(coordinator),
            TouBlockWriteSwitch(coordinator),
            TouChargeCalibrationSwitch(coordinator),
            NetExporterSwitch(coordinator),
        ]
    )


class TouEcoSwitch(GoodweTouEntity, SwitchEntity):
    """Turns ECO work mode (``work_mode = 3``) on or off.

    Time-of-Use only runs while the inverter is in ECO mode. Turning this switch
    off sets the inverter to general mode (``work_mode = 0``).
    """

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "eco_mode",
            None,
            "mdi:leaf",
            domain="switch",
            object_id="eco_mode",
            translation_key="eco_mode",
        )

    @property
    def is_on(self) -> bool | None:
        work_mode = self.coordinator.data.get("work_mode")
        if work_mode is None:
            return None
        return work_mode == ECO_WORK_MODE

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_eco(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_eco(False)


class TouAutoReplanSwitch(GoodweTouEntity, RestoreEntity, SwitchEntity):
    """Pauses or enables the automatic quarter-hour re-check.

    When it is on, the integration re-checks the plan every quarter hour and
    writes a new plan (with the reason in the activity log) whenever the
    scheduled windows are no longer the cheapest. Turn it off to keep the plan
    that is on the inverter now.
    """

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "auto_replan",
            None,
            "mdi:autorenew",
            domain="switch",
            object_id="auto_herberekening",
            translation_key="auto_replan",
        )

    @property
    def is_on(self) -> bool:
        return self.coordinator.auto_replan_enabled

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        # Plan store (loaded by coordinator) is the source of truth when present;
        # RestoreEntity is fallback for older installs / missing plan.
        plan = self.coordinator._plan if isinstance(getattr(self.coordinator, "_plan", None), dict) else {}
        has_stored = "auto_replan_enabled" in plan or "planner_manual_mode" in plan
        if not has_stored and last is not None and last.state in ("on", "off"):
            enabled = last.state == "on"
            self.coordinator.auto_replan_enabled = enabled
            if enabled:
                self.coordinator.planner_manual_mode = "auto"
                self.coordinator.planner_manual_resume_at = None
            elif self.coordinator.planner_manual_mode == "auto":
                self.coordinator.planner_manual_mode = "permanent"

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.auto_replan_enabled = True
        mode = self.coordinator.planner_manual_mode
        if mode not in ("auto", "aggressive"):
            mode = "auto"
        self.coordinator.planner_manual_mode = mode
        self.coordinator.planner_manual_resume_at = None
        if self.coordinator._plan is not None:
            self.coordinator._plan["planner_manual_mode"] = mode
            self.coordinator._plan["planner_manual_resume_at"] = None
            self.coordinator._plan["auto_replan_enabled"] = True
            self.coordinator._plan_store.async_delay_save(lambda: self.coordinator._plan, 2.0)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.auto_replan_enabled = False
        self.coordinator.planner_manual_mode = "permanent"
        self.coordinator.planner_manual_resume_at = None
        if self.coordinator._plan is not None:
            self.coordinator._plan["planner_manual_mode"] = "permanent"
            self.coordinator._plan["planner_manual_resume_at"] = None
            self.coordinator._plan["auto_replan_enabled"] = False
            self.coordinator._plan_store.async_delay_save(lambda: self.coordinator._plan, 2.0)
        self.async_write_ha_state()


class TouBlockWriteSwitch(GoodweTouEntity, RestoreEntity, SwitchEntity):
    """Blocks every write to the inverter, including auto re-check."""

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "block_write",
            None,
            "mdi:lock-outline",
            domain="switch",
            object_id="block_write",
            translation_key="block_write",
        )

    @property
    def is_on(self) -> bool:
        return self.coordinator.write_blocked

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        plan = self.coordinator._plan if isinstance(getattr(self.coordinator, "_plan", None), dict) else {}
        if "write_blocked" not in plan and last is not None and last.state in ("on", "off"):
            self.coordinator.write_blocked = last.state == "on"

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.coordinator.write_blocked = True
        if self.coordinator._plan is not None:
            self.coordinator._plan["write_blocked"] = True
            self.coordinator._plan_store.async_delay_save(lambda: self.coordinator._plan, 2.0)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.coordinator.write_blocked = False
        if self.coordinator._plan is not None:
            self.coordinator._plan["write_blocked"] = False
            self.coordinator._plan_store.async_delay_save(lambda: self.coordinator._plan, 2.0)
        self.async_write_ha_state()


class TouChargeCalibrationSwitch(GoodweTouEntity, RestoreEntity, SwitchEntity):
    """Choose between assumed kW values and a one-time power test.

    Turning it on asks for the test in an appropriate time window; the config
    flow can also choose to run it immediately after installation. Turning it
    off goes back to the assumed 100 W per percent curve.
    """

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "charge_calibration",
            None,
            "mdi:battery-sync",
            domain="switch",
            object_id="charge_calibration",
            translation_key="charge_calibration_switch",
        )

    @property
    def is_on(self) -> bool:
        return self.coordinator.calibration_mode != CALIBRATION_MODE_ASSUMED

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last = await self.async_get_last_state()
        if (
            last is not None
            and last.state in ("on", "off")
            and self.coordinator.calibration_source == "assumed"
        ):
            mode = CALIBRATION_MODE_WINDOW if last.state == "on" else CALIBRATION_MODE_ASSUMED
            await self.coordinator.async_set_calibration_mode(mode)

    async def async_turn_on(self, **kwargs: Any) -> None:
        mode = self.coordinator.calibration_mode
        if mode == CALIBRATION_MODE_ASSUMED:
            mode = CALIBRATION_MODE_WINDOW
        await self.coordinator.async_set_calibration_mode(mode)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_calibration_mode(CALIBRATION_MODE_ASSUMED)
        self.async_write_ha_state()


class NetExporterSwitch(GoodweTouEntity, SwitchEntity):
    """2026 net-exporter rule: no energy tax + BTW refund on annual export surplus."""

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "net_exporter",
            coordinator._t("entity.net_exporter_2026"),
            "mdi:transmission-tower-export",
            domain="switch",
            object_id="net_exporter_2026",
        )

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator._option(CONF_NET_EXPORTER, DEFAULT_NET_EXPORTER))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set(False)

    async def _set(self, value: bool) -> None:
        options = dict(self.coordinator.config_entry.options)
        options[CONF_NET_EXPORTER] = bool(value)
        self.coordinator.hass.config_entries.async_update_entry(self.coordinator.config_entry, options=options)
        self.coordinator.async_update_listeners()
