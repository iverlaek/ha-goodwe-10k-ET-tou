"""Sensor entities: the activity log, the lowest cell voltage and Tibber prices."""

from __future__ import annotations

import datetime as dt
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_COUNT,
    CONF_CAPACITY_KWH,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_P1_POWER_ENTITY,
    CONF_PRICE_SOURCE,
    CONF_TIBBER_PRICES,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DEFAULT_BATTERY_COUNT,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_EXPORT_PRICE_ENTITY,
    DEFAULT_P1_POWER_ENTITY,
    DEFAULT_PRICE_SOURCE,
    DEFAULT_TIBBER_PRICES,
    PRICE_SOURCE_JEROEN,
    PLANNER_HORIZON_DAYS,
    DEVICE_NAME,
    DEVICE_SLUG,
    DOMAIN,
    MANUFACTURER,
    MODEL,
)
from .coordinator import (
    GoodweTouCoordinator,
    JeroenPriceCoordinator,
    TibberPriceCoordinator,
)
from .entity import GoodweTouEntity
from .forecast import as_local
from .prices import current_price

# Keep the state attributes comfortably under Home Assistant's 16 KB limit; the
# full log (up to 1000 entries) is available through ``goodwe_tou.get_activity``.
_ATTR_LIMIT = 50


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: GoodweTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = [
        TouActivitySensor(coordinator),
        TouCellVoltageSensor(coordinator),
        TouPlanSensor(coordinator),
        TouChargeControlSensor(coordinator),
        TouRetrySensor(coordinator),
        TouProfileSensor(coordinator),
        TouTrustSensor(coordinator),
        TouTrustSensor(coordinator, "meteo"),
        TouTrustSensor(coordinator, "solcast"),
        TouTrustSensor(coordinator, "solar"),
        TouBatteryDischargeMeterSensor(coordinator),
    ]
    price_source = coordinator.config_entry.options.get(
        CONF_PRICE_SOURCE,
        coordinator.config_entry.data.get(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE),
    )
    if price_source == PRICE_SOURCE_JEROEN and coordinator.jeroen_price_coordinator is not None:
        entities.append(TouPricesSensor(coordinator, coordinator.jeroen_price_coordinator))
    elif coordinator.price_coordinator is not None and coordinator.config_entry.options.get(
        CONF_TIBBER_PRICES, DEFAULT_TIBBER_PRICES
    ):
        entities.append(TouPricesSensor(coordinator, coordinator.price_coordinator))
    async_add_entities(entities)


class TouActivitySensor(GoodweTouEntity, SensorEntity):
    """Number of writes to the inverter, with the latest entries as attributes.

    The state is how many entries the log currently holds; ``entries`` holds the
    newest ones (the full log is available through the ``goodwe_tou.get_activity``
    service). ``last_time`` changes on every write, which the log card uses to
    refresh.
    """

    _unrecorded_attributes = frozenset({"entries"})

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "activity_log",
            None,
            "mdi:history",
            domain="sensor",
            object_id="activity_log",
            translation_key="activity_log",
        )

    @property
    def native_value(self) -> int:
        return len(self.coordinator.data.get("activity", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        entries = self.coordinator.data.get("activity", [])
        latest = entries[0] if entries else None
        return {
            "entries": entries[:_ATTR_LIMIT],
            "total": len(entries),
            "last_time": latest.get("time") if latest else None,
            "last_action": latest.get("action") if latest else None,
            "last_result": latest.get("result") if latest else None,
            # How often a write had to be re-sent (the flaky dongle); the log
            # card shows this only while it is non-zero.
            "retries": self.coordinator.retry_summary(),
            # The cards read the language from here when they have no override.
            "language": self.coordinator.language,
        }


class TouCellVoltageSensor(GoodweTouEntity, SensorEntity):
    """The lowest battery cell voltage, with the guard threshold as an attribute.

    The state of charge can look healthy while one cell is nearly empty, so this
    is the value the automation watches. When it drops below ``threshold`` the
    re-check stops itself and the activity log points at the SEMS/SolarGo app.
    """

    _attr_native_unit_of_measurement = "mV"

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "min_cell_voltage",
            None,
            "mdi:battery-heart",
            domain="sensor",
            object_id="laagste_celspanning",
            translation_key="min_cell_voltage",
        )

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.get("min_cell_voltage")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        warning = self.coordinator.data.get("bms_warning") or {}
        return {
            "threshold": self.coordinator.min_cell_voltage_threshold,
            "max_cell_voltage": self.coordinator.data.get("max_cell_voltage"),
            "cell_spread": self.coordinator.data.get("cell_spread"),
            "spread_threshold": 200,
            "battery_charge_today_kwh": self.coordinator.data.get("battery_charge_today"),
            "battery_discharge_today_kwh": self.coordinator.data.get("battery_discharge_today"),
            "bms_warning_level": warning.get("level", "ok"),
            "bms_warnings": warning.get("codes", []),
            "cell_low": bool(warning.get("cell_low")),
            "cell_imbalance": bool(warning.get("cell_imbalance")),
            "cell_fast_drop": bool(warning.get("cell_fast_drop")),
            "bms_protection": bool(warning.get("bms_protection")),
            "bms_limit_derated": bool(warning.get("bms_limit_derated")),
            "bms_discharge_limit_a": warning.get("discharge_limit_a"),
            "cell_drop_15m_mv": warning.get("drop_15m_mv"),
            "cell_drop_30m_mv": warning.get("drop_30m_mv"),
            "cell_drop_60m_mv": warning.get("drop_60m_mv"),
            "warning_text": warning.get("text", ""),
        }


class TouPlanSensor(GoodweTouEntity, SensorEntity):
    """The last computed plan, with the reason behind every window.

    The four windows on the inverter only say *what* runs when; the planner also
    works out *why*. This sensor carries that reasoning (``reasons`` keyed by the
    1-based window number) plus the plan's summary and notes, so the dashboard can
    show the reason next to each window without recomputing the plan. The state is
    how many windows the plan filled in.
    """

    _unrecorded_attributes = frozenset(
        {"windows", "reasons", "notes", "tomorrow", "decision_history", "rolling_windows", "pricing"}
    )

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "plan",
            None,
            "mdi:calendar-clock",
            domain="sensor",
            object_id="plan",
            translation_key="plan",
        )

    @property
    def native_value(self) -> int:
        demo = getattr(self.coordinator, "_demo_cell_balance_payload", None)
        if isinstance(demo, dict):
            return len(demo.get("windows", []))
        plan = self.coordinator.data.get("plan") or {}
        return len(plan.get("windows", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        plan = self.coordinator.data.get("plan") or {}
        entry = getattr(self.coordinator, 'config_entry', None) or getattr(self.coordinator, 'entry', None)
        opts = {**entry.data, **entry.options} if entry else {}
        battery_count = int(float(opts.get(CONF_BATTERY_COUNT, DEFAULT_BATTERY_COUNT) or DEFAULT_BATTERY_COUNT))
        battery_capacity = float(opts.get(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH) or DEFAULT_BATTERY_CAPACITY_KWH)
        capacity_kwh = max(0.0, battery_count * battery_capacity)
        if opts.get(CONF_CAPACITY_KWH) is not None:
            capacity_kwh = float(opts.get(CONF_CAPACITY_KWH) or capacity_kwh)
        attrs = {
            "windows": plan.get("windows", []),
            "reasons": plan.get("reasons", []),
            "summary": plan.get("summary"),
            "notes": plan.get("notes", []),
            "tomorrow": plan.get("tomorrow"),
            "pricing": plan.get("pricing") or {},
            "export_min_spread": plan.get("export_min_spread"),
            "fixed_price": plan.get("fixed_price"),
            "planned_at": plan.get("planned_at"),
            "initializing": bool(getattr(self.coordinator, "startup_initializing", False)),
            "auto_replan_error": self.coordinator.data.get("auto_replan_error"),
            "decision_history": plan.get("decision_history", [])[:5],
            "slot_schedule": plan.get("slot_schedule", []),
            "rolling_windows": plan.get("rolling_windows", []),
            "planner_manual_mode": plan.get("planner_manual_mode", "auto"),
            "planner_manual_resume_at": plan.get("planner_manual_resume_at"),
            "p1_power_entity": opts.get(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY),
            "export_price_entity": opts.get(CONF_EXPORT_PRICE_ENTITY, DEFAULT_EXPORT_PRICE_ENTITY),
            "power_kw": float(opts.get("power_kw", 7.0) or 7.0),
            "charge_kw": float(opts.get("charge_kw", 0) or 0),
            "discharge_kw": float(opts.get("discharge_kw", 0) or 0),
            "max_charge_power": float(opts.get("inverter_rated_kw", 10.0) or 10.0) * float(opts.get("charge_control_cap_percent", 70) or 70) / 100.0,
            "capacity_kwh": capacity_kwh,
            "min_soc": float(
                plan.get("min_soc")
                if plan.get("min_soc") is not None
                else self.coordinator._effective_min_soc()
            ),
            "min_soc_base": float(self.coordinator._base_min_soc()),
            "extra_safety_margin": float(
                plan.get("extra_safety_margin")
                if plan.get("extra_safety_margin") is not None
                else self.coordinator._extra_safety_margin()
            ),
            "safety_margin_label": self.coordinator._safety_margin_label(),
            "extra_safety_margin_at": str(
                self.coordinator._option("extra_safety_margin_at", "") or ""
            ),
            "extra_safety_margin_soc": self.coordinator._option("extra_safety_margin_soc", None),
            "target_soc": 100.0,
            "soc_used": plan.get("soc_used"),
            "soc_raw": plan.get("soc_raw"),
            "cell_soc_cap": plan.get("cell_soc_cap"),
            "cell_soc_reason": plan.get("cell_soc_reason"),
            "cell_balance_active": bool(plan.get("cell_balance_active")),
            "high_price_force_charge": bool(plan.get("high_price_force_charge")),
            "soc_entity": self.coordinator._configured_soc_entity(),
        }
        demo = getattr(self.coordinator, "_demo_cell_balance_payload", None)
        if isinstance(demo, dict):
            for key in (
                "windows",
                "reasons",
                "summary",
                "notes",
                "tomorrow",
                "rolling_windows",
                "slot_schedule",
                "planned_at",
                "cell_balance_active",
                "high_price_force_charge",
                "min_soc",
                "soc_used",
                "soc_raw",
                "cell_soc_cap",
                "cell_soc_reason",
                "demo_cell_balance",
            ):
                if key in demo:
                    attrs[key] = demo[key]
        return attrs


class TouChargeControlSensor(GoodweTouEntity, SensorEntity):
    """The assumed or measured kW-per-percent curve used by the planner."""

    _unrecorded_attributes = frozenset(
        {"charge_kw_by_percent", "discharge_kw_by_percent"}
    )

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "charge_control",
            None,
            "mdi:battery-arrow-up-down",
            domain="sensor",
            object_id="charge_control",
            translation_key="charge_control",
        )

    @property
    def native_value(self) -> str:
        return self.coordinator.charge_control_summary()["source"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return self.coordinator.charge_control_summary()


class TouProfileSensor(GoodweTouEntity, SensorEntity):
    """The measured quarter-hour consumption profile.

    Instead of one flat house load the planner uses the average power per quarter
    hour over the last days: the house load (which the battery covers) plus the
    grid import and export, so the card can draw the real daily "duck curve". The
    state is the house load in kWh per day; the attributes carry the 96-value
    arrays in kW and the daily totals. The profile is built from the recorder's
    5-minute statistics by the coordinator.
    """

    _attr_native_unit_of_measurement = "kWh"
    _attr_state_class = SensorStateClass.MEASUREMENT

    _unrecorded_attributes = frozenset({"load", "import", "export", "temp_bins", "temp_bin_days", "consumers", "planner_profile"})

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "profile",
            None,
            "mdi:chart-bell-curve-cumulative",
            domain="sensor",
            object_id="verbruiksprofiel",
            translation_key="profile",
        )

    @property
    def native_value(self) -> float | None:
        summary = self.coordinator.profile_summary()
        value = summary.get("load_daily_kwh")
        return round(float(value), 2) if value is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        summary = self.coordinator.profile_summary()
        return {
            "load": summary.get("load", []),
            "import": summary.get("import", []),
            "export": summary.get("export", []),
            "temp_bins": summary.get("temp_bins", {}),
            "temp_bin_days": summary.get("temp_bin_days", {}),
            "temp_history_warning": summary.get("temp_history_warning"),
            "bin_c": summary.get("bin_c"),
            "consumers": summary.get("consumers", []),
            "load_daily_kwh": summary.get("load_daily_kwh"),
            "import_daily_kwh": summary.get("import_daily_kwh"),
            "export_daily_kwh": summary.get("export_daily_kwh"),
            "days": summary.get("days"),
            "window_days": summary.get("window_days"),
            "enabled": summary.get("enabled"),
            "load_entity": summary.get("load_entity"),
            "grid_entity": summary.get("grid_entity"),
            "updated": summary.get("updated"),
            "planner_profile": self.coordinator.planner_profile_payload({}),
            # The cards read the language from here when they have no override.
            "language": self.coordinator.language,
        }


class TouTrustSensor(GoodweTouEntity, SensorEntity):
    """Forecast accuracy, either for the chosen source or for one named source.

    The state is a percentage, so the recorder can graph each source over time.
    ``sources`` carries the per-metric scores and ``price_availability`` tells the
    dashboard whether tomorrow's prices have been published yet.
    """

    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _unrecorded_attributes = frozenset({"sources", "price_availability"})

    def __init__(
        self, coordinator: GoodweTouCoordinator, source: str | None = None
    ) -> None:
        self._source = source
        suffix = "" if source is None else f"_{source}"
        super().__init__(
            coordinator,
            f"trust{suffix}",
            None,
            "mdi:target",
            domain="sensor",
            object_id=f"vertrouwen{suffix}",
            translation_key="trust" if source is None else "trust_source",
        )
        if source is not None:
            self._attr_translation_placeholders = {"source": source}

    @property
    def native_value(self) -> float | None:
        trust = self.coordinator.data.get("trust") or {}
        sources = trust.get("sources") or {}
        source = self._source or trust.get("chosen")
        score = sources.get(source) if source else None
        accuracy = (score or {}).get("accuracy")
        return round(float(accuracy), 1) if accuracy is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        trust = self.coordinator.data.get("trust") or {}
        return {
            "chosen": trust.get("chosen"),
            "sources": trust.get("sources") or {},
            "updated": trust.get("updated"),
            "price_availability": self.coordinator.price_availability(),
            # The cards read the language from here when they have no override.
            "language": self.coordinator.language,
        }


class TouRetrySensor(GoodweTouEntity, SensorEntity):
    """How often a write had to be re-sent because the dongle dropped it.

    The older GoodWe Wi-Fi dongle (not the LAN/Wi-Fi v2.0 module) is easily
    overloaded and sometimes does not confirm a write, so the integration sends
    it again. The state is how many re-sends were needed today; ``total`` is the
    running tally since installation and ``last_attempts`` / ``last_time``
    describe the most recent retried write. A healthy dongle leaves this at 0,
    which is what the dashboard's conditional card keys on.
    """

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "retries",
            None,
            "mdi:backup-restore",
            domain="sensor",
            object_id="herpogingen",
            translation_key="retries",
        )

    @property
    def native_value(self) -> int:
        return int(self.coordinator.retry_summary().get("today") or 0)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        summary = self.coordinator.retry_summary()
        return {
            "total": summary.get("total", 0),
            "last_attempts": summary.get("last_attempts"),
            "last_time": summary.get("last_time"),
            # The cards read the language from here when they have no override.
            "language": self.coordinator.language,
        }


class TouPricesSensor(CoordinatorEntity, SensorEntity):
    """The selected feed-in price list, with the full list as a ``prices`` attribute.

    The state is the price of the quarter hour that is running now; ``prices``
    holds every slot for today and tomorrow as ``{time, price}`` records, which is
    the same shape the ENTSO-e/Nordpool sensors use and which the price graph
    draws. The list comes from the Tibber or Jeroen.nl price coordinator,
    depending on the configured price source.
    """

    _attr_has_entity_name = True
    _attr_icon = "mdi:currency-eur"
    _attr_native_unit_of_measurement = "EUR/kWh"
    _attr_state_class = SensorStateClass.MEASUREMENT

    # The full two-day list is large and only needed live by the price card, so it
    # is kept out of the recorder database.
    _unrecorded_attributes = frozenset({"prices", "forecast_prices"})

    def __init__(
        self,
        coordinator: GoodweTouCoordinator,
        prices: TibberPriceCoordinator | JeroenPriceCoordinator,
    ) -> None:
        super().__init__(prices)
        self._attr_unique_id = f"{coordinator.config_entry.entry_id}_tibber_prices"
        self._attr_has_entity_name = True
        self._attr_translation_key = "prices"
        # Pin the entity id so translating the name never moves it.
        self.entity_id = f"sensor.{DEVICE_SLUG}_stroomprijzen"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.config_entry.entry_id)},
            name=DEVICE_NAME,
            manufacturer=MANUFACTURER,
            model=MODEL,
            configuration_url=f"http://{coordinator.client.host}",
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # Start the price list once if setup has not filled it yet. Avoid a
        # second API call when the integration already refreshed the prices.
        if not (self.coordinator.data or {}).get("prices"):
            await self.coordinator.async_request_refresh()

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data or {}
        now = dt.datetime.now(dt.UTC).astimezone()
        return current_price(data.get("prices", []), now)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data or {}
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        by_moment: dict[int, float] = {}
        near: list[dict[str, Any]] = []
        for record in data.get("prices") or []:
            if not isinstance(record, dict):
                continue
            raw_time = record.get("time")
            raw_price = record.get("price")
            try:
                moment = as_local(dt.datetime.fromisoformat(str(raw_time)))
                price = round(float(raw_price), 6)
            except (TypeError, ValueError):
                continue
            by_moment[int(moment.timestamp())] = price
            if moment.date() <= tomorrow:
                near.append({"time": raw_time, "price": price})
        near.sort(key=lambda item: str(item.get("time")))
        # Keep the entity comfortably under Home Assistant's 16 KB attribute
        # limit: today/tomorrow stay as {time, price} records for compatibility,
        # while the 5-day forecast tail is packed as 15-minute price values.
        forecast_days = max(0, int(PLANNER_HORIZON_DAYS) - 1)
        forecast_start = None
        forecast_prices: list[float | None] = []
        if forecast_days:
            start_day = today + dt.timedelta(days=2)
            start = as_local(
                dt.datetime.combine(start_day, dt.time(0, 0))
            ).replace(second=0, microsecond=0)
            forecast_start = start.isoformat()
            slots = forecast_days * 96
            for index in range(slots):
                moment = as_local(
                    dt.datetime.combine(start_day, dt.time(0, 0))
                    + dt.timedelta(minutes=15 * index)
                )
                forecast_prices.append(by_moment.get(int(moment.timestamp())))
        attrs = {
            "prices": near,
            "home": data.get("home"),
            "updated": data.get("updated"),
        }
        if forecast_start is not None and any(
            value is not None for value in forecast_prices
        ):
            attrs["forecast_prices_start"] = forecast_start
            attrs["forecast_interval_minutes"] = 15
            attrs["forecast_prices"] = forecast_prices
        return attrs


class TouBatteryDischargeMeterSensor(GoodweTouEntity, SensorEntity):
    """Tracks battery discharge (today/month/year) from GoodWe daily counter."""

    _attr_native_unit_of_measurement = "kWh"
    _attr_device_class = "energy"
    _attr_state_class = SensorStateClass.TOTAL

    def __init__(self, coordinator: GoodweTouCoordinator) -> None:
        super().__init__(
            coordinator,
            "battery_discharge_meter",
            None,
            "mdi:battery-arrow-down-outline",
            domain="sensor",
            object_id="battery_discharge_meter",
            translation_key="battery_discharge_meter",
        )
        self._attrs: dict[str, Any] = {}

    @property
    def native_value(self):
        # Monthly total (kWh) computed async; fallback to today's value.
        month = self._attrs.get("month_kwh")
        if month is not None:
            return round(float(month), 2)
        val = self.coordinator._float_state("sensor.today_battery_discharge", None)
        return None if val is None else round(float(val), 2)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        val = self.coordinator._float_state("sensor.today_battery_discharge", None)
        attrs = {
            "source_entity": "sensor.today_battery_discharge",
            "today_kwh": None if val is None else round(float(val), 2),
            "note": self.coordinator._t("sensor.battery_discharge_note"),
        }
        attrs.update(self._attrs)
        return attrs

    async def async_update(self) -> None:
        await super().async_update()
        try:
            self._attrs = await self.coordinator.async_battery_discharge_meter()
        except Exception:
            pass
