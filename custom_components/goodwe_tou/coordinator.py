"""Data update coordinator for the Goodwe Time-Of-Use optimiser integration."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import random
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .activity import (
    filter_entries,
    make_entry,
    prune_older_than,
    trim,
    window_changes,
    window_summary,
)
from .calibration import (
    TEST_POINTS,
    calibration_path,
    curve_from_samples,
    curve_value,
    default_curve,
    load_calibration,
    parse_window,
    save_calibration,
)
from .const import (
    CONF_SUPPLIER_NAME,
    DEFAULT_SUPPLIER_NAME,
    BATTERY_COUPLED_SHARED,
    BATTERY_CHEMISTRY_LFP,
    CELL_VOLTAGE_REGISTERS,
    CONF_AUTO_REPLAN,
    CONF_AUTO_WRITE,
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_CHEMISTRY,
    CONF_BATTERY_COST_PER_KWH,
    CONF_BATTERY_COUNT,
    CONF_BATTERY_COUPLED,
    CONF_BATTERY_CHARGE_KW,
    CONF_BATTERY_DISCHARGE_KW,
    CONF_BATTERY_PHASES,
    CONF_CALIBRATION_CAP_PERCENT,
    CONF_CALIBRATION_MODE,
    CONF_CALIBRATION_POWER_ENTITY,
    CONF_CALIBRATION_WINDOW,
    CONF_CAPACITY_KWH,
    CONF_CHARGE_KW,
    CONF_CHARGE_WINDOWS,
    CONF_DISCHARGE_KW,
    CONF_DISCHARGE_WINDOWS,
    CONF_EXPORT_HOURS,
    CONF_EXPORT_MIN_SPREAD,
    CONF_FIXED_PRICE,
    CONF_EXPORT_LIMIT,
    CONF_GRID_LIMIT_KW,
    CONF_HOST,
    CONF_INVERTER_CHARGE_KW,
    CONF_INVERTER_COUNT,
    CONF_INVERTER_DISCHARGE_KW,
    CONF_INVERTER_RATED_KW,
    CONF_INVERTER_SERIAL,
    CONF_INVERTER_TYPE,
    CONF_KW_PER_PERCENT,
    CONF_LANGUAGE,
    CONF_LOAD_ENTITY,
    CONF_LOG_SIZE,
    CONF_MANUAL_WINDOW,
    CONF_MAX_CHARGE_POWER,
    CONF_MIN_CELL_VOLTAGE,
    CONF_END_TIME_INCLUSIVE_FIX,
    CONF_MIN_SOC,
    CONF_POWER_KW,
    CONF_PRICE_ENTITY,
    CONF_EXPORT_PRICE_ENTITY,
    CONF_IMPORT_FEE_PER_KWH,
    CONF_EXPORT_FEE_PER_KWH,
    CONF_SELL_FEE_PER_KWH,
    CONF_SALDERING_END_DATE,
    CONF_PRICING_SWITCHOVER_DATE,
    CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH,
    CONF_ENERGY_TAX_THIS_YEAR_PER_KWH,
    CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH,
    CONF_VAT_PERCENT,
    CONF_NET_EXPORTER,
    CONF_ZONNEPLAN_METHOD,
    CONF_NETWORK_MONTHLY_EUR,
    CONF_SUPPLIER_MONTHLY_EUR,
    CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH,
    CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH,
    CONF_SELL_FEE_NEXT_YEAR_PER_KWH,
    CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR,
    CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR,
    CONF_SYSTEMBEHEER_PER_DAY_EUR,
    CONF_VASTE_LEVERING_PER_MONTH_EUR,
    CONF_VERMINDERING_EB_PER_DAY_EUR,
    CONF_PRICE_SOURCE,
    CONF_PV_ENTITY,
    CONF_PV_FACTOR,
    CONF_PV_POWER_ENTITY,
    CONF_PROFILE_DAYS,
    CONF_PROFILE_ENABLED,
    CONF_PROFILE_GRID_ENTITY,
    CONF_PROFILE_GRID_INVERT,
    CONF_PROFILE_LOAD_ENTITY,
    CONF_PROFILE_TEMP_ENTITY,
    CONF_PROFILE_TEMP_FALLBACK,
    CONF_RTE,
    CONF_SCAN_INTERVAL,
    CONF_SOLCAST_ENTITY,
    CONF_SOC_ENTITY,
    CONF_STANDBY_KW,
    CONF_TARGET_SOC,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_POWER,
    DEFAULT_AUTO_REPLAN,
    DEFAULT_AUTO_WRITE,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DEFAULT_BATTERY_CHEMISTRY,
    DEFAULT_BATTERY_COUPLED,
    DEFAULT_BATTERY_COUNT,
    DEFAULT_BATTERY_CHARGE_KW,
    DEFAULT_BATTERY_DISCHARGE_KW,
    DEFAULT_BATTERY_PHASES,
    DEFAULT_BATTERY_COST_PER_KWH,
    DEFAULT_CALIBRATION_CAP_PERCENT,
    DEFAULT_CALIBRATION_MODE,
    DEFAULT_CALIBRATION_POWER_ENTITY,
    DEFAULT_CALIBRATION_WINDOW,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_CHARGE_KW,
    DEFAULT_CHARGE_WINDOWS,
    DEFAULT_DISCHARGE_KW,
    DEFAULT_DISCHARGE_WINDOWS,
    DEFAULT_EXPORT_HOURS,
    DEFAULT_EXPORT_MIN_SPREAD,
    DEFAULT_FIXED_PRICE,
    DEFAULT_IMPORT_FEE_PER_KWH,
    DEFAULT_EXPORT_FEE_PER_KWH,
    DEFAULT_SELL_FEE_PER_KWH,
    DEFAULT_SUPPLIER_NAME,
    DEFAULT_SALDERING_END_DATE,
    DEFAULT_PRICING_SWITCHOVER_DATE,
    DEFAULT_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH,
    DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH,
    DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH,
    DEFAULT_VAT_PERCENT,
    DEFAULT_NET_EXPORTER,
    DEFAULT_ZONNEPLAN_METHOD,
    DEFAULT_NETWORK_MONTHLY_EUR,
    DEFAULT_SUPPLIER_MONTHLY_EUR,
    DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH,
    DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH,
    DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH,
    DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR,
    DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR,
    DEFAULT_SYSTEMBEHEER_PER_DAY_EUR,
    DEFAULT_VASTE_LEVERING_PER_MONTH_EUR,
    DEFAULT_VERMINDERING_EB_PER_DAY_EUR,
    DEFAULT_EXPORT_LIMIT,
    DEFAULT_GRID_LIMIT_KW,
    DEFAULT_INVERTER_CHARGE_KW,
    DEFAULT_INVERTER_COUNT,
    DEFAULT_INVERTER_DISCHARGE_KW,
    DEFAULT_INVERTER_RATED_KW,
    DEFAULT_INVERTER_SERIAL,
    DEFAULT_INVERTER_TYPE,
    DEFAULT_KW_PER_PERCENT,
    DEFAULT_LANGUAGE,
    DEFAULT_LOAD_ENTITY,
    DEFAULT_LOG_SIZE,
    DEFAULT_MANUAL_WINDOW,
    DEFAULT_MAX_CHARGE_KW,
    DEFAULT_MAX_CELL_SPREAD,
    DEFAULT_MIN_CELL_VOLTAGE,
    DEFAULT_END_TIME_INCLUSIVE_FIX,
    DEFAULT_MIN_SOC,
    DEFAULT_PRICE_ENTITY,
    DEFAULT_PRICE_SOURCE,
    DEFAULT_PV_ENTITY,
    DEFAULT_PV_FACTOR,
    DEFAULT_PV_POWER_ENTITY,
    DEFAULT_PROFILE_DAYS,
    DEFAULT_PROFILE_ENABLED,
    DEFAULT_PROFILE_GRID_ENTITY,
    DEFAULT_PROFILE_GRID_INVERT,
    DEFAULT_PROFILE_LOAD_ENTITY,
    DEFAULT_PROFILE_TEMP_ENTITY,
    DEFAULT_PROFILE_TEMP_FALLBACK,
    DEFAULT_RTE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_ENTITY,
    DEFAULT_SOLCAST_ENTITY,
    DEFAULT_STANDBY_KW,
    DEFAULT_TARGET_SOC,
    DEFAULT_WEATHER_ENTITY,
    DEFAULT_WINDOW_POWER,
    DOMAIN,
    ECO_WORK_MODE,
    EXPORT_ENABLE_REGISTER,
    EXPORT_ENABLED,
    EXPORT_LIMIT_REGISTER,
    CALIBRATION_MODE_ASSUMED,
    GENERAL_WORK_MODE,
    MAX_LOG_SIZE,
    MAX_PROFILE_DAYS,
    MIN_PROFILE_DAYS,
    PRICE_SOURCE_TIBBER,
    PRICE_SOURCE_ENERPRICE,
    WINDOWS,
    WORK_MODE_REGISTER,
)
from .forecast import (
    as_local,
    scores_summary,
    tomorrow_available,
    visible_slots,
)
from .goodwe_udp import (
    GoodweError,
    GoodweProtocolError,
    GoodweRejectedError,
    GoodweUdpClient,
)
from .i18n import resolve_language, translate
from .profile import (
    QUARTERS,
    TEMP_BIN_C,
    average_by_hour,
    average_by_hour_and_temp,
    average_by_quarter,
    average_by_quarter_and_temp,
    covered_days,
    daily_kwh,
    hourly_to_quarters,
    split_grid,
)
from .optimizer import (
    Plan,
    PlanReason,
    build_plan,
    build_slot_match_plan,
    forecast_soc,
    horizon_end,
    plan_registers,
    slots_from_prices,
    windows_cost,
)
from .prices import TIBBER_DOMAIN, TIBBER_SERVICE, tibber_prices
from .registers import (
    TouWindow,
    base_for,
    day_bit,
    days_to_mask,
    decode_window,
    mask_to_days,
    valid_block,
    window_registers,
)

_LOGGER = logging.getLogger(__name__)

_FIRST_BASE = base_for(1)
_REGISTER_COUNT = 4 * len(WINDOWS)
_APPLY_ATTEMPTS = 3
_READ_ATTEMPTS = 3
#: Seconds to wait before re-sending a write the inverter did not confirm. The
#: older GoodWe Wi-Fi dongle is easily overloaded, so hammering it back-to-back
#: only makes things worse; a short pause lets it recover.
_RETRY_DELAY = 2.0
#: Seconds to wait after a verified write so the inverter can store it.
_STORE_DELAY = 30.0
#: Sampling for the one-time battery power test. Short enough to keep a sweep
#: manageable, long enough for the inverter's sluggish output to settle.
_CALIBRATION_POLL_SECONDS = 1.0
_CALIBRATION_SETTLE_SECONDS = 30.0
_CALIBRATION_STABLE_READINGS = 3
_CALIBRATION_CHANGE_KW = 0.1
_CALIBRATION_STABLE_KW = 0.05
#: The delayed re-send of a failed write waits a random time between these bounds
#: (seconds), so several integrations do not hit the dongle in lock-step. Every
#: further re-send waits :data:`_RETRY_STEP` seconds longer than the previous one,
#: backing off gently while never giving up.
_RETRY_MIN = 20.0
_RETRY_MAX = 90.0
#: Seconds added to the wait of every re-send after the first.
_RETRY_STEP = 7.0


def next_retry_delay(previous: float | None = None) -> float:
    """The wait before the next re-send of a failed write.

    The first wait is a random time between :data:`_RETRY_MIN` and
    :data:`_RETRY_MAX` seconds; every further re-send waits :data:`_RETRY_STEP`
    seconds longer than the previous one, so a dongle that stays busy is hit a
    little less often each round.
    """
    if previous is None:
        return random.uniform(_RETRY_MIN, _RETRY_MAX)
    return previous + _RETRY_STEP


def window_to_dict(window: TouWindow) -> dict[str, Any]:
    """Serialise a window for a service response (see ``calculate_cheapest_hours``)."""
    return {
        "start": window.start.strftime("%H:%M"),
        "stop": window.stop.strftime("%H:%M"),
        "power": window.signed_power,
        "days": window.days,
        "mode": window.mode,
        "enabled": window.enabled,
    }


def _as_time(value: Any) -> dt.time:
    """Accept both service strings (``HH:MM``) and entity times."""
    if isinstance(value, dt.datetime):
        return value.time()
    if isinstance(value, dt.time):
        return value
    return dt.time.fromisoformat(str(value)[:5])


def _as_float(value: Any) -> float | None:
    """Coerce a state or attribute to a float, or ``None`` when it is not one."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class TibberPriceCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch the Tibber day-ahead prices for the price card.

    Tibber has no sensor that exposes the full price list, only the current price
    and a few statistics. The ``tibber.get_prices`` service does return every
    quarter-hour price for today and tomorrow, so this small coordinator calls it
    on its own 15-minute schedule. It is deliberately separate from the inverter
    coordinator: the price card must keep working even when the flaky dongle is
    unreachable, and there is no reason to hit the Tibber cloud on every poll.
    """

    def __init__(self, hass: HomeAssistant, home: str = "") -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_prices",
            update_interval=dt.timedelta(minutes=15),
        )
        self.home = home
        self.data = {"prices": [], "home": None, "updated": None}

    @property
    def service_available(self) -> bool:
        """Whether the Tibber integration is loaded and offers its price service."""
        return self.hass.services.has_service(TIBBER_DOMAIN, TIBBER_SERVICE)

    async def _async_update_data(self) -> dict[str, Any]:
        if not self.service_available:
            # No Tibber: keep whatever we have (usually nothing) without errors.
            return self.data
        now = dt.datetime.now(dt.UTC).astimezone()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end = start + dt.timedelta(days=2)
        try:
            response = await self.hass.services.async_call(
                TIBBER_DOMAIN,
                TIBBER_SERVICE,
                {"start": start.isoformat(), "end": end.isoformat()},
                blocking=True,
                return_response=True,
            )
        except Exception:  # pragma: no cover - cloud hiccups must not break setup
            _LOGGER.warning("Could not fetch the Tibber prices", exc_info=True)
            return self.data
        records, home = tibber_prices(response, self.home)
        if not records:
            _LOGGER.debug("Tibber returned no usable prices")
            return self.data
        return {"prices": records, "home": home, "updated": now.isoformat()}


class GoodweTouCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Owns the inverter state, plan and the editable planner conditions."""

    #: The number entities show cents and percent; the options store fractions.
    SETTING_SCALE: dict[str, float] = {
        CONF_EXPORT_MIN_SPREAD: 0.01,
        CONF_BATTERY_COST_PER_KWH: 0.01,
        CONF_RTE: 0.01,
        CONF_MAX_CHARGE_POWER: 1.0,
        CONF_KW_PER_PERCENT: 1.0,
        CONF_CALIBRATION_CAP_PERCENT: 1.0,
        CONF_GRID_LIMIT_KW: 1.0,
        CONF_INVERTER_COUNT: 1.0,
        CONF_INVERTER_CHARGE_KW: 1.0,
        CONF_INVERTER_DISCHARGE_KW: 1.0,
        CONF_BATTERY_COUNT: 1.0,
        CONF_BATTERY_CAPACITY_KWH: 1.0,
        CONF_BATTERY_CHARGE_KW: 1.0,
        CONF_BATTERY_DISCHARGE_KW: 1.0,
        CONF_BATTERY_PHASES: 1.0,
        CONF_PROFILE_DAYS: 1.0,
        CONF_IMPORT_FEE_PER_KWH: 1.0,
        CONF_EXPORT_FEE_PER_KWH: 1.0,
        CONF_SELL_FEE_PER_KWH: 1.0,
        CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH: 1.0,
        CONF_ENERGY_TAX_THIS_YEAR_PER_KWH: 1.0,
        CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH: 1.0,
        CONF_VAT_PERCENT: 1.0,
        CONF_NETWORK_MONTHLY_EUR: 1.0,
        CONF_SUPPLIER_MONTHLY_EUR: 1.0,
        CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH: 1.0,
        CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH: 1.0,
        CONF_SELL_FEE_NEXT_YEAR_PER_KWH: 1.0,
        CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR: 1.0,
        CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR: 1.0,
        CONF_SYSTEMBEHEER_PER_DAY_EUR: 1.0,
        CONF_VASTE_LEVERING_PER_MONTH_EUR: 1.0,
        CONF_VERMINDERING_EB_PER_DAY_EUR: 1.0,
    }
    #: Defaults used by Revert settings, in the units stored in the options.
    SETTING_DEFAULTS: dict[str, float | str] = {
        CONF_EXPORT_MIN_SPREAD: DEFAULT_EXPORT_MIN_SPREAD,
        CONF_BATTERY_COST_PER_KWH: DEFAULT_BATTERY_COST_PER_KWH,
        CONF_RTE: DEFAULT_RTE,
        CONF_MAX_CHARGE_POWER: DEFAULT_MAX_CHARGE_KW,
        CONF_KW_PER_PERCENT: DEFAULT_KW_PER_PERCENT,
        CONF_CALIBRATION_CAP_PERCENT: DEFAULT_CALIBRATION_CAP_PERCENT,
        CONF_GRID_LIMIT_KW: DEFAULT_GRID_LIMIT_KW,
        CONF_INVERTER_COUNT: DEFAULT_INVERTER_COUNT,
        CONF_INVERTER_CHARGE_KW: DEFAULT_INVERTER_CHARGE_KW,
        CONF_INVERTER_DISCHARGE_KW: DEFAULT_INVERTER_DISCHARGE_KW,
        CONF_BATTERY_COUNT: DEFAULT_BATTERY_COUNT,
        CONF_BATTERY_CAPACITY_KWH: DEFAULT_BATTERY_CAPACITY_KWH,
        CONF_BATTERY_CHARGE_KW: DEFAULT_BATTERY_CHARGE_KW,
        CONF_BATTERY_DISCHARGE_KW: DEFAULT_BATTERY_DISCHARGE_KW,
        CONF_BATTERY_CHEMISTRY: DEFAULT_BATTERY_CHEMISTRY,
        CONF_BATTERY_COUPLED: DEFAULT_BATTERY_COUPLED,
        CONF_BATTERY_PHASES: DEFAULT_BATTERY_PHASES,
        CONF_IMPORT_FEE_PER_KWH: DEFAULT_IMPORT_FEE_PER_KWH,
        CONF_EXPORT_FEE_PER_KWH: DEFAULT_EXPORT_FEE_PER_KWH,
        CONF_SELL_FEE_PER_KWH: DEFAULT_SELL_FEE_PER_KWH,
        CONF_SALDERING_END_DATE: DEFAULT_SALDERING_END_DATE,
        CONF_PRICING_SWITCHOVER_DATE: DEFAULT_PRICING_SWITCHOVER_DATE,
        CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH: DEFAULT_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH,
        CONF_ENERGY_TAX_THIS_YEAR_PER_KWH: DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH,
        CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH: DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH,
        CONF_VAT_PERCENT: DEFAULT_VAT_PERCENT,
        CONF_NET_EXPORTER: DEFAULT_NET_EXPORTER,
        CONF_NETWORK_MONTHLY_EUR: DEFAULT_NETWORK_MONTHLY_EUR,
        CONF_SUPPLIER_MONTHLY_EUR: DEFAULT_SUPPLIER_MONTHLY_EUR,
        CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH: DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH,
        CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH: DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH,
        CONF_SELL_FEE_NEXT_YEAR_PER_KWH: DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH,
        CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR: DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR,
        CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR: DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR,
        CONF_SYSTEMBEHEER_PER_DAY_EUR: DEFAULT_SYSTEMBEHEER_PER_DAY_EUR,
        CONF_VASTE_LEVERING_PER_MONTH_EUR: DEFAULT_VASTE_LEVERING_PER_MONTH_EUR,
        CONF_VERMINDERING_EB_PER_DAY_EUR: DEFAULT_VERMINDERING_EB_PER_DAY_EUR,
        CONF_PROFILE_DAYS: DEFAULT_PROFILE_DAYS,
    }

    """Reads and writes the four Time-of-Use windows of the inverter."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, client: GoodweUdpClient
    ) -> None:
        interval = int(entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=entry,
            update_interval=dt.timedelta(seconds=interval) if interval else None,
        )
        self.client = client
        self._io_lock = asyncio.Lock()
        self.data = {
            "windows": {},
            "work_mode": None,
            "export_enabled": None,
            "export_limit": None,
            "min_cell_voltage": None,
            "max_cell_voltage": None,
            "cell_spread": None,
            "activity": [],
            "plan": None,
            "learned": None,
            "profile": None,
            "trust": {"sources": {}, "chosen": None, "updated": None},
            "baseline": None,
            "retries": {"total": 0, "today": 0, "last_attempts": None, "last_time": None},
        }
        #: Edited planner conditions, in option units, until Apply writes them.
        self._settings: dict[str, float] = {}
        #: How often a write had to be re-sent because the flaky dongle did not
        #: confirm it (see :meth:`retry_summary`). Persisted so the tally survives
        #: a restart; ``today`` is reset when the calendar day changes.
        self._retries: dict[str, Any] = {
            "total": 0,
            "today": 0,
            "date": None,
            "last_attempts": None,
            "last_time": None,
        }
        self._retries_store: Store = Store(
            hass, 1, f"{DOMAIN}_retries_{entry.entry_id}"
        )
        self._activity: list[dict[str, Any]] = []
        self._activity_store: Store = Store(
            hass, 1, f"{DOMAIN}_activity_{entry.entry_id}"
        )
        #: The reasoning behind the last computed plan (for the status card).
        self._plan: dict[str, Any] | None = None
        self._plan_store: Store = Store(hass, 1, f"{DOMAIN}_plan_{entry.entry_id}")
        #: 15-min slot schedule for rolling execution.
        self._slot_schedule: list[dict[str, Any]] = []
        #: The measured quarter-hour consumption profile (load + import + export),
        #: built from the recorder's 5-minute statistics. It replaces the flat
        #: standby the planner used to assume, so the plan follows the real daily
        #: rhythm (the "duck curve"). Persisted so the planner keeps working
        #: right after a restart.
        self._profile: dict[str, Any] | None = None
        self._profile_store: Store = Store(
            hass, 1, f"{DOMAIN}_profile_{entry.entry_id}"
        )
        self._profile_consumers: list[str] = []
        #: Forecast outside temperature per day (iso date -> °C), for temp-binned
        #: profile selection during planning.
        self._forecast_day_temps: dict[str, float] = {}
        #: Forecast predictions and the trust scores derived from them. Only the
        #: derived records are stored; the raw states stay in the recorder.
        self._trust_records: list[dict[str, Any]] = []
        self._trust: dict[str, Any] = {
            "sources": {},
            "chosen": None,
            "updated": None,
        }
        self._trust_store: Store = Store(
            hass, 1, f"{DOMAIN}_trust_{entry.entry_id}"
        )
        self._training_store: Store = Store(
            hass, 1, f"{DOMAIN}_training_{entry.entry_id}"
        )
        self._training: list[dict[str, Any]] = []
        self._training_tomorrow_sig: str | None = None
        #: Whether the quarter-hour re-check may write a new plan by itself.
        self.auto_replan_enabled: bool = bool(
            entry.options.get(CONF_AUTO_REPLAN, DEFAULT_AUTO_REPLAN)
        )
        #: Planner manual mode: "auto" | "permanent" | "until_tomorrow"
        self.planner_manual_mode: str = "auto"
        self.planner_manual_resume_at: str | None = None
        #: Per-instance write block, driven by the restored block_write switch.
        self.write_blocked: bool = False
        #: Charge control. An assumed curve is used until a measured file for
        #: this inverter type + serial is available (or the test is run).
        configured = {**entry.data, **entry.options}
        inverter_type = str(configured.get(CONF_INVERTER_TYPE) or "")
        serial = str(configured.get(CONF_INVERTER_SERIAL) or entry.data[CONF_HOST])
        self.calibration_mode = str(
            configured.get(CONF_CALIBRATION_MODE) or CALIBRATION_MODE_ASSUMED
        )
        self.calibration_path = calibration_path(hass.config.path(), inverter_type, serial)
        self.calibration_source: str = "assumed"
        self.calibration_measured_at: str | None = None
        self.calibration_response_seconds: float | None = None
        self.charge_curve = default_curve(
            self._option(CONF_KW_PER_PERCENT, DEFAULT_KW_PER_PERCENT),
            int(self._option(CONF_CALIBRATION_CAP_PERCENT, DEFAULT_CALIBRATION_CAP_PERCENT)),
        )
        self.discharge_curve = list(self.charge_curve)
        #: Optional Tibber price coordinator backing the price sensor.
        self.price_coordinator: TibberPriceCoordinator | None = None
        #: Writes that failed and are waiting to be re-sent (see
        #: :meth:`_schedule_write_retry`), keyed by the kind of write so a newer
        #: write of the same kind replaces the pending retry.
        self._pending_writes: dict[str, dict[str, Any]] = {}

    # -- language ----------------------------------------------------------

    @property
    def language(self) -> str:
        """The language the integration speaks (``nl`` or ``en``).

        Chosen at installation (stored in the entry's data) and changeable in the
        options; the options win when set.
        """
        value = self.config_entry.options.get(
            CONF_LANGUAGE
        ) or self.config_entry.data.get(CONF_LANGUAGE)
        return resolve_language(value or DEFAULT_LANGUAGE)

    def _t(self, key: str, **params: Any) -> str:
        """Translate ``key`` into the configured language."""
        return translate(self.language, key, **params)

    # -- activity log ------------------------------------------------------

    async def async_load_activity(self) -> None:
        """Load the persisted activity log (if any) into memory."""
        try:
            stored = await self._activity_store.async_load()
        except Exception:  # pragma: no cover - corrupt/unreadable store
            _LOGGER.warning("Could not load the activity log", exc_info=True)
            return
        if isinstance(stored, list):
            self._activity = [entry for entry in stored if isinstance(entry, dict)]
            prune_older_than(self._activity, 28)
            trim(self._activity, self._log_size())
        self._publish(self.data)

    def seed_plan_from_inverter(self) -> None:
        """On cold start, show current inverter windows as today's plan."""
        if (self._plan or {}).get("windows"):
            return
        wins = list((self.data or {}).get("windows", {}).values())
        if not wins:
            return
        if not isinstance(self._plan, dict):
            self._plan = {}
        self._plan["windows"] = [window_to_dict(w) for w in wins]
        self._plan["summary"] = "Loaded from inverter on startup"
        self._plan["planned_at"] = dt.datetime.now(dt.UTC).astimezone().isoformat(timespec="seconds")
        self._plan_store.async_delay_save(lambda: dict(self._plan), 2.0)
        self._publish(self.data)

    async def async_load_plan(self) -> None:
        """Load the persisted plan reasoning (if any) into memory."""
        try:
            stored = await self._plan_store.async_load()
        except Exception:  # pragma: no cover - corrupt/unreadable store
            _LOGGER.warning("Could not load the plan reasoning", exc_info=True)
            return
        if not isinstance(stored, dict):
            # Fresh install: auto-recalc ON by default.
            self.auto_replan_enabled = True
            self.planner_manual_mode = "auto"
            return
        if isinstance(stored, dict):
            self._plan = stored
            ss = stored.get("slot_schedule")
            self._slot_schedule = list(ss) if isinstance(ss, list) else []
            mode = str(stored.get("planner_manual_mode") or "auto")
            if mode in ("auto", "permanent", "until_tomorrow", "keep_today", "keep_tomorrow"):
                self.planner_manual_mode = mode
            self.planner_manual_resume_at = stored.get("planner_manual_resume_at")
            if "auto_replan_enabled" in stored:
                self.auto_replan_enabled = bool(stored.get("auto_replan_enabled"))
            else:
                # Old plan store had no explicit flag; default to enabled.
                self.auto_replan_enabled = True
                if self.planner_manual_mode != "auto":
                    self.planner_manual_mode = "auto"
                    self.planner_manual_resume_at = None
            # manual modes always disable auto replan
            if self.planner_manual_mode != "auto":
                self.auto_replan_enabled = False
            if "write_blocked" in stored:
                self.write_blocked = bool(stored.get("write_blocked"))
            try:
                now = dt.datetime.now(dt.UTC).astimezone()
                wins = self._windows_from_staged(stored.get("windows") or [])
                tw = (stored.get("tomorrow") or {}).get("windows") or []
                wins.extend(self._windows_from_staged(tw))
                self._plan["rolling_windows"] = [window_to_dict(w) for w in self._rolling_windows_for_inverter(wins, now)]
            except Exception:
                pass
        self._publish(self.data)

    async def async_load_retries(self) -> None:
        """Load the persisted retry counter (if any) into memory."""
        try:
            stored = await self._retries_store.async_load()
        except Exception:  # pragma: no cover - corrupt/unreadable store
            _LOGGER.warning("Could not load the retry counter", exc_info=True)
            return
        if isinstance(stored, dict):
            for key in self._retries:
                if key in stored:
                    self._retries[key] = stored[key]
        self._publish(self.data)

    def retry_summary(self) -> dict[str, Any]:
        """How often a write had to be re-sent, plus the last retried write.

        ``total`` is the running tally since installation, ``today`` the part of
        it that happened today (reset at midnight), and ``last_attempts`` /
        ``last_time`` describe the most recent write that needed a re-send. The
        retry sensor and the log card show this only while it is non-zero, so a
        healthy dongle stays quiet.
        """
        summary = dict(self._retries)
        today = dt.datetime.now(dt.UTC).astimezone().date().isoformat()
        if summary.get("date") != today:
            summary["today"] = 0
        return summary

    def _count_retries(self, attempts: int | None) -> None:
        """Add a write's extra attempts to the retry tally and persist it."""
        if not attempts or attempts < 2:
            return
        extra = attempts - 1
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date().isoformat()
        if self._retries.get("date") != today:
            self._retries["date"] = today
            self._retries["today"] = 0
        self._retries["total"] = int(self._retries.get("total") or 0) + extra
        self._retries["today"] = int(self._retries.get("today") or 0) + extra
        self._retries["last_attempts"] = attempts
        self._retries["last_time"] = now.isoformat(timespec="seconds")
        self._retries_store.async_delay_save(lambda: dict(self._retries), 2.0)

    def _schedule_save(self) -> None:
        self._activity_store.async_delay_save(lambda: list(self._activity), 2.0)
        self.hass.async_add_executor_job(self._mirror_activity_files)

    def _activity_log_dir(self):
        from pathlib import Path
        return Path(self.hass.config.path("goodwe_tou", "logs"))

    def _mirror_activity_files(self) -> None:
        """Mirror activity log to per-day JSON files (activity-YYYY-MM-DD.json)."""
        from pathlib import Path
        import json
        try:
            base = self._activity_log_dir()
            base.mkdir(parents=True, exist_ok=True)
            by_day: dict[str, list[dict]] = {}
            for e in list(self._activity):
                ts = str(e.get('time') or '')
                day = ts[:10]
                if len(day) != 10:
                    continue
                by_day.setdefault(day, []).append(e)
            for day, entries in by_day.items():
                p = base / f"activity-{day}.json"
                tmp = p.with_suffix('.tmp')
                tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding='utf-8')
                tmp.replace(p)
        except Exception:
            _LOGGER.debug("Could not mirror activity logs", exc_info=True)

    def log_files_summary(self) -> dict[str, Any]:
        """List per-day log files with sizes and disk usage."""
        from pathlib import Path
        import shutil
        base = self._activity_log_dir()
        files = []
        total = 0
        if base.exists():
            for p in sorted(base.glob('activity-*.json')):
                try:
                    st = p.stat()
                    size = int(st.st_size)
                except OSError:
                    continue
                total += size
                files.append({'name': p.name, 'day': p.stem.replace('activity-',''), 'size_bytes': size, 'size_mb': round(size/1048576, 3)})
        usage = shutil.disk_usage(self.hass.config.path())
        free_pct = round((usage.free / usage.total) * 100, 1) if usage.total else None
        # size per retention option (how much would be deleted)
        import datetime as dtmod
        now = dtmod.datetime.now().astimezone().date()
        days_map = {'last_week': 7, 'last_month': 31, 'last_quarter': 92, 'last_year': 366}
        delete_kb = {}
        for keep, keep_days in days_map.items():
            cutoff = now - dtmod.timedelta(days=keep_days)
            delete_kb[keep] = round(sum(f['size_bytes'] for f in files if f.get('day','9999') < cutoff.isoformat())/1024, 1)
        return {
            'files': files,
            'total_bytes': total,
            'total_mb': round(total/1048576, 3),
            'total_kb': round(total/1024, 1),
            'disk_total_bytes': usage.total,
            'disk_free_bytes': usage.free,
            'disk_free_pct': free_pct,
            'disk_used_pct': round((usage.used / usage.total) * 100, 1) if usage.total else None,
            'delete_mb': {k: round(v/1024, 3) for k, v in delete_kb.items()},
            'delete_kb': delete_kb,
        }

    def cleanup_activity_logs(self, keep: str = 'last_month') -> dict[str, Any]:
        """Delete per-day log files outside retention window."""
        from pathlib import Path
        import datetime as dtmod
        base = self._activity_log_dir()
        now = dtmod.datetime.now().astimezone().date()
        days_map = {'last_week': 7, 'last_month': 31, 'last_quarter': 92, 'last_year': 366}
        keep_days = days_map.get(keep, 31)
        cutoff = now - dtmod.timedelta(days=keep_days)
        deleted = []
        kept = []
        if base.exists():
            for p in sorted(base.glob('activity-*.json')):
                day_s = p.stem.replace('activity-','')
                try:
                    d = dtmod.date.fromisoformat(day_s)
                except ValueError:
                    continue
                if d < cutoff:
                    try:
                        size = p.stat().st_size
                        p.unlink()
                        deleted.append({'name': p.name, 'size_bytes': int(size)})
                    except OSError:
                        pass
                else:
                    kept.append(p.name)
        # also prune in-memory/store to match
        cutoff_iso = cutoff.isoformat()
        self._activity = [e for e in self._activity if str(e.get('time',''))[:10] >= cutoff_iso]
        self._schedule_save()
        return {'deleted': deleted, 'deleted_count': len(deleted), 'deleted_mb': round(sum(x.get('size_bytes',0) for x in deleted)/1048576, 3), 'kept_count': len(kept), 'keep': keep, 'cutoff': cutoff_iso}

    def _record(
        self,
        action: str,
        *,
        changes: Sequence[Mapping[str, Any]] | None = None,
        windows: Sequence[Mapping[str, Any]] | None = None,
        result: str = "ok",
        error: str | None = None,
        reason: str | None = None,
        attempts: int | None = None,
        retry: int = 0,
        notes: Sequence[str] | None = None,
    ) -> None:
        """Append one entry to the log and persist it."""
        self._activity.insert(
            0,
            make_entry(
                action,
                changes=changes,
                windows=windows,
                result=result,
                error=error,
                reason=reason,
                attempts=attempts,
                retry=retry,
                notes=notes,
            ),
        )
        prune_older_than(self._activity, 28)
        trim(self._activity, self._log_size())
        self._schedule_save()
        self._publish(self.data)

    def log_user_reason(self, reason: str, *, action: str = "user_override", result: str = "ok") -> None:
        """Record a user/UI reason in the activity log."""
        clean = (reason or "").strip()
        if clean:
            self._record(action, reason=clean, result=result)

    def activity(
        self,
        *,
        window: int | None = None,
        result: str | None = None,
        limit: int | None = None,
        day: str | None = None,
        start: str | None = None,
        end: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return the activity log, newest first, optionally filtered.

        When day/start/end is given, entries are loaded from per-day log files
        (config/goodwe_tou/logs/activity-YYYY-MM-DD.json) so older history can be
        viewed without keeping everything in memory.
        """
        entries = list(self._activity)
        if day or start or end:
            entries = self._activity_from_files(day=day, start=start, end=end)
        return filter_entries(entries, window=window, result=result, limit=limit)

    def _activity_from_files(self, *, day: str | None = None, start: str | None = None, end: str | None = None) -> list[dict[str, Any]]:
        from pathlib import Path
        import json
        base = self._activity_log_dir()
        if not base.exists():
            return list(self._activity)
        start_day = (day or start or "")[:10]
        end_day = (day or end or start_day)[:10]
        if not start_day:
            return list(self._activity)
        out: list[dict[str, Any]] = []
        for p in sorted(base.glob('activity-*.json'), reverse=True):
            d = p.stem.replace('activity-', '')
            if d < start_day or d > end_day:
                continue
            try:
                data = json.loads(p.read_text(encoding='utf-8'))
            except Exception:
                continue
            if isinstance(data, list):
                out.extend([e for e in data if isinstance(e, dict)])
        # merge with in-memory entries for same range (in case file not mirrored yet)
        seen = set()
        merged: list[dict[str, Any]] = []
        for e in out + list(self._activity):
            ts = str(e.get('time') or '')
            d = ts[:10]
            if d < start_day or d > end_day:
                continue
            key = (ts, str(e.get('action')), str(e.get('reason')), str(e.get('result')))
            if key in seen:
                continue
            seen.add(key)
            merged.append(e)
        merged.sort(key=lambda e: str(e.get('time') or ''), reverse=True)
        return merged

    def _weather_now(self) -> tuple[float | None, float | None, float]:
        """(outdoor temp, feels-like temp, °C below 15.5) from the weather entity."""
        entity = str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY))
        state = self._state(entity)
        if state is None:
            return (None, None, 0.0)
        attributes = state.attributes
        temp = _as_float(attributes.get("temperature"))
        if temp is not None and str(attributes.get("temperature_unit", "°C")).upper().startswith("F"):
            temp = (temp - 32.0) * 5.0 / 9.0
        humidity = _as_float(attributes.get("humidity"))
        wind = _as_float(attributes.get("wind_speed"))
        if wind is not None and str(attributes.get("wind_speed_unit", "km/h")).lower().startswith("m"):
            wind = wind * 3.6
        feels = temp
        if temp is not None and humidity is not None and wind is not None:
            try:
                import math
                hum = min(100.0, max(1.0, float(humidity)))
                wind_ms = max(0.0, float(wind) / 3.6)
                vapour = (hum / 100.0) * 6.105 * math.exp(17.27 * temp / (237.7 + temp))
                feels = temp + 0.33 * vapour - 0.70 * wind_ms - 4.00
            except Exception:
                feels = temp
        below = 0.0 if feels is None else max(0.0, 15.5 - feels)
        return (temp, feels, below)

    def effective_standby_kw(self) -> float:
        """Configured house standby load in kW (profile handles real load)."""
        return max(0.0, float(self._option(CONF_STANDBY_KW, DEFAULT_STANDBY_KW)))

    def _standby_setting(self, overrides: Mapping[str, Any]) -> float:
        override = overrides.get(CONF_STANDBY_KW)
        if override is not None:
            return max(0.0, float(override))
        return self.effective_standby_kw()

    def _sun_rise_set(self, now: dt.datetime) -> tuple[dt.datetime | None, dt.datetime | None]:
        st = self._state("sun.sun")
        if st is None:
            return None, None
        a = st.attributes or {}
        def _p(v):
            if not v:
                return None
            try:
                d = dt.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
                return d.astimezone(now.tzinfo) if d.tzinfo else d.replace(tzinfo=now.tzinfo)
            except Exception:
                return None
        # next_rising/next_setting are next events; derive today's best-effort.
        rising = _p(a.get("next_rising"))
        setting = _p(a.get("next_setting"))
        return rising, setting

    def _live_load_kw(self) -> float | None:
        for eid in ("sensor.house_consumption", "sensor.goodwe_house_consumption"):
            v = self._float_state(eid, None)
            if v is None:
                continue
            kw = float(v) / 1000.0 if float(v) > 50 else float(v)
            if kw > 0:
                return kw
        return None

    def _pv_forecast_remaining(self) -> float | None:
        """The PV forecast that is still ahead for today, in kWh (or ``None``)."""
        entity = str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY))
        state = self._state(entity)
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        return _as_float(state.state)

    def _pv_reliability_factor_sync(self, now: dt.datetime) -> float:
        """Reliability factor for PV forecast based on last 10 days (actual/forecast).

        Weighted average: drop min and max ratio outliers when enough samples.
        Fallback 0.5 (conservative) when no reliable data.
        """
        cache = getattr(self, "_cache", None)
        if cache is None:
            cache = {}
            self._cache = cache
        pv_cache = cache.setdefault("pv_reliability", {})
        day_key = now.date().isoformat()
        if pv_cache.get("day") == day_key and "factor" in pv_cache:
            return float(pv_cache["factor"])
        factor = 0.85
        ratios: list[float] = []
        try:
            from homeassistant.components.recorder import statistics as recorder_stats
            start = dt.datetime.combine(now.date() - dt.timedelta(days=11), dt.time.min, tzinfo=now.tzinfo)
            end = dt.datetime.combine(now.date(), dt.time.min, tzinfo=now.tzinfo)
            actual_id = "sensor.total_pv_generation"
            forecast_id = "sensor.energy_production_today"
            actual = recorder_stats.statistics_during_period(self.hass, start, end, {actual_id}, "day", None, {"change"})
            fc = recorder_stats.statistics_during_period(self.hass, start, end, {forecast_id}, "day", None, {"max", "mean", "state"})
            actual_rows = (actual or {}).get(actual_id, [])
            fc_rows = (fc or {}).get(forecast_id, [])

            def _day_of(row):
                ts = row.get("start")
                if isinstance(ts, (int, float)):
                    d = dt.datetime.fromtimestamp(ts, tz=dt.UTC).astimezone(now.tzinfo)
                elif isinstance(ts, dt.datetime):
                    d = ts.astimezone(now.tzinfo) if ts.tzinfo else ts.replace(tzinfo=now.tzinfo)
                else:
                    d = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                    d = d.astimezone(now.tzinfo) if d.tzinfo else d.replace(tzinfo=now.tzinfo)
                return d.date().isoformat()

            actual_by_day: dict[str, float] = {}
            for r in actual_rows:
                v = r.get("change")
                if v is None:
                    v = r.get("sum")
                if v is None:
                    continue
                try:
                    actual_by_day[_day_of(r)] = max(0.0, float(v))
                except Exception:
                    continue
            fc_by_day: dict[str, float] = {}
            for r in fc_rows:
                v = r.get("max")
                if v is None:
                    v = r.get("mean")
                if v is None:
                    v = r.get("state")
                if v is None:
                    continue
                try:
                    fc_by_day[_day_of(r)] = max(0.0, float(v))
                except Exception:
                    continue
            for day, fc_val in list(fc_by_day.items())[-10:]:
                act = actual_by_day.get(day)
                if act is None or fc_val < 0.5:
                    continue
                ratios.append(max(0.0, min(2.0, act / fc_val)))
            ratios = ratios[-10:]
            if len(ratios) >= 4:
                rs = sorted(ratios)
                trimmed = rs[1:-1]  # drop worst and most exaggerated
                factor = sum(trimmed) / len(trimmed) if trimmed else sum(rs) / len(rs)
            elif ratios:
                factor = sum(ratios) / len(ratios)
            factor = max(0.3, min(1.2, float(factor)))
        except Exception as err:
            _LOGGER.debug("PV reliability factor unavailable, using 0.85: %s", err)
            factor = 0.85
        pv_cache["day"] = day_key
        pv_cache["factor"] = factor
        pv_cache["ratios_count"] = len(ratios)
        pv_cache["ratios"] = ratios[-10:]
        _LOGGER.info("PV reliability: factor=%.3f ratios=%s used=%s", factor, [round(r,3) for r in ratios[-10:]], len(ratios))
        return float(factor)

    async def _pv_reliability_factor(self, now: dt.datetime) -> float:
        return await self.hass.async_add_executor_job(self._pv_reliability_factor_sync, now)

    def _pv_irradiance_ratio_sync(self, now: dt.datetime, entity_id: str) -> float | None:
        """Real-time PV adjustment from a lux/illuminance sensor.

        Scales remaining-today PV forecast by actual/expected lux.
        Returns None when no adjustment should be applied.
        """
        st = self._state(entity_id)
        if st is None or st.state in ("unknown", "unavailable"):
            return None
        try:
            lux = float(st.state)
        except (TypeError, ValueError):
            return None
        if lux < 0:
            return None
        dh_s, dh_e = {1:(8,17),2:(8,18),3:(7,19),4:(7,20),5:(6,21),6:(5,22),7:(6,22),8:(6,21),9:(7,20),10:(8,19),11:(8,17),12:(8,17)}.get(now.month, (7, 20))
        hour = now.hour + now.minute / 60.0
        import math
        x = (hour - dh_s) / max(0.1, (dh_e - dh_s))
        weight = max(0.05, math.sin(math.pi * x))
        cache = getattr(self, "_cache", None)
        if cache is None:
            cache = {}
            self._cache = cache
        ir = cache.setdefault("pv_irradiance", {})
        ref = float(ir.get("ref_lux", 0.0) or 0.0)
        # Learn clear-ish reference from bright midday observations.
        if 11 <= now.hour <= 14 and lux > ref:
            ref = lux
            ir["ref_lux"] = ref
            ir["ref_day"] = now.date().isoformat()
        if ref < 1000:
            ref = 15000.0  # conservative default until learned
        expected = ref * weight
        if hour < dh_s or hour > dh_e:
            return 0.0 if lux < 100 else None
        if expected < 500:
            return None
        ratio = max(0.2, min(1.2, lux / expected))
        _LOGGER.info("PV lux: lux=%.0f expected=%.0f ratio=%.3f ref=%.0f", lux, expected, ratio, ref)
        return ratio

    def _pv_forecast_slots(self, now: dt.datetime, slot_minutes: int = 15) -> dict[dt.datetime, float]:
        """Per-15-min PV forecast (kWh per slot) from hourly forecast attributes.

        Supports Solcast detailedHourly (pv_estimate/pv_estimation per hour) and
        forecast_solar-style wh_hours/watts. Hour values are split into 4 equal
        15-minute segments.
        """
        out: dict[dt.datetime, float] = {}
        slot_hours = slot_minutes / 60.0

        def add_hour(start: dt.datetime, kwh_for_hour: float) -> None:
            # Divide hour into 4x15min.
            per = max(0.0, float(kwh_for_hour)) / (60 / slot_minutes)
            for i in range(int(60 / slot_minutes)):
                t = (start + dt.timedelta(minutes=i * slot_minutes)).replace(second=0, microsecond=0)
                out[t] = out.get(t, 0.0) + per

        def parse_dt(value: Any) -> dt.datetime | None:
            if isinstance(value, dt.datetime):
                return value.astimezone() if value.tzinfo else value.replace(tzinfo=now.tzinfo)
            if isinstance(value, str):
                try:
                    d = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
                    return d.astimezone() if d.tzinfo else d.replace(tzinfo=now.tzinfo)
                except Exception:
                    return None
            return None

        # Solcast detailedHourly
        solcast_entity = str(self._option(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY) or "")
        st = self._state(solcast_entity) if solcast_entity else None
        if st is not None:
            hourly = (st.attributes or {}).get("detailedHourly")
            if isinstance(hourly, (list, tuple)):
                for item in hourly:
                    if not isinstance(item, Mapping):
                        continue
                    start = parse_dt(item.get("period_start") or item.get("start") or item.get("time"))
                    if start is None:
                        continue
                    val = _as_float(item.get("pv_estimate", item.get("pv_estimation", item.get("forecast"))))
                    if val is None:
                        continue
                    add_hour(start, val)

        # Forecast.Solar wh_hours / watts
        pv_entity = str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY) or "")
        st = self._state(pv_entity) if pv_entity else None
        attrs = (st.attributes or {}) if st else {}
        for key in ("wh_hours", "watt_hours", "wh_period"):
            data = attrs.get(key)
            if isinstance(data, dict):
                for k, v in data.items():
                    start = parse_dt(k)
                    val = _as_float(v)
                    if start is None or val is None:
                        continue
                    # wh/watt-hours per period; assume hour unless key spacing differs
                    add_hour(start, val / 1000.0)
        watts = attrs.get("watts")
        if isinstance(watts, dict):
            items = []
            for k, v in watts.items():
                start = parse_dt(k)
                val = _as_float(v)
                if start is not None and val is not None:
                    items.append((start, val))
            items.sort()
            for i, (start, val) in enumerate(items):
                if i + 1 < len(items):
                    delta_h = max(0.25, (items[i + 1][0] - start).total_seconds() / 3600.0)
                else:
                    delta_h = 1.0
                kwh = val * delta_h / 1000.0
                # split into 15-min segments across the interval
                segments = max(1, int(round(delta_h * 60 / slot_minutes)))
                per = kwh / segments
                for j in range(segments):
                    t = (start + dt.timedelta(minutes=j * slot_minutes)).replace(second=0, microsecond=0)
                    out[t] = out.get(t, 0.0) + per
        if out:
            return out

        # Fallback: distribute daily forecast totals over daylight hours, then 4x15min.
        # Uses today's remaining and tomorrow total when available.
        import math
        def _daylight(day: dt.date) -> tuple[int, int]:
            # Rough NL/BE daylight window by month; avoids adding PV after sunset.
            m = day.month
            table = {1:(8,17),2:(8,18),3:(7,19),4:(7,20),5:(6,21),6:(5,22),7:(6,22),8:(6,21),9:(7,20),10:(8,19),11:(8,17),12:(8,17)}
            return table.get(m, (7,20))

        def dist(day: dt.date, total_kwh: float, start_h: int | None = None, end_h: int | None = None) -> None:
            dh_s, dh_e = _daylight(day)
            sh = dh_s if start_h is None else max(start_h, dh_s)
            eh = dh_e if end_h is None else min(end_h, dh_e)
            hours = list(range(sh, eh))
            if not hours or total_kwh <= 0:
                return
            weights = []
            for h in hours:
                x = (h + 0.5 - sh) / max(1, (eh - sh))
                w = math.sin(math.pi * x)
                weights.append(max(0.0, w))
            s = sum(weights) or 1.0
            for h, w in zip(hours, weights):
                add_hour(dt.datetime.combine(day, dt.time(hour=h), tzinfo=now.tzinfo), total_kwh * w / s)

        today = now.date()
        rem = self._pv_forecast_remaining()
        if rem is not None and rem > 0:
            dist(today, rem, start_h=max(0, now.hour))
        else:
            today_total = _as_float((self._state("sensor.energy_production_today") or type("S", (), {"state": ""})()).state)
            if today_total and today_total > 0:
                dist(today, today_total)
        tomorrow_total = _as_float((self._state("sensor.energy_production_tomorrow") or type("S", (), {"state": ""})()).state)
        if tomorrow_total and tomorrow_total > 0:
            dist(today + dt.timedelta(days=1), tomorrow_total)
        return out

    def _profile_enabled(self) -> bool:
        """Whether the planner should use the measured profile as house load."""
        return bool(self._option(CONF_PROFILE_ENABLED, DEFAULT_PROFILE_ENABLED))

    def _profile_days(self) -> int:
        """How many days of history the profile averages over. 0 = unlimited."""
        value = int(self._option(CONF_PROFILE_DAYS, DEFAULT_PROFILE_DAYS))
        value = max(MIN_PROFILE_DAYS, min(MAX_PROFILE_DAYS, value))
        return 3650 if value == 0 else value

    def _profile_load_entity(self) -> str:
        return str(self._option(CONF_PROFILE_LOAD_ENTITY, DEFAULT_PROFILE_LOAD_ENTITY))

    def _profile_grid_entity(self) -> str:
        return str(self._option(CONF_PROFILE_GRID_ENTITY, DEFAULT_PROFILE_GRID_ENTITY))

    def _profile_grid_invert(self) -> bool:
        return bool(self._option(CONF_PROFILE_GRID_INVERT, DEFAULT_PROFILE_GRID_INVERT))

    def _profile_temp_entities(self) -> list[str]:
        """Temperature entities for profile binning (weather or sensor)."""
        entities: list[str] = []
        for key, default in (
            (CONF_PROFILE_TEMP_ENTITY, DEFAULT_PROFILE_TEMP_ENTITY),
            (CONF_PROFILE_TEMP_FALLBACK, DEFAULT_PROFILE_TEMP_FALLBACK),
            (CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY),
        ):
            value = str(self._option(key, default) or "").strip()
            if value and value not in entities:
                entities.append(value)
        return entities

    def _profile_default_temp(self) -> float | None:
        """Current outdoor temperature for profile selection fallback."""
        temp, _, _ = self._weather_now()
        if temp is not None:
            return temp
        for entity_id in self._profile_temp_entities():
            state = self._state(entity_id)
            if state is None:
                continue
            value = _as_float(state.state)
            if value is None:
                value = _as_float(state.attributes.get("temperature"))
            if value is not None:
                return value
        return None

    def _profile_day_temps(self) -> dict[str, float]:
        """Forecast mean outdoor temperature per day for profile selection."""
        temps = dict(self._forecast_day_temps)
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date().isoformat()
        if today not in temps:
            current = self._profile_default_temp()
            if current is not None:
                temps[today] = current
        return temps

    def _load_profile_sequence(self) -> list[float] | dict[str, Any] | None:
        """The house-load profile for the planner.

        Returns a temp-aware dict when temperature bins are available, else the
        flat 96-slot list, else ``None`` to fall back to standby.
        """
        if not self._profile_enabled():
            return None
        profile = self._profile or {}
        load = profile.get("load")
        if not isinstance(load, list) or len(load) != QUARTERS:
            return None
        flat = [float(value) for value in load]
        temp_bins = profile.get("temp_bins")
        if isinstance(temp_bins, dict) and temp_bins:
            return {
                "flat": flat,
                "temp_bins": temp_bins,
                "day_temps": self._profile_day_temps(),
                "bin_c": float(profile.get("bin_c", TEMP_BIN_C)),
                "default_temp_c": self._profile_default_temp(),
            }
        return flat

    async def async_load_profile(self) -> None:
        """Load the persisted profile (if any) into memory."""
        try:
            stored = await self._profile_store.async_load()
        except Exception:  # pragma: no cover - corrupt/unreadable store
            _LOGGER.warning("Could not load the consumption profile", exc_info=True)
            return
        if isinstance(stored, dict):
            self._profile = stored
        self._publish(self.data)

    @staticmethod
    def _profile_points(rows: Any) -> list[tuple[dt.datetime, float]]:
        """Turn recorder statistics rows into ``(local moment, mean)`` points."""
        points: list[tuple[dt.datetime, float]] = []
        for row in rows or []:
            start = row.get("start")
            mean = row.get("mean")
            if start is None or mean is None:
                continue
            if isinstance(start, dt.datetime):
                moment = start if start.tzinfo else start.replace(tzinfo=dt.UTC)
                moment = moment.astimezone()
            else:
                sv = float(start)
                if sv > 1_000_000_000_000:
                    sv = sv / 1000.0
                moment = dt.datetime.fromtimestamp(sv, dt.UTC).astimezone()
            points.append((moment, float(mean)))
        return points

    def _weather_temp_history(
        self, entity_id: str, start: dt.datetime, end: dt.datetime
    ) -> list[tuple[dt.datetime, float]]:
        """Read weather entity temperature attribute from recorder history."""
        try:
            from homeassistant.components.recorder.history import (
                state_changes_during_period,
            )
        except Exception:  # pragma: no cover
            return []
        try:
            states = state_changes_during_period(
                self.hass, start, end, entity_id, no_attributes=False
            ).get(entity_id.lower(), [])
        except Exception:
            return []
        points: list[tuple[dt.datetime, float]] = []
        for state in states:
            temp = _as_float(state.attributes.get("temperature"))
            if temp is None or not -30.0 <= temp <= 55.0:
                continue
            when = state.last_changed
            if when is None:
                continue
            if when.tzinfo is None:
                when = when.replace(tzinfo=dt.UTC)
            points.append((when.astimezone(), float(temp)))
        return points

    def _collect_profile(self, temp_cands: list[tuple[str, float]] | None = None) -> dict[str, Any] | None:
        """Build the profile from recorder statistics (executor)."""
        if not self._profile_enabled():
            return None
        load_entity = self._profile_load_entity()
        grid_entity = self._profile_grid_entity()
        days = self._profile_days()
        try:
            from homeassistant.components.recorder import statistics as recorder_stats
        except Exception:  # pragma: no cover
            return None
        now = dt.datetime.now(dt.UTC).astimezone()
        start = now - dt.timedelta(days=days)
        try:
            result = recorder_stats.statistics_during_period(
                self.hass,
                start,
                now,
                statistic_ids={load_entity, grid_entity},
                period="5minute",
                units=None,
                types={"mean"},
            )
        except Exception:
            _LOGGER.debug("Could not read statistics for the profile", exc_info=True)
            return None

        load_points = self._profile_points(result.get(load_entity))
        grid_points = self._profile_points(result.get(grid_entity))
        if not load_points and not grid_points:
            return None

        def _kw(values: list[float]) -> list[float]:
            return [round(value / 1000.0, 4) for value in values]

        load_kw = [max(0.0, value) for value in _kw(average_by_quarter(load_points))]
        imports, exports = split_grid(
            grid_points, invert=self._profile_grid_invert()
        )
        import_kw = _kw(average_by_quarter(imports))
        export_kw = _kw(average_by_quarter(exports))

        # Extend history with daily stats when 5-minute data is short.
        # Synthesize quarter-hour points using the known 5-min shape scaled by
        # each day's daily mean, so temp binning can use full history.
        have_5m_days = {p[0].date() for p in load_points}
        if len(have_5m_days) < days:
            try:
                daily_res = recorder_stats.statistics_during_period(
                    self.hass, start, now, statistic_ids={load_entity, grid_entity},
                    period="day", units=None, types={"mean"},
                )
            except Exception:
                daily_res = {}
            shape = load_kw[:] if any(load_kw) else [1.0] * 96
            shape_avg = sum(shape) / len(shape) if shape else 1.0
            shape_ratios = [(v / shape_avg) if shape_avg > 0 else 1.0 for v in shape]
            for row in daily_res.get(load_entity, []) or []:
                ds = row.get("start")
                dm = row.get("mean")
                if ds is None or dm is None:
                    continue
                day = dt.datetime.fromtimestamp(float(ds), dt.UTC).astimezone().date()
                if day in have_5m_days:
                    continue
                base_w = max(0.0, float(dm))
                for qi in range(96):
                    moment = dt.datetime.combine(day, dt.time(0, 0), tzinfo=now.tzinfo) + dt.timedelta(minutes=15 * qi)
                    load_points.append((moment, base_w * shape_ratios[qi]))
            # grid daily synthesis (for import/export split approximation not possible from mean; skip)
            if len({p[0].date() for p in load_points}) > len(have_5m_days):
                load_kw = [max(0.0, value) for value in _kw(average_by_quarter(load_points))]


        # Temperature-binned profiles: merge temp sources by priority per day.
        temp_bins: dict[str, list[float]] = {}
        temp_bin_days: dict[str, int] = {}
        temp_bin_dates: dict[str, list[str]] = {}
        day_temps_merged: dict[dt.date, float] = {}
        for entity_id in reversed(self._profile_temp_entities()):
            # reversed so higher-priority overwrites
            if not entity_id:
                continue
            temp_points: list[tuple[dt.datetime, float]] = []
            try:
                t_result = recorder_stats.statistics_during_period(
                    self.hass,
                    start,
                    now,
                    statistic_ids={entity_id},
                    period="5minute",
                    units=None,
                    types={"mean"},
                )
                temp_points = self._profile_points(t_result.get(entity_id))
            except Exception:
                temp_points = []
            if not temp_points and entity_id.startswith("weather."):
                temp_points = self._weather_temp_history(entity_id, start, now)
            # Drop sensor spikes: keep plausible outdoor range and reject outliers.
            temp_points = [
                (m, v) for m, v in temp_points if v is not None and -30.0 <= v <= 55.0
            ]
            if len(temp_points) >= 4:
                vals = sorted(v for _, v in temp_points)
                med = vals[len(vals) // 2]
                temp_points = [(m, v) for m, v in temp_points if abs(v - med) <= 15.0]
            if not temp_points:
                continue
            # merge per day
            day_sums: dict[dt.date, float] = {}
            day_counts: dict[dt.date, int] = {}
            for moment, val in temp_points:
                d = moment.date()
                day_sums[d] = day_sums.get(d, 0.0) + val
                day_counts[d] = day_counts.get(d, 0) + 1
            for d, s in day_sums.items():
                c = day_counts.get(d, 0)
                if c:
                    day_temps_merged[d] = s / c
        temp_history_warning = None
        # Fallback: if meteo/weather history is sparse, find a temp sensor with
        # long-term statistics whose current value matches meteo.
        _LOGGER.warning("Profile temp fallback check: merged=%s days=%s min=%s", len(day_temps_merged), days, min(days,14))
        if len(day_temps_merged) < min(days, 14):
            meteo_now = self._profile_default_temp()
            best_eid = None
            best_days = len(day_temps_merged)
            skip_words = ("inverter", "battery", "radiator", "dewpoint", "module", "internal", "cpu", "gpu", "disk")
            def _try_temp_eid(eid: str, cur: float | None, *, known_stat: bool = False) -> None:
                nonlocal best_days, best_eid, day_temps_merged
                low = eid.lower()
                if any(w in low for w in skip_words):
                    return
                if cur is not None and meteo_now is not None and abs(cur - meteo_now) > 6.0:
                    return
                hourly_only = False
                try:
                    t_res = recorder_stats.statistics_during_period(
                        self.hass, start, now, statistic_ids={eid}, period="day", units=None, types={"mean"}
                    )
                    stat_days = len(t_res.get(eid, []))
                except Exception as err:
                    _LOGGER.warning("Profile temp fallback day-count failed %s: %s", eid, err)
                    stat_days = 0
                if stat_days <= best_days or known_stat:
                    # Imported hourly-only stats may have no daily rollup.
                    try:
                        t_res_h = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids={eid}, period="hour", units=None, types={"mean"}
                        )
                        rows_h = t_res_h.get(eid, [])
                        sample_start = rows_h[0].get("start") if rows_h else None
                        def _ts_day(v):
                            if isinstance(v, dt.datetime):
                                vv = v if v.tzinfo else v.replace(tzinfo=dt.UTC)
                                return vv.date()
                            v = float(v)
                            if v > 1_000_000_000_000:
                                v = v / 1000.0
                            return dt.datetime.fromtimestamp(v, dt.UTC).date()
                        stat_days_h = len({_ts_day(r["start"]) for r in rows_h if r.get("start")})
                        _LOGGER.warning("Profile temp fallback hour-res %s keys=%s rows=%s stat_days=%s sample=%s", eid, list(t_res_h.keys())[:3], len(rows_h), stat_days_h, sample_start)
                        if stat_days_h > stat_days:
                            stat_days = stat_days_h
                            hourly_only = True
                    except Exception as err:
                        _LOGGER.warning("Profile temp fallback hour-count failed %s: %s", eid, err)
                if stat_days <= best_days and not (known_stat and stat_days > 0):
                    return
                _LOGGER.warning("Profile temp fallback fetch %s hourly_only=%s stat_days=%s", eid, hourly_only, stat_days)
                tp = []
                if not hourly_only:
                    try:
                        t_result2 = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids={eid}, period="5minute", units=None, types={"mean"}
                        )
                        tp = self._profile_points(t_result2.get(eid))
                    except Exception as err:
                        _LOGGER.warning("Profile temp fallback 5m-pts failed %s: %s", eid, err)
                        tp = []
                if not tp:
                    try:
                        t_result2 = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids={eid}, period="hour", units=None, types={"mean"}
                        )
                        tp = self._profile_points(t_result2.get(eid))
                    except Exception as err:
                        _LOGGER.warning("Profile temp fallback hour-pts failed %s: %s", eid, err)
                        tp = []
                _LOGGER.warning("Profile temp fallback points %s tp=%s", eid, len(tp))
                if not tp:
                    return
                tp = [(m, v) for m, v in tp if v is not None and -30.0 <= v <= 55.0]
                if not tp:
                    return
                day_sums2: dict[dt.date, float] = {}
                day_counts2: dict[dt.date, int] = {}
                for m, v in tp:
                    d = m.date()
                    day_sums2[d] = day_sums2.get(d, 0.0) + v
                    day_counts2[d] = day_counts2.get(d, 0) + 1
                merged2 = {d: day_sums2[d] / day_counts2[d] for d in day_sums2 if day_counts2.get(d)}
                _LOGGER.warning("Profile temp fallback candidate %s: stat_days=%s merged=%s", eid, stat_days, len(merged2))
                if len(merged2) > best_days:
                    best_days = len(merged2)
                    best_eid = eid
                    day_temps_merged = merged2

            for eid, cur in (temp_cands or []):
                _try_temp_eid(eid, cur)
            # Statistic-only/outdoor sensors imported from another HA (no state entity).
            for eid in ("sensor.bresser_7in1_33868_temperature", "sensor.buitentemperatuur", "sensor.buiten_temperature_avg", "sensor.outside_temperature_avg", "sensor.openweathermap_temperature"):
                if any(e == eid for e, _ in (temp_cands or [])):
                    continue
                _try_temp_eid(eid, None, known_stat=True)
            if best_eid:
                temp_history_warning = f"used_fallback_temp:{best_eid}"
        if not day_temps_merged:
            temp_history_warning = "no_historic_temperature_data"
        elif len(day_temps_merged) < min(days, 7):
            temp_history_warning = temp_history_warning or f"sparse_temp_history:{len(day_temps_merged)}d"

        if day_temps_merged:
            # build synthetic temp points as day means for binning
            merged_points = [
                (dt.datetime.combine(d, dt.time(12, 0), tzinfo=now.tzinfo), t)
                for d, t in day_temps_merged.items()
            ]
            raw_bins, raw_bin_days, raw_bin_dates = average_by_quarter_and_temp(load_points, merged_points)
            temp_bins = {
                k: [round(max(0.0, v) / 1000.0, 4) for v in vals]
                for k, vals in raw_bins.items()
            }
            temp_bin_days = {str(k): int(v) for k, v in raw_bin_days.items()}
            temp_bin_dates = {str(k): list(v) for k, v in raw_bin_dates.items()}

        # Per-temp, per-meter, per-hour table (kW). 15-min = hourly / 1 (same kW).
        hourly_table: dict[str, dict[str, Any]] = {}
        temp_points_for_table = [
            (dt.datetime.combine(d, dt.time(12, 0), tzinfo=now.tzinfo), t)
            for d, t in day_temps_merged.items()
        ] if day_temps_merged else []
        consumers_meta = list(getattr(self, "_profile_consumers", []) or [])
        if temp_points_for_table and consumers_meta:
            # Build total house hourly per temp from load_points (W -> kW)
            total_hourly_by_temp: dict[str, list[float]] = {}
            raw_total = average_by_hour_and_temp(load_points, temp_points_for_table)
            for k, vals in raw_total.items():
                total_hourly_by_temp[k] = [round(max(0.0, v) / 1000.0, 4) for v in vals]

            # Query meters in batches
            meter_hourly_by_temp: dict[str, dict[str, list[float]]] = {k: {} for k in total_hourly_by_temp}
            batch_size = 30
            for i in range(0, len(consumers_meta), batch_size):
                batch = consumers_meta[i:i + batch_size]
                energy_ids = {m["entity_id"] for m in batch if m.get("kind") == "energy"}
                power_ids = {m["entity_id"] for m in batch if m.get("kind") == "power"}
                try:
                    if energy_ids:
                        e_res = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids=energy_ids,
                            period="hour", units=None, types={"change"},
                        )
                    else:
                        e_res = {}
                except Exception:
                    e_res = {}
                try:
                    if power_ids:
                        p_res = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids=power_ids,
                            period="hour", units=None, types={"mean"},
                        )
                    else:
                        p_res = {}
                except Exception:
                    p_res = {}
                for m in batch:
                    eid = m["entity_id"]
                    pts: list[tuple[dt.datetime, float]] = []
                    if eid in energy_ids:
                        for row in e_res.get(eid) or []:
                            st = row.get("start"); ch = row.get("change")
                            if st is None or ch is None: continue
                            moment = dt.datetime.fromtimestamp(float(st), dt.UTC).astimezone()
                            pts.append((moment, max(0.0, float(ch)) * 1000.0))  # kWh/h = kW, store as W for helper
                    else:
                        pts = self._profile_points(p_res.get(eid))
                        pts = [(mm, max(0.0, vv)) for mm, vv in pts]
                    if not pts:
                        continue
                    raw = average_by_hour_and_temp(pts, temp_points_for_table)
                    for temp_k, vals in raw.items():
                        kw_vals = [round(max(0.0, v) / 1000.0, 4) for v in vals]
                        meter_hourly_by_temp.setdefault(temp_k, {})[eid] = kw_vals

            for temp_k, total_vals in total_hourly_by_temp.items():
                meters = meter_hourly_by_temp.get(temp_k, {})
                untracked = []
                for h in range(24):
                    tracked = sum(meters[eid][h] for eid in meters if h < len(meters[eid]))
                    untracked.append(round(max(0.0, total_vals[h] - tracked), 4))
                hourly_table[temp_k] = {
                    "total": total_vals,
                    "meters": meters,
                    "untracked": untracked,
                }

        data: dict[str, Any] = {
            "load": load_kw,
            "import": import_kw,
            "export": export_kw,
            "load_daily_kwh": daily_kwh(load_kw),
            "import_daily_kwh": daily_kwh(import_kw),
            "export_daily_kwh": daily_kwh(export_kw),
            "days": covered_days(load_points or grid_points),
            "window_days": days,
            "load_entity": load_entity,
            "grid_entity": grid_entity,
            "grid_invert": self._profile_grid_invert(),
            "updated": now.isoformat(timespec="seconds"),
            "bin_c": float(TEMP_BIN_C),
            "consumers": [m["entity_id"] if isinstance(m, dict) else m for m in consumers_meta],
        }
        if temp_bins:
            data["temp_bins"] = temp_bins
        if temp_bin_days:
            data["temp_bin_days"] = temp_bin_days
        if temp_bin_dates:
            data["temp_bin_dates"] = temp_bin_dates
        if temp_history_warning:
            data["temp_history_warning"] = temp_history_warning
        if hourly_table:
            data["hourly_table"] = hourly_table
        return data

    def _profile_consumer_entities(self) -> list[dict[str, str]]:
        """Energy sensors that look like consumers (no battery/pv/grid totals)."""
        skip = (
            "battery", "pv", "solar", "grid", "import", "export", "production",
            "meter_total_energy", "envoy", "inverter", "accu", "total_load",
            "today_load", "goodwe_tou", "forecast", "tariff",
        )
        consumers: list[dict[str, str]] = []
        for state in self.hass.states.async_all("sensor"):
            attrs = state.attributes
            if attrs.get("device_class") != "energy":
                continue
            if state.state in ("unknown", "unavailable"):
                continue
            eid = state.entity_id.lower()
            if any(s in eid for s in skip):
                continue
            unit = str(attrs.get("unit_of_measurement") or "").lower()
            kind = "power" if unit in ("w", "kw") else "energy"
            consumers.append({"entity_id": state.entity_id, "kind": kind, "unit": unit})
        return sorted(consumers, key=lambda x: x["entity_id"])

    async def async_refresh_profile(self) -> dict[str, Any] | None:
        """Rebuild the profile from the recorder and publish it."""
        self._profile_consumers = self._profile_consumer_entities()
        temp_cands: list[tuple[str, float]] = []
        for st in self.hass.states.async_all("sensor"):
            if st.attributes.get("device_class") != "temperature":
                continue
            unit = str(st.attributes.get("unit_of_measurement") or "")
            if unit not in ("°C", "°F", "C"):
                continue
            try:
                temp_cands.append((st.entity_id, float(st.state)))
            except (TypeError, ValueError):
                pass
        try:
            profile = await self.hass.async_add_executor_job(self._collect_profile, temp_cands)
        except Exception:  # pragma: no cover - executor/DB hiccups
            _LOGGER.warning("Could not build the consumption profile", exc_info=True)
            return self._profile
        if profile is not None:
            # Add BMS/SOC snapshot and recent switch moments for historical record.
            now = dt.datetime.now().astimezone()
            soc_entity = str(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY) or DEFAULT_SOC_ENTITY)
            bms_soc = self._float_state(soc_entity, None)
            if bms_soc is None:
                bms_soc = self._float_state('sensor.battery_state_of_charge', None)
            profile['bms_soc'] = bms_soc
            profile['bms_soc_entity'] = soc_entity
            profile['bms_soc_time'] = now.isoformat(timespec='seconds')
            # Battery cell temps (BMS)
            profile['battery_min_cell_temperature'] = self._float_state('sensor.battery_min_cell_temperature', None)
            profile['battery_max_cell_temperature'] = self._float_state('sensor.battery_max_cell_temperature', None)
            profile['battery_temperature'] = self._float_state('sensor.battery_temperature', None)
            profile['battery_min_cell_voltage'] = self._float_state('sensor.battery_min_cell_voltage', None)
            profile['battery_max_cell_voltage'] = self._float_state('sensor.battery_max_cell_voltage', None)
            # keep last N daily samples (max profile_days, default 1000)
            daily = list((self._profile or {}).get('daily_soc') or [])
            day_key = now.date().isoformat()
            entry = {
                'date': day_key, 'time': now.isoformat(timespec='seconds'),
                'soc': bms_soc,
                'bms_soc': bms_soc,
                'battery_min_cell_temperature': profile['battery_min_cell_temperature'],
                'battery_max_cell_temperature': profile['battery_max_cell_temperature'],
                'battery_temperature': profile['battery_temperature'],
                'battery_min_cell_voltage': profile['battery_min_cell_voltage'],
                'battery_max_cell_voltage': profile['battery_max_cell_voltage'],
            }
            daily = [x for x in daily if x.get('date') != day_key] + [entry]
            max_days = int(self._option(CONF_PROFILE_DAYS, DEFAULT_PROFILE_DAYS) or 0)
            max_days = 1000 if max_days <= 0 else min(max_days, 3650)
            profile['daily_soc'] = daily[-max_days:]
            # switch moments from yesterday/today (mode/eco/charge/discharge/standby)
            switches = []
            for e in list(self._activity)[-500:]:
                act = str(e.get('action') or '')
                if act in ('mode','auto_eco','manual_charge','manual_discharge','set_cheapest_hours','apply_tomorrow_plan','planner_status'):
                    switches.append({'time': e.get('time'), 'action': act, 'reason': e.get('reason'), 'result': e.get('result')})
            profile['switch_moments'] = switches[-200:]
            self._profile = profile
            self._profile_store.async_delay_save(lambda: dict(profile), 2.0)
        self._publish(self.data)
        return self._profile


    async def _async_record_status(self, data: dict[str, Any]) -> None:
        from pathlib import Path
        from .invoice import append_status_row
        now = dt.datetime.now().astimezone()
        # only record on 15-minute slots
        slot_minute = (now.minute // 15) * 15
        slot = now.replace(minute=slot_minute, second=0, microsecond=0)
        last = getattr(self, '_last_status_slot', None)
        if last == slot:
            return
        # derive status from active window / work mode
        windows = data.get('windows', {}) or {}
        work_mode = data.get('work_mode')
        soc = self._float_state(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY), None)
        if soc is None:
            soc = self._float_state('sensor.goodwe_battery_soc', 0.0)
        batt = self._float_state('sensor.goodwe_battery_power', 0.0)
        grid = self._float_state('sensor.p1_meter_active_power', 0.0)
        pv = self._float_state('sensor.goodwe_pv_power', 0.0)
        load = self._float_state('sensor.goodwe_house_consumption', 0.0)
        # find active window
        active = None
        active_name = ''
        now_min = now.hour*60+now.minute
        for n, w in (windows.items() if isinstance(windows, dict) else []):
            try:
                st = w.start.hour*60 + w.start.minute
                en = w.stop.hour*60 + w.stop.minute
                if st <= now_min < en and getattr(w,'enabled',True):
                    active = w; active_name = str(n); break
            except Exception:
                continue
        raw_mode = ''
        win_pct = ''
        status = 'eco'
        if active is not None:
            raw_mode = str(getattr(active,'mode','') or '')
            power = getattr(active,'power', None)
            if power is None:
                power = getattr(active,'percent', None)
            try:
                win_pct = int(power) if power is not None else ''
            except Exception:
                win_pct = ''
            m = raw_mode.lower()
            pct = abs(int(win_pct)) if win_pct != '' else 100
            if m in ('charge', 'eco_charge', 'extra_charge', 'protective_charge'):
                # pause is emulated as very low charge percent
                status = 'pause' if pct <= 2 else 'charge'
            elif m in ('discharge',):
                status = 'discharge'
            elif m in ('eco', 'self_use', 'normal', 'general'):
                status = 'eco'
            else:
                # fallback from sign
                if isinstance(win_pct, int) and win_pct < 0:
                    status = 'pause' if abs(win_pct) <= 2 else 'charge'
                elif isinstance(win_pct, int) and win_pct > 0:
                    status = 'discharge'
                else:
                    status = 'eco'
        else:
            status = 'eco'
        row = {
            'status': status,
            'work_mode': '' if work_mode is None else str(work_mode),
            'soc_pct': f"{float(soc):.1f}",
            'battery_power_w': f"{float(batt):.0f}",
            'grid_power_w': f"{float(grid):.0f}",
            'pv_power_w': f"{float(pv):.0f}",
            'load_power_w': f"{float(load):.0f}",
            'active_window': active_name,
            'window_power_pct': win_pct,
            'raw_mode': raw_mode,
        }
        www = Path(self.hass.config.path('www'))
        supplier = str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or '')
        await self.hass.async_add_executor_job(append_status_row, www, supplier, row, slot)
        self._last_status_slot = slot

    async def _async_save_plan_history(self, plan: Any, overrides: Mapping[str, Any] | None = None) -> None:
        from pathlib import Path
        from .invoice import append_plan_history
        overrides = overrides or {}
        try:
            slots = self._price_slots_for(overrides)
        except Exception:
            slots = []
        if not slots:
            return
        def _mode_for(t: dt.datetime, windows: list[dict[str, Any]]) -> tuple[str, str]:
            for w in windows or []:
                try:
                    sh, sm = [int(x) for x in str(w.get('start','00:00'))[:5].split(':')]
                    eh, em = [int(x) for x in str(w.get('stop','00:00'))[:5].split(':')]
                    start = sh*60+sm; end = eh*60+em
                    cur = t.hour*60+t.minute
                    if start <= cur < end:
                        mode = str(w.get('mode','off'))
                        return mode, str(w.get('window',''))
                except Exception:
                    continue
            return 'eco', ''
        windows = [w.__dict__ if hasattr(w,'__dict__') else w for w in (getattr(plan,'windows',None) or [])]
        tom = getattr(plan,'tomorrow',None)
        tom_windows = []
        if isinstance(tom, dict):
            tom_windows = [w.__dict__ if hasattr(w,'__dict__') else w for w in (tom.get('windows') or [])]
        elif tom is not None:
            tom_windows = [w.__dict__ if hasattr(w,'__dict__') else w for w in (getattr(tom,'windows',None) or [])]
        reasons = getattr(plan,'reasons',[]) or []
        reason_text = ' | '.join(str(r.get('text','')) for r in reasons if isinstance(r, dict) and r.get('text'))[:500]
        rows = []
        now_local = dt.datetime.now().astimezone()
        today = now_local.date()
        tomorrow = today + dt.timedelta(days=1)
        for s in slots:
            when = s.time
            if not isinstance(when, dt.datetime):
                continue
            local = when.astimezone() if when.tzinfo else when
            if local.date() not in (today, tomorrow):
                continue
            ws = windows if local.date() == today else tom_windows
            mode, win = _mode_for(local, ws)
            rows.append({
                'tijd': local.isoformat(timespec='minutes'),
                'import_eur_kwh': f"{float(getattr(s,'price',0) or 0):.5f}",
                'export_eur_kwh': f"{float(getattr(s,'export_price',getattr(s,'price',0)) or 0):.5f}",
                'planned_mode': mode,
                'window': win,
                'reason': reason_text if mode != 'eco' else '',
            })
        if not rows:
            return
        www = Path(self.hass.config.path('www'))
        supplier = str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or '')
        await self.hass.async_add_executor_job(append_plan_history, www, supplier, rows, now_local)

    def prerequisites(self) -> dict[str, Any]:
        checks = []
        def add(name, ok, detail, required=True, tested=''):
            checks.append({"name": name, "ok": bool(ok), "detail": detail, "required": required, "tested": tested})
        try:
            # GoodWe inverter sensors
            soc = self._state(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY))
            add("GoodWe inverter integration (HACS: mletenay/goodwe)", soc is not None, f"SOC entity: {self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY)}", True, "tested with GoodWe integration")
            batt_candidates = ['sensor.goodwe_battery_power', 'sensor.battery_power']
            batt_found = next((e for e in batt_candidates if self._state(e) is not None), None)
            add("Battery power sensor", batt_found is not None, batt_found or " / ".join(batt_candidates), True, "")
            pv = self._state(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY))
            add("PV/solar entity", pv is not None, str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY)), True, "")

            # P1 meter
            from .const import CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY
            p1 = self._state(self._option(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY))
            add("P1 meter / grid power entity", p1 is not None, str(self._option(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY)), True, "tested with DSMR/P1 meter")
            # price source
            src = self._option(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE)
            price = self._state(self._option(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY))
            tibber = self.hass.services.has_service('tibber','get_prices')
            if src == 'tibber':
                add("Tibber integration (get_prices service)", tibber, "service tibber.get_prices", True, "tested with Tibber integration")
            else:
                add("Price entity (ENTSO-e/Nordpool style)", price is not None, str(self._option(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY)), True, "tested with ENTSO-e/Nordpool price entities")
            # weather
            weather = self._state(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY))
            add("Weather entity", weather is not None, str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY)), False, "")
            # recorder
            rec = 'recorder' in self.hass.config.components
            add("Recorder (HA built-in)", rec, "required for history/statistics", True, "HA built-in")
            # solar forecast
            solcast = self._state(self._option(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY))
            add("Solar forecast entity (Solcast/Forecast.Solar)", solcast is not None, str(self._option(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY)), False, "optional")
        except Exception as err:
            add("Prerequisite check error", False, str(err), False, "")
        try:
            import json as _json
            from pathlib import Path as _Path
            ver = str((_json.loads((_Path(__file__).parent / "manifest.json").read_text(encoding="utf-8")) or {}).get("version") or "unknown")
        except Exception:
            ver = "unknown"
        return {"checks": checks, "integration_version": ver, "min_soc": int(self._option(CONF_MIN_SOC, DEFAULT_MIN_SOC)), "target_soc": int(self._option(CONF_TARGET_SOC, DEFAULT_TARGET_SOC))}

    async def async_get_prerequisites(self) -> dict[str, Any]:
        return self.prerequisites()

    async def async_battery_discharge_meter(self) -> dict[str, Any]:
        """Monthly/yearly battery discharge from GoodWe daily counter."""
        entity = "sensor.today_battery_discharge"
        now = dt.datetime.now().astimezone()
        start_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        start_year = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)

        def _sum(start: dt.datetime) -> float | None:
            try:
                from homeassistant.components.recorder import statistics as recorder_stats
            except Exception:
                return None
            start_utc = start.astimezone(dt.UTC)
            end_utc = now.astimezone(dt.UTC)
            result = recorder_stats.statistics_during_period(
                self.hass, start_utc, end_utc, {entity}, "day", None, {"change"}
            )
            rows = result.get(entity, []) or []
            total = 0.0
            found = False
            for row in rows:
                val = row.get("change")
                if val is None:
                    continue
                found = True
                total += float(val)
            return total if found else None

        month = await self.hass.async_add_executor_job(_sum, start_month)
        year = await self.hass.async_add_executor_job(_sum, start_year)
        return {
            "source_entity": entity,
            "month_kwh": None if month is None else round(month, 3),
            "year_kwh": None if year is None else round(year, 3),
            "month_start": start_month.date().isoformat(),
            "year_start": start_year.date().isoformat(),
        }

    async def async_get_plan_history(self, month: str | None = None) -> dict[str, Any]:
        from pathlib import Path
        from .invoice import load_plan_history, list_plan_history_months
        www = Path(self.hass.config.path('www'))
        supplier = str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or '')
        months = await self.hass.async_add_executor_job(list_plan_history_months, www, supplier)
        if not month:
            month = dt.datetime.now().strftime('%Y-%m')
        rows = await self.hass.async_add_executor_job(load_plan_history, www, supplier, month)
        return {"month": month, "months": months, "rows": rows, "supplier": supplier}

    async def async_get_invoice(self, month: str | None = None) -> dict[str, Any]:
        """Compute monthly invoice from P1 CSV in /config/www."""
        from pathlib import Path
        from .invoice import load_all_rows, available_months, compute_invoice

        www = Path(self.hass.config.path("www"))
        supplier = str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or "")
        rows, csv_names = await self.hass.async_add_executor_job(load_all_rows, www, self.language, supplier)
        if not rows:
            return {"error": "csv_not_found", "searched_in": str(www), "expected": "verbruiksgegevens_YYYY-MM.csv or verbruiksgegevens.csv"}
        months = available_months(rows)
        if not month:
            now = dt.datetime.now().date()
            prev = (now.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
            month = prev if prev in months else (months[-1] if months else "")
        # Use configured values when set; fall back to Tibber 2026 invoice defaults.
        vat_percent = float(self._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT) or 21)
        inkoop = float(self._option(CONF_IMPORT_FEE_PER_KWH, DEFAULT_IMPORT_FEE_PER_KWH) or 0)
        sell = float(self._option(CONF_SELL_FEE_PER_KWH, DEFAULT_SELL_FEE_PER_KWH) or 0)
        tax = float(self._option(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH) or 0)
        # if switchover passed for the month, use next-year tax
        sw = self._pricing_switchover_date()
        if sw and month >= sw.strftime("%Y-%m"):
            tax = float(self._option(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH) or tax)
            inkoop = float(self._option(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH) or inkoop)
            sell = float(self._option(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH) or sell)
        inv = compute_invoice(
            rows,
            month,
            vat_percent=vat_percent if vat_percent else 21.0,
            inkoop_per_kwh=inkoop if inkoop else 0.0205,
            sell_fee_per_kwh=sell if sell else 0.0205,
            energy_tax_per_kwh=tax if tax else 0.0916,
            systembeheer_per_day=float(self._option(CONF_SYSTEMBEHEER_PER_DAY_EUR, DEFAULT_SYSTEMBEHEER_PER_DAY_EUR) or 1.0772),
            vaste_levering_per_month=float(self._option(CONF_VASTE_LEVERING_PER_MONTH_EUR, DEFAULT_VASTE_LEVERING_PER_MONTH_EUR) or 4.95),
            vermindering_eb_per_day=float(self._option(CONF_VERMINDERING_EB_PER_DAY_EUR, DEFAULT_VERMINDERING_EB_PER_DAY_EUR) or -1.4242),
        )
        inv["months"] = months
        inv["csv"] = csv_names[-1] if csv_names else None
        inv["csv_files"] = csv_names
        return inv
    async def async_get_cost_series(self, start: str | None = None, end: str | None = None) -> dict[str, Any]:
        """Daily cost series using the same calculation/rates as the invoice."""
        from pathlib import Path
        from .invoice import load_all_rows, compute_cost_series

        www = Path(self.hass.config.path("www"))
        supplier = str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or "")
        rows, _csv_names = await self.hass.async_add_executor_job(load_all_rows, www, self.language, supplier)
        if not rows:
            return {"error": "csv_not_found"}
        today = dt.datetime.now().date()
        end_d = dt.date.fromisoformat(end) if end else today
        start_d = dt.date.fromisoformat(start) if start else (end_d.replace(day=1))
        vat_percent = float(self._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT) or 21)
        inkoop = float(self._option(CONF_IMPORT_FEE_PER_KWH, DEFAULT_IMPORT_FEE_PER_KWH) or 0)
        sell = float(self._option(CONF_SELL_FEE_PER_KWH, DEFAULT_SELL_FEE_PER_KWH) or 0)
        tax = float(self._option(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH) or 0)
        sw = self._pricing_switchover_date()
        if sw and start_d >= sw:
            tax = float(self._option(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH) or tax)
            inkoop = float(self._option(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH) or inkoop)
            sell = float(self._option(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH) or sell)
        return compute_cost_series(
            rows, start_d, end_d,
            vat_percent=vat_percent if vat_percent else 21.0,
            inkoop_per_kwh=inkoop if inkoop else 0.0205,
            sell_fee_per_kwh=sell if sell else 0.0205,
            energy_tax_per_kwh=tax if tax else 0.0916,
            systembeheer_per_day=float(self._option(CONF_SYSTEMBEHEER_PER_DAY_EUR, DEFAULT_SYSTEMBEHEER_PER_DAY_EUR) or 1.0772),
            vaste_levering_per_month=float(self._option(CONF_VASTE_LEVERING_PER_MONTH_EUR, DEFAULT_VASTE_LEVERING_PER_MONTH_EUR) or 4.95),
            vermindering_eb_per_day=float(self._option(CONF_VERMINDERING_EB_PER_DAY_EUR, DEFAULT_VERMINDERING_EB_PER_DAY_EUR) or -1.4242),
        )

    def profile_summary(self) -> dict[str, Any]:
        """The measured profile plus its totals, for the sensor and the card."""
        summary = dict(self._profile or {})
        summary["enabled"] = self._profile_enabled()
        summary["window_days"] = self._profile_days()
        summary.setdefault("load", [])
        summary.setdefault("import", [])
        summary.setdefault("export", [])
        return summary

    # -- forecast trust ----------------------------------------------------

    async def async_load_trust(self) -> None:
        """Load the recorded forecast scores (if any) into memory."""
        try:
            stored = await self._trust_store.async_load()
        except Exception:  # pragma: no cover - corrupt/unreadable store
            _LOGGER.warning("Could not load the forecast trust log", exc_info=True)
            return
        if isinstance(stored, dict):
            records = stored.get("records")
            if isinstance(records, list):
                self._trust_records = [
                    record for record in records if isinstance(record, dict)
                ]
            summary = stored.get("summary")
            if isinstance(summary, dict):
                self._trust = summary
        self._publish(self.data)

    def _schedule_save_trust(self) -> None:
        self._trust_store.async_delay_save(
            lambda: {
                "records": list(self._trust_records),
                "summary": dict(self._trust),
            },
            2.0,
        )

    async def async_load_training(self) -> None:
        """Load persisted training data snapshots."""
        try:
            stored = await self._training_store.async_load()
        except Exception:  # pragma: no cover
            _LOGGER.warning("Could not load training data", exc_info=True)
            return
        if isinstance(stored, dict):
            records = stored.get("records")
            if isinstance(records, list):
                self._training = [r for r in records if isinstance(r, dict)]
            sig = stored.get("tomorrow_sig")
            self._training_tomorrow_sig = sig if isinstance(sig, str) else None
            self._prune_training()

    def _schedule_save_training(self) -> None:
        self._training_store.async_delay_save(
            lambda: {
                "records": list(self._training),
                "tomorrow_sig": self._training_tomorrow_sig,
            },
            2.0,
        )

    def _prune_training(self, keep_days: int = 4) -> None:
        cutoff = dt.datetime.now(dt.UTC).astimezone() - dt.timedelta(days=keep_days)
        kept = []
        for rec in self._training:
            t = self._moment(rec.get("time"))
            if t is None or t >= cutoff:
                kept.append(rec)
        if len(kept) != len(self._training):
            self._training = kept

    def _training_actuals(self) -> dict[str, Any]:
        d = self.data or {}
        soc_entity = str(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY))
        pv_entity = str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY))
        load_entity = str(self._option(CONF_LOAD_ENTITY, DEFAULT_LOAD_ENTITY))
        grid_entity = str(self._option(CONF_PROFILE_GRID_ENTITY, DEFAULT_PROFILE_GRID_ENTITY))
        soc_st = self._state(soc_entity)
        pv_st = self._state(pv_entity)
        load_st = self._state(load_entity)
        grid_st = self._state(grid_entity)
        min_temp = self._state("sensor.battery_min_cell_temperature")
        max_temp = self._state("sensor.battery_max_cell_temperature")
        return {
            "soc_reported": _as_float(soc_st.state) if soc_st else None,
            "soc_effective": d.get("effective_soc"),
            "pv_w": _as_float(pv_st.state) if pv_st else None,
            "load_w": _as_float(load_st.state) if load_st else None,
            "grid_w": _as_float(grid_st.state) if grid_st else None,
            "work_mode": d.get("work_mode"),
            "min_cell_voltage_mv": d.get("min_cell_voltage"),
            "max_cell_voltage_mv": d.get("max_cell_voltage"),
            "cell_spread_mv": d.get("cell_spread"),
            "battery_temp_min_c": _as_float(min_temp.state) if min_temp else None,
            "battery_temp_max_c": _as_float(max_temp.state) if max_temp else None,
        }

    def _record_training_snapshot(self, reason: str = "interval") -> None:
        """Capture raw training snapshot (predicted plan/prices vs actual state)."""
        now = dt.datetime.now(dt.UTC).astimezone()
        try:
            slots = self._price_slots_for({})
        except Exception:
            slots = []
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        prices_today = [{"t": s.time.isoformat(timespec="minutes"), "p": s.price} for s in slots if s.time.date() == today]
        prices_tomorrow = [{"t": s.time.isoformat(timespec="minutes"), "p": s.price} for s in slots if s.time.date() == tomorrow]
        tomorrow_sig = str(len(prices_tomorrow)) + ":" + (prices_tomorrow[-1]["t"] if prices_tomorrow else "")
        tomorrow_new = bool(prices_tomorrow) and tomorrow_sig != self._training_tomorrow_sig
        if tomorrow_new:
            self._training_tomorrow_sig = tomorrow_sig
        elif reason == "price_update":
            return

        plan = self._plan or {}
        rec = {
            "time": now.isoformat(timespec="seconds"),
            "reason": "tomorrow_prices_available" if tomorrow_new else reason,
            "prices_today": prices_today,
            "prices_tomorrow": prices_tomorrow,
            "tomorrow_prices_available": bool(prices_tomorrow),
            "plan_windows": plan.get("windows", []),
            "tomorrow_windows": (plan.get("tomorrow") or {}).get("windows", []),
            "rolling_windows": plan.get("rolling_windows", []),
            "slot_schedule": plan.get("slot_schedule", []),
            "planned_at": plan.get("planned_at"),
            "planner_manual_mode": plan.get("planner_manual_mode", self.planner_manual_mode),
            "actual": self._training_actuals(),
        }
        self._training.append(rec)
        self._prune_training()
        self._schedule_save_training()

    # -- charge control -----------------------------------------------------

    async def async_load_calibration(self) -> None:
        """Use a stored measurement for this inverter when one is available."""
        stored = await self.hass.async_add_executor_job(
            load_calibration, self.calibration_path
        )
        if stored is None:
            return
        self.charge_curve = stored["charge_kw_by_percent"]
        self.discharge_curve = stored["discharge_kw_by_percent"]
        self.calibration_source = "measured"
        self.calibration_measured_at = stored.get("measured_at") or None
        self.calibration_response_seconds = stored.get("response_seconds") or None
        self.calibration_mode = CALIBRATION_MODE_ASSUMED
        self._publish(self.data)

    def charge_control_summary(self) -> dict[str, Any]:
        """What the planner currently assumes about inverter power."""
        return {
            "source": self.calibration_source,
            "file": str(self.calibration_path),
            "mode": self.calibration_mode,
            "measured_at": self.calibration_measured_at,
            "response_seconds": self.calibration_response_seconds,
            "charge_kw_by_percent": list(self.charge_curve),
            "discharge_kw_by_percent": list(self.discharge_curve),
            "planning": {
                "kw_per_percent": self._option(
                    CONF_KW_PER_PERCENT, DEFAULT_KW_PER_PERCENT
                ),
                "cap_percent": self._option(
                    CONF_CALIBRATION_CAP_PERCENT, DEFAULT_CALIBRATION_CAP_PERCENT
                ),
                "grid_limit_kw": self._grid_limit(),
            },
        }

    def _grid_limit(self) -> float:
        """Maximum power drawn from or sent to the 3 x 25 A grid connection."""
        return max(1.0, float(self._option(CONF_GRID_LIMIT_KW, DEFAULT_GRID_LIMIT_KW)))

    def price_availability(self) -> dict[str, Any]:
        """Tomorrow-price gate for the planner and the forecast tab."""
        now = dt.datetime.now(dt.UTC).astimezone()
        return {
            "tomorrow_available": tomorrow_available(now),
            "today": "defined",
            "tomorrow": "predicted",
            "window": "from 15:00",
            "checked_at": now.isoformat(),
        }

    @staticmethod
    def _moment(value: Any) -> dt.datetime | None:
        """Parse a datetime/ISO value and normalise it to local time."""
        if isinstance(value, dt.datetime):
            return as_local(value).astimezone()
        if isinstance(value, str):
            try:
                return as_local(dt.datetime.fromisoformat(value)).astimezone()
            except ValueError:
                return None
        return None

    @classmethod
    def _record_moment(cls, record: Mapping[str, Any]) -> dt.datetime | None:
        return cls._moment(
            record.get("time", record.get("datetime", record.get("period_start")))
        )

    def _remember_forecast(
        self,
        source: str,
        metric: str,
        moment: dt.datetime,
        predicted: float | None,
    ) -> None:
        """Store one forecast point, replacing an earlier snapshot of the same slot."""
        if predicted is None:
            return
        key = (source, metric, moment.isoformat())
        for record in self._trust_records:
            other = self._record_moment(record)
            if (
                record.get("source") == source
                and record.get("metric") == metric
                and other is not None
                and other.isoformat() == key[2]
            ):
                record["predicted"] = predicted
                return
        self._trust_records.append(
            {
                "time": key[2],
                "source": source,
                "metric": metric,
                "predicted": predicted,
                "actual": None,
            }
        )

    async def _capture_weather_forecast(self, now: dt.datetime) -> None:
        """Snapshot the Met.no hourly forecast that backs the Meteogram card."""
        entity = str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY))
        if not self.hass.services.has_service("weather", "get_forecasts"):
            return
        response = await self.hass.services.async_call(
            "weather",
            "get_forecasts",
            {"entity_id": entity, "type": "hourly"},
            blocking=True,
            return_response=True,
        )
        payload = response.get(entity) or response.get("service_response", {}).get(
            entity, {}
        )
        forecast = payload.get("forecast") if isinstance(payload, Mapping) else None
        fields = {"cloud": "cloud_coverage", "uv": "uv_index", "rain": "precipitation"}
        day_temps: dict[str, list[float]] = {}
        for item in forecast or []:
            if not isinstance(item, Mapping):
                continue
            moment = self._record_moment(item)
            if moment is None:
                continue
            for metric, field in fields.items():
                self._remember_forecast(
                    "meteo", metric, moment, _as_float(item.get(field))
                )
            temp = _as_float(item.get("temperature"))
            if temp is not None:
                day_temps.setdefault(moment.date().isoformat(), []).append(temp)
        if day_temps:
            for day, values in day_temps.items():
                if values:
                    self._forecast_day_temps[day] = round(sum(values) / len(values), 2)

    def _capture_solar_forecast(self, now: dt.datetime) -> None:
        """Snapshot forecast_solar / Solcast daily and hourly PV predictions."""
        for offset, suffix in ((0, "today"), (1, "tomorrow")):
            day = now.date() + dt.timedelta(days=offset)
            moment = as_local(dt.datetime.combine(day, dt.time(hour=12)))
            state = self._state(f"sensor.energy_production_{suffix}")
            if state is not None:
                self._remember_forecast("solar", "pv_kwh", moment, _as_float(state.state))

        entity = str(self._option(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY))
        state = self._state(entity)
        if state is None or state.state in ("unknown", "unavailable"):
            return
        hourly = (state.attributes or {}).get("detailedHourly")
        if isinstance(hourly, (list, tuple)):
            for item in hourly:
                if not isinstance(item, Mapping):
                    continue
                moment = self._moment(item.get("period_start"))
                if moment is None:
                    continue
                value = _as_float(
                    item.get("pv_estimation", item.get("forecast"))
                )
                self._remember_forecast("solcast", "pv_kwh", moment, value)
        else:
            day = now.date()
            moment = as_local(dt.datetime.combine(day, dt.time(hour=12)))
            self._remember_forecast(
                "solcast", "pv_kwh", moment, _as_float(state.state)
            )

    def _fill_forecast_actuals(self, now: dt.datetime) -> None:
        """Fill past forecast points from the recorder (executor, one read each)."""
        try:
            from homeassistant.components.recorder.history import (
                state_changes_during_period,
            )
        except Exception:  # pragma: no cover - recorder is always present in HA
            return
        start = now - dt.timedelta(days=10)
        weather_entity = str(
            self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY)
        )
        pv_entity = str(self._option(CONF_PV_POWER_ENTITY, DEFAULT_PV_POWER_ENTITY))
        fields = {"cloud": "cloud_coverage", "uv": "uv_index", "rain": "precipitation"}

        def states_for(entity: str) -> list[Any]:
            try:
                return state_changes_during_period(
                    self.hass, start, now, entity, no_attributes=False
                ).get(entity.lower(), [])
            except Exception:
                _LOGGER.debug("Could not read %s history for forecast trust", entity)
                return []

        weather_states = states_for(weather_entity)
        pv_states = states_for(pv_entity)
        pv_hours: dict[str, float] = {}
        previous: tuple[dt.datetime, float] | None = None
        for state in pv_states:
            value = _as_float(state.state)
            if value is None:
                previous = None
                continue
            if previous is not None:
                elapsed = (state.last_updated - previous[0]).total_seconds() / 3600.0
                if 0 < elapsed <= 1:
                    hour = as_local(previous[0]).astimezone().replace(
                        minute=0, second=0, microsecond=0
                    )
                    pv_hours[hour.isoformat()] = (
                        pv_hours.get(hour.isoformat(), 0.0)
                        + previous[1] * elapsed / 1000.0
                    )
            previous = (state.last_updated, value)

        for record in self._trust_records:
            if record.get("actual") is not None:
                continue
            moment = self._record_moment(record)
            if moment is None or not start <= moment <= now:
                continue
            source = record.get("source")
            metric = record.get("metric")
            if source == "meteo" and metric in fields:
                field = fields[metric]
                closest = None
                distance = None
                for state in weather_states:
                    gap = abs((state.last_updated - moment).total_seconds())
                    if gap > 5400:
                        continue
                    if distance is None or gap < distance:
                        closest, distance = state, gap
                if closest is not None:
                    record["actual"] = _as_float(
                        (closest.attributes or {}).get(field)
                    )
            elif source in ("solar", "solcast") and metric == "pv_kwh":
                if moment.date() >= now.date():
                    continue
                if moment.hour == 12 and moment.minute == 0:
                    day = moment.date().isoformat()
                    actual = sum(
                        value
                        for hour, value in pv_hours.items()
                        if hour.startswith(day)
                    )
                else:
                    hour = moment.replace(minute=0, second=0, microsecond=0)
                    actual = pv_hours.get(hour.isoformat(), 0.0)
                record["actual"] = round(actual, 3)

        cutoff = now.date() - dt.timedelta(days=13)
        horizon = now.date() + dt.timedelta(days=2)
        self._trust_records = [
            record
            for record in self._trust_records
            if (moment := self._record_moment(record)) is not None
            and cutoff <= moment.date() <= horizon
        ][:5000]

    async def async_refresh_trust(self) -> dict[str, Any]:
        """Refresh forecasts, fill in measured values and rescore the sources."""
        now = dt.datetime.now(dt.UTC).astimezone()
        try:
            await self._capture_weather_forecast(now)
        except Exception:  # pragma: no cover - the weather service is best effort
            _LOGGER.debug("Could not fetch the hourly weather forecast", exc_info=True)
        self._capture_solar_forecast(now)
        await self.hass.async_add_executor_job(self._fill_forecast_actuals, now)
        self._trust = scores_summary(self._trust_records, now)
        self._schedule_save_trust()
        self._publish(self.data)
        return dict(self._trust)

    def forecast_reason(self) -> str:
        """Explain recent forecast/weather deviation for activity logs."""
        now = dt.datetime.now(dt.UTC).astimezone()
        weather = self._state(str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY)))
        attributes = (weather.attributes or {}) if weather else {}
        cloud_actual = _as_float(attributes.get("cloud_coverage"))
        rain_actual = _as_float(attributes.get("precipitation"))
        cloud_forecast = rain_forecast = None
        for record in self._trust_records:
            moment = self._record_moment(record)
            if moment is None or abs((moment - now).total_seconds()) > 3600:
                continue
            if record.get("metric") == "cloud":
                cloud_forecast = _as_float(record.get("predicted"))
            elif record.get("metric") == "rain":
                rain_forecast = _as_float(record.get("predicted"))
        reasons = []
        if cloud_actual is not None and cloud_forecast is not None and abs(cloud_actual - cloud_forecast) >= 20:
            reasons.append(f"cloud {cloud_forecast:.0f}%→{cloud_actual:.0f}%")
        if rain_actual is not None and rain_forecast is not None and abs(rain_actual - rain_forecast) >= 0.5:
            reasons.append(f"rain {rain_forecast:.1f}→{rain_actual:.1f}mm")
        return ", ".join(reasons) if reasons else "no significant forecast deviation"

    def _publish(self, data: dict[str, Any]) -> None:
        """Push fresh data to the entities, including the current activity log."""
        data["activity"] = list(self._activity)
        data["plan"] = self._plan
        data["profile"] = self.profile_summary()
        data["trust"] = dict(self._trust)
        data["price_availability"] = self.price_availability()
        data["retries"] = self.retry_summary()
        data["charge_control"] = self.charge_control_summary()
        self.async_set_updated_data(data)

    # -- device access -----------------------------------------------------

    async def _call(self, func: Callable[..., Any], *args: Any) -> Any:
        """Run a blocking client call in the executor, one at a time."""
        async with self._io_lock:
            return await self.hass.async_add_executor_job(func, *args)

    def _read_block(
        self,
        offset: int,
        count: int,
        validate: Callable[[list[int]], bool] | None = None,
    ) -> list[int]:
        """Read a block from the shared dongle, ignoring foreign frames.

        The dongle answers several clients on one bus and sometimes delivers a
        frame that answers somebody else's request. A read response does not
        echo the register it answers, so a block is only trusted once two
        consecutive reads agree (and, when given, pass ``validate``). Modbus
        exceptions that another client triggered are retried instead of being
        blamed on us.
        """
        previous: list[int] | None = None
        last_error: GoodweError | None = None
        for _ in range(_READ_ATTEMPTS):
            try:
                registers = self.client.read_registers(offset, count)
            except GoodweRejectedError as err:
                # Usually another client probing an unsupported register.
                last_error = err
                previous = None
                continue
            if registers == previous and (validate is None or validate(registers)):
                return registers
            previous = registers
        if previous is not None and (validate is None or validate(previous)):
            _LOGGER.warning(
                "No two matching reads at %s, using the last valid one", offset
            )
            return previous
        if last_error is not None:
            raise last_error
        raise GoodweProtocolError(
            f"could not read a consistent {count}-register block at {offset}"
        )

    def _read_all(self) -> dict[str, Any]:
        registers = self._read_block(_FIRST_BASE, _REGISTER_COUNT, valid_block)
        windows: dict[int, TouWindow] = {}
        for number in WINDOWS:
            offset = base_for(number) - _FIRST_BASE
            windows[number] = self._window_from_inverter(
                decode_window(base_for(number), registers[offset : offset + 4])
            )
        work_mode = self._read_block(WORK_MODE_REGISTER, 1)[0]
        export = self._read_block(EXPORT_ENABLE_REGISTER, 2)
        # The low-cell guard is best effort: an inverter that does not answer the
        # battery block must not take the whole integration down.
        try:
            cells = self._read_block(CELL_VOLTAGE_REGISTERS[0], 2)
            plausible = [value for value in cells if value > 0]
            cell_min = min(plausible) if plausible else None
            cell_max = max(plausible) if plausible else None
            cell_spread = (cell_max - cell_min) if (cell_min is not None and cell_max is not None) else None
        except GoodweError:
            cell_min = None
            cell_max = None
            cell_spread = None
        return {
            "windows": windows,
            "work_mode": work_mode,
            "export_enabled": export[0],
            "export_limit": export[1],
            "min_cell_voltage": cell_min,
            "max_cell_voltage": cell_max,
            "cell_spread": cell_spread,
        }

    async def _async_update_data(self) -> dict[str, Any]:
        # inverter itself cannot be reached this round.
        try:
            data = await self._call(self._read_all)
        except GoodweError as err:
            raise UpdateFailed(str(err)) from err
        data["activity"] = list(self._activity)
        data["plan"] = self._plan
        data["profile"] = self.profile_summary()
        data["trust"] = dict(self._trust)
        data["price_availability"] = self.price_availability()
        data["retries"] = self.retry_summary()
        # Battery energy counters (derived); real guard is cell voltage/spread.
        data["battery_charge_today"] = self._float_state("sensor.today_battery_charge", 0.0)
        data["battery_discharge_today"] = self._float_state("sensor.today_battery_discharge", 0.0)
        try:
            await self._async_record_status(data)
        except Exception:
            _LOGGER.debug("Failed to record status", exc_info=True)
        return data

    async def _write(self, mapping: Mapping[int, int]) -> None:
        try:
            for register, value in mapping.items():
                await self._call(self.client.write_register, register, value)
        except GoodweError as err:
            raise HomeAssistantError(
                self._t("error.write", error=err)
            ) from err

    def _window(self, number: int) -> TouWindow:
        window = self.data["windows"].get(number)
        if window is None:
            raise HomeAssistantError(self._t("error.window_missing", n=number))
        return window

    def _registers_for(self, windows: Mapping[int, TouWindow]) -> dict[int, int]:
        mapping: dict[int, int] = {}
        for number, window in windows.items():
            for relative, value in window_registers(self._window_for_inverter(window)).items():
                mapping[base_for(number) + relative] = value
        return mapping

    def _export_limit(self, overrides: Mapping[str, Any] | None = None) -> int:
        """The configured grid export limit in watts."""
        overrides = overrides or {}
        value = overrides.get(CONF_EXPORT_LIMIT)
        if value is None:
            value = self._option(CONF_EXPORT_LIMIT, DEFAULT_EXPORT_LIMIT)
        return max(0, min(0xFFFF, int(value)))

    def _end_time_fix_enabled(self) -> bool:
        return bool(self._option(CONF_END_TIME_INCLUSIVE_FIX, DEFAULT_END_TIME_INCLUSIVE_FIX))

    @staticmethod
    def _shift_time(value: dt.time, minutes: int) -> dt.time:
        total = (value.hour * 60 + value.minute + minutes) % (24 * 60)
        return dt.time(total // 60, total % 60)

    def _window_for_inverter(self, window: TouWindow) -> TouWindow:
        """Adjust end time for inverter (end minute is inclusive on GoodWe)."""
        if not self._end_time_fix_enabled() or not window.enabled:
            return window
        if window.stop == dt.time(0, 0):
            return window
        return TouWindow(start=window.start, stop=self._shift_time(window.stop, -1), mode=window.mode, power=window.power, days=window.days)

    def _window_from_inverter(self, window: TouWindow) -> TouWindow:
        """Reverse end-time adjustment from inverter for display/internal use."""
        if not self._end_time_fix_enabled() or not window.enabled:
            return window
        return TouWindow(start=window.start, stop=self._shift_time(window.stop, 1), mode=window.mode, power=window.power, days=window.days)

    def _export_registers(
        self, overrides: Mapping[str, Any] | None = None
    ) -> dict[int, int]:
        """The Feed Power enable + limit, so the discharge windows can export."""
        return {
            EXPORT_ENABLE_REGISTER: EXPORT_ENABLED,
            EXPORT_LIMIT_REGISTER: self._export_limit(overrides),
        }

    async def _write_verified(self, mapping: Mapping[int, int]) -> int:
        """Write registers, then read the schedule back and confirm them.

        The dongle is flaky and shared, so a write is only believed once the
        inverter reads the intended value back. This is what makes a single
        entity change *stick* instead of silently reverting on the next poll.

        The older GoodWe Wi-Fi dongle (not the LAN/Wi-Fi v2.0 module) is easily
        overloaded, so a transient error — or a read-back that does not match — is
        not fatal: the whole mapping is sent again after a short pause, up to
        :data:`_APPLY_ATTEMPTS` times. Returns how many sends were needed (``1``
        when it stuck immediately); the caller logs that as the retry count.
        """
        if self.write_blocked:
            return 0
        last: dict[str, Any] | None = None
        last_error: Exception | None = None
        for attempt in range(1, _APPLY_ATTEMPTS + 1):
            if attempt > 1:
                await asyncio.sleep(_RETRY_DELAY)
            try:
                await self._write(mapping)
                last = await self._call(self._read_all)
            except (HomeAssistantError, GoodweError) as err:
                # A dongle that is busy drops requests entirely; send it again.
                last_error = err
                _LOGGER.warning(
                    "Write attempt %s/%s failed (%s), re-sending",
                    attempt,
                    _APPLY_ATTEMPTS,
                    err,
                )
                continue
            actual = self._registers_for(last["windows"])
            actual[WORK_MODE_REGISTER] = last["work_mode"]
            actual[EXPORT_ENABLE_REGISTER] = last["export_enabled"]
            actual[EXPORT_LIMIT_REGISTER] = last["export_limit"]
            if all(actual.get(register) == value for register, value in mapping.items()):
                self._publish(last)
                if _STORE_DELAY:
                    await asyncio.sleep(_STORE_DELAY)  # give inverter time to store data
                return attempt
            last_error = None
            _LOGGER.warning(
                "Write verification attempt %s/%s did not match, re-sending",
                attempt,
                _APPLY_ATTEMPTS,
            )

        if last is not None:
            self._publish(last)
        error = HomeAssistantError(self._t("error.readback", attempts=_APPLY_ATTEMPTS))
        error.attempts = _APPLY_ATTEMPTS  # type: ignore[attr-defined]
        raise error from last_error

    # -- public operations -------------------------------------------------

    async def async_read(self) -> None:
        """Read the current schedule from the inverter."""
        try:
            data = await self._call(self._read_all)
        except GoodweError as err:
            raise HomeAssistantError(
                self._t("error.read", error=err)
            ) from err
        self._publish(data)

    async def _logged(
        self,
        key: str,
        action: str,
        operation: Callable[[], Awaitable[int]],
        *,
        changes: Sequence[Mapping[str, Any]] | None = None,
        windows: Sequence[Mapping[str, Any]] | None = None,
        reason: str | None = None,
        plan: bool = False,
    ) -> None:
        """Run a write operation, log it, and re-send it later if it fails.

        ``operation`` is a zero-argument factory returning a *fresh* awaitable,
        so the same write can be sent again after a random delay (see
        :func:`next_retry_delay`). The flaky dongle sometimes drops a whole
        write; instead of leaving the inverter misprogrammed, the write is
        re-sent until it is confirmed, so the log ends on a success.

        ``operation`` resolves to the number of sends the write needed, which is
        recorded on the entry (so the log can say "3x mislukt") and added to the
        retry counter. ``key`` identifies the write so a newer write of the same
        kind replaces the pending retry; ``plan`` marks the full-plan writes that
        a manual override should cancel.
        """
        try:
            attempts = await operation()
        except HomeAssistantError as err:
            attempts = getattr(err, "attempts", None)
            self._count_retries(attempts)
            self._record(
                action,
                changes=changes,
                windows=windows,
                result="error",
                error=str(err),
                reason=reason,
                attempts=attempts,
            )
            self._schedule_write_retry(
                key,
                action,
                operation,
                changes=changes,
                windows=windows,
                reason=reason,
                plan=plan,
            )
            raise
        self._clear_write_retry(key)
        self._count_retries(attempts)
        self._record(
            action,
            changes=changes,
            windows=windows,
            reason=reason,
            attempts=attempts,
        )

    # -- delayed write retries ---------------------------------------------

    def _schedule_write_retry(
        self,
        key: str,
        action: str,
        operation: Callable[[], Awaitable[int]],
        *,
        changes: Sequence[Mapping[str, Any]] | None = None,
        windows: Sequence[Mapping[str, Any]] | None = None,
        reason: str | None = None,
        plan: bool = False,
        retry: int = 0,
        previous_delay: float | None = None,
    ) -> None:
        """Queue a failed write to be sent again after a delay.

        The first delay is random (see :func:`next_retry_delay`); a re-send of a
        write that keeps failing waits ``previous_delay`` + :data:`_RETRY_STEP`
        seconds, so the wait grows with every round.
        """
        self._clear_write_retry(key)
        delay = next_retry_delay(previous_delay)
        entry: dict[str, Any] = {
            "action": action,
            "operation": operation,
            "changes": changes,
            "windows": windows,
            "reason": reason,
            "plan": plan,
            "retry": retry,
            "delay": delay,
            "unsub": None,
        }
        self._pending_writes[key] = entry
        entry["unsub"] = async_call_later(
            self.hass, delay, partial(self._run_write_retry, key)
        )

    def _clear_write_retry(self, key: str) -> None:
        """Forget a pending retry, cancelling its timer."""
        entry = self._pending_writes.pop(key, None)
        if entry is not None and entry.get("unsub") is not None:
            entry["unsub"]()

    def async_cancel_pending_writes(self) -> None:
        """Drop every pending retry, for example when the entry unloads."""
        for key in list(self._pending_writes):
            self._clear_write_retry(key)

    def _cancel_plan_retries(self) -> None:
        """Drop pending full-plan re-sends, e.g. when a manual override is set.

        A manual choice must win from a plan the automation wanted to push, so
        the queued re-send of that plan is dropped instead of overwriting it.
        """
        for key, entry in list(self._pending_writes.items()):
            if entry.get("plan"):
                self._clear_write_retry(key)

    async def _run_write_retry(self, key: str, _now: dt.datetime | None = None) -> None:
        """Send a previously failed write again, logging and re-queuing it."""
        entry = self._pending_writes.get(key)
        if entry is None:
            return
        # The timer has fired; forget its handle so a reschedule does not try to
        # cancel an already-fired callback.
        entry["unsub"] = None
        entry["retry"] = int(entry.get("retry") or 0) + 1
        action = entry["action"]
        try:
            attempts = await entry["operation"]()
        except HomeAssistantError as err:
            attempts = getattr(err, "attempts", None)
            self._count_retries(attempts)
            self._record(
                action,
                changes=entry["changes"],
                windows=entry["windows"],
                result="error",
                error=str(err),
                reason=entry["reason"],
                attempts=attempts,
                retry=entry["retry"],
            )
            self._schedule_write_retry(
                key,
                action,
                entry["operation"],
                changes=entry["changes"],
                windows=entry["windows"],
                reason=entry["reason"],
                plan=entry["plan"],
                retry=entry["retry"],
                previous_delay=entry["delay"],
            )
            return
        self._clear_write_retry(key)
        self._count_retries(attempts)
        self._record(
            action,
            changes=entry["changes"],
            windows=entry["windows"],
            reason=entry["reason"],
            attempts=attempts,
            retry=entry["retry"],
        )

    def _plan_log_detail(self, targets: Sequence[Mapping[str, Any]]) -> str:
        """Compact per-window cost/revenue detail for the activity log."""
        try:
            now = dt.datetime.now(dt.UTC).astimezone()
            today = now.date()
            # prices
            price_entity = self._resolve_price_entity(str(self._option(CONF_PRICE_ENTITY, "sensor.average_electricity_price")))
            st = self.hass.states.get(str(price_entity))
            prices = (st.attributes.get("prices") if st else None) or []
            slots = []
            for p in prices:
                t = p.get("time")
                pr = p.get("price", p.get("value"))
                if t is None or pr is None:
                    continue
                try:
                    dtv = dt.datetime.fromisoformat(str(t).replace("Z", "+00:00"))
                except Exception:
                    continue
                if dtv.tzinfo is None:
                    dtv = dtv.replace(tzinfo=now.tzinfo)
                slots.append((dtv, float(pr)))
            # profile
            prof = self._load_profile_sequence()
            load = prof.get("load", []) if isinstance(prof, dict) else (prof or [])
            # p1 actual today
            p1_import = self.hass.states.get("sensor.p1_meter_energy_import")
            p1_export = self.hass.states.get("sensor.p1_meter_energy_export")
            import_now = float(p1_import.state) if p1_import and p1_import.state not in ("unknown","unavailable") else None
            export_now = float(p1_export.state) if p1_export and p1_export.state not in ("unknown","unavailable") else None

            charge_kw, discharge_kw = self._power_settings({})

            def slot_house_kwh(idx):
                try:
                    return max(0.0, float(load[idx] or 0)) * 0.25
                except Exception:
                    return 0.0

            lines = []
            if import_now is not None:
                lines.append(f"Costs until now: P1 import {import_now:.2f} kWh (live meter total).")
            for w in targets:
                mode = str(w.get("mode") or "")
                if mode not in ("charge", "discharge"):
                    continue
                start = str(w.get("start") or "")
                stop = str(w.get("stop") or "")
                pct = float(w.get("power") or 100) / 100.0
                try:
                    sh, sm = [int(x) for x in start.split(":")[:2]]
                    eh, em = [int(x) for x in stop.split(":")[:2]]
                except Exception:
                    continue
                start_min, end_min = sh*60+sm, eh*60+em
                window_slots = [(t, pr) for (t, pr) in slots if t.date() == today and (t.hour*60+t.minute) >= start_min and (t.hour*60+t.minute) < end_min]
                if not window_slots:
                    # also check tomorrow? keep simple
                    pass
                total_kwh = 0.0
                total_cost = 0.0
                per15 = []
                for t, pr in window_slots:
                    idx = (t.hour*60+t.minute)//15
                    house = slot_house_kwh(idx)
                    if mode == "discharge":
                        net = house - discharge_kw * pct * 0.25  # negative = export
                    else:
                        net = house + charge_kw * pct * 0.25     # positive = import
                    total_kwh += net
                    total_cost += net * pr
                    per15.append(f"{t.strftime('%H:%M')} {pr:.3f}€/kWh {net:+.2f}kWh €{(net*pr):+.2f}")
                if mode == "discharge":
                    lines.append(f"Discharge {start}-{stop} {int(pct*100)}%: expected export {abs(min(0,total_kwh)):.2f} kWh, revenue €{abs(min(0,total_cost)):.2f}.")
                    lines.append("Future revenue (per 15m): " + ("; ".join(per15) if per15 else "no price slots"))
                else:
                    lines.append(f"Charge {start}-{stop} {int(pct*100)}%: expected meter import {max(0,total_kwh):.2f} kWh, avg/slot price cost €{max(0,total_cost):.2f}.")
                    lines.append("Future costs (per 15m): " + ("; ".join(per15) if per15 else "no price slots"))
            # summary
            # compute totals
            charge_cost = 0.0
            discharge_rev = 0.0
            for w in targets:
                mode = str(w.get("mode") or "")
                if mode not in ("charge", "discharge"):
                    continue
                start = str(w.get("start") or ""); stop = str(w.get("stop") or "")
                try:
                    sh, sm = [int(x) for x in start.split(":")[:2]]
                    eh, em = [int(x) for x in stop.split(":")[:2]]
                except Exception:
                    continue
                start_min, end_min = sh*60+sm, eh*60+em
                pct = float(w.get("power") or 100) / 100.0
                for t, pr in slots:
                    if t.date() != today: continue
                    m = t.hour*60+t.minute
                    if m < start_min or m >= end_min: continue
                    idx = m//15
                    house = slot_house_kwh(idx)
                    if mode == "discharge":
                        net = house - discharge_kw * pct * 0.25
                        discharge_rev += abs(min(0, net*pr))
                    else:
                        net = house + charge_kw * pct * 0.25
                        charge_cost += max(0, net*pr)
            lines.append(f"Summary: charge cost €{charge_cost:.2f} - discharge revenue €{discharge_rev:.2f} = €{(charge_cost-discharge_rev):.2f}.")
            return "\n".join(lines)
        except Exception as err:
            return f"Plan detail unavailable: {err}"

    async def async_apply(self) -> None:
        """Write every window to the inverter and verify the result."""
        current = {number: self._window(number) for number in WINDOWS}
        targets = [window_summary(number, current[number]) for number in WINDOWS]
        mapping = self._registers_for(current)
        mapping.update(self._export_registers())
        reason = self._plan_log_detail(targets)
        await self._logged(
            "apply",
            "apply",
            lambda: self._write_verified(mapping),
            windows=targets,
            reason=reason,
        )

    async def async_set_export_limit(self, limit: int) -> None:
        """Set the inverter's grid export limit and enable exporting.

        The GoodWe blocks all export when the limit is 0, which also stops the
        discharge windows: without it the battery only covers the house load.
        """
        mapping = {
            EXPORT_ENABLE_REGISTER: EXPORT_ENABLED,
            EXPORT_LIMIT_REGISTER: max(0, min(0xFFFF, int(limit))),
        }
        old = self.data.get("export_limit")
        await self._logged(
            "export_limit",
            "export_limit",
            lambda: self._write_verified(mapping),
            changes=[
                {
                    "field": "export_limit",
                    "old": old,
                    "new": mapping[EXPORT_LIMIT_REGISTER],
                }
            ],
        )

    async def async_apply_export_limit(self) -> None:
        """Make sure the inverter allows the configured grid export.

        The GoodWe blocks all export when the Feed Power limit is 0, which also
        stops the discharge windows. The limit is only written when the inverter
        differs from the configured value, so an ordinary restart leaves the
        dongle alone.
        """
        target = self._export_registers()
        current = {
            EXPORT_ENABLE_REGISTER: self.data.get("export_enabled"),
            EXPORT_LIMIT_REGISTER: self.data.get("export_limit"),
        }
        if all(current.get(register) == value for register, value in target.items()):
            return
        await self.async_set_export_limit(self._export_limit())

    def _check_window_overlap(self, windows: Sequence[Mapping[str, Any]]) -> None:
        """Reject overlapping active windows before anything reaches the inverter."""
        active: list[tuple[int, int, int, int]] = []
        for index, item in enumerate(windows, start=1):
            try:
                power = int(item.get("power") or 0)
            except (TypeError, ValueError):
                power = 0
            if not power:
                continue
            start = _as_time(item["start"])
            stop = _as_time(item["stop"])
            active.append(
                (
                    index,
                    start.hour * 60 + start.minute,
                    stop.hour * 60 + stop.minute,
                    days_to_mask(str(item.get("days") or "all")),
                )
            )
        for pos, first in enumerate(active):
            for second in active[pos + 1 :]:
                shared = first[3] & second[3]
                if not shared or first[2] <= first[1] or second[2] <= second[1]:
                    continue
                if first[1] < second[2] and second[1] < first[2]:
                    day = mask_to_days(shared).split(",")[0]
                    raise HomeAssistantError(
                        self._t("error.overlap", a=first[0], b=second[0], day=day)
                    )

    async def async_set_windows(
        self,
        windows: Sequence[Mapping[str, Any]],
        *,
        reason: str | None = None,
        update_plan: bool = True,
    ) -> None:
        """Write an explicit set of windows to the inverter.

        Each item is a mapping with ``start`` and ``stop`` (:class:`datetime.time`),
        a signed ``power`` percentage (negative charges) and an optional ``days``
        string. The list is padded to four windows and written with read-back
        verification, so a dashboard can apply a whole plan in one request
        instead of one write per entity.

        ``reason`` is an optional explanation of the choice (the planner card
        passes the plan summary, including the battery-cost and export-spread
        calculation); it is stored in the activity log.
        """
        if self.write_blocked:
            self._record(
                "guard", result="error", reason="Write blocked: nothing sent"
            )
            self._publish(self.data)
            return
        self._check_window_overlap(windows)
        plan: list[TouWindow] = []
        for item in windows:
            plan.append(
                TouWindow.from_signed_power(
                    start=_as_time(item["start"]),
                    stop=_as_time(item["stop"]),
                    signed_power=int(item["power"]),
                    days=str(item.get("days") or "all"),
                )
            )
        now = dt.datetime.now(dt.UTC).astimezone()
        physical = self._rolling_windows_for_inverter(plan, now)
        after = dict(zip(WINDOWS, physical, strict=True))
        changes = window_changes(dict(self.data["windows"]), after)
        targets = [window_summary(number, after[number]) for number in WINDOWS]
        mapping = self._registers_for(after)
        if all(window.power == 0 for window in physical):
            # No active windows: let the battery cover the house in general
            # (self-consumption) mode instead of reserving it in ECO mode.
            mapping[WORK_MODE_REGISTER] = GENERAL_WORK_MODE
        await self._logged(
            "set_windows",
            "set_windows",
            lambda: self._write_verified(mapping),
            changes=changes,
            windows=targets,
            reason=reason,
            plan=True,
        )
        if update_plan:
            if self._plan is None:
                self._plan = {}
            tomorrow_bit = day_bit((now + dt.timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0))
            today_bit = day_bit(now)
            today_windows = [w for w in plan if w.mask & today_bit]
            tomorrow_windows = [w for w in plan if w.mask & tomorrow_bit]
            if tomorrow_windows:
                self._plan["tomorrow"] = {
                    "windows": [window_to_dict(w) for w in tomorrow_windows],
                    "reasons": (self._plan.get("tomorrow") or {}).get("reasons", []),
                    "summary": reason or (self._plan.get("tomorrow") or {}).get("summary", ""),
                    "notes": (self._plan.get("tomorrow") or {}).get("notes", []),
                }
            self._plan["windows"] = [window_to_dict(w) for w in today_windows]
            rolling_candidates = list(today_windows)
            rolling_candidates.extend(tomorrow_windows)
            self._plan["rolling_windows"] = [window_to_dict(w) for w in self._rolling_windows_for_inverter(rolling_candidates, now)]
            self._plan["planned_at"] = now.isoformat(timespec="seconds")
            self._plan_store.async_delay_save(lambda: self._plan, 2.0)
            self._publish(self.data)

    async def async_set_window_time(
        self, number: int, kind: str, value: dt.time
    ) -> None:
        window = self._window(number)
        updated = replace(window, **{kind: value})
        relative = 0 if kind == "start" else 1
        await self._logged(
            f"window_time:{number}:{kind}",
            "window_time",
            lambda: self._write_verified(
                {base_for(number) + relative: window_registers(updated)[relative]}
            ),
            changes=window_changes({number: window}, {number: updated}),
        )

    async def async_set_window_power(
        self,
        number: int,
        signed_power: int,
        *,
        action: str = "window_power",
        reason: str | None = None,
    ) -> None:
        """Set the signed power (negative charges, positive discharges)."""
        window = self._window(number)
        updated = TouWindow.from_signed_power(
            start=window.start,
            stop=window.stop,
            signed_power=signed_power,
            days=window.days,
        )
        registers = window_registers(updated)
        await self._logged(
            f"window_power:{number}",
            action,
            lambda: self._write_verified(
                {base_for(number) + 2: registers[2], base_for(number) + 3: registers[3]}
            ),
            changes=window_changes({number: window}, {number: updated}),
            reason=reason,
        )

    async def async_set_window_days(self, number: int, days: str) -> None:
        window = self._window(number)
        updated = replace(window, days=days)
        registers = window_registers(updated)
        await self._logged(
            f"window_days:{number}",
            "window_days",
            lambda: self._write_verified({base_for(number) + 3: registers[3]}),
            changes=window_changes({number: window}, {number: updated}),
        )

    async def async_set_eco(self, enabled: bool) -> None:
        value = ECO_WORK_MODE if enabled else GENERAL_WORK_MODE
        work_mode = self.data.get("work_mode")
        old = None
        if work_mode is not None:
            old = "eco" if work_mode == ECO_WORK_MODE else "general"
        await self._logged(
            "eco",
            "eco",
            lambda: self._write_verified({WORK_MODE_REGISTER: value}),
            changes=[
                {
                    "field": "eco_mode",
                    "old": old,
                    "new": "eco" if enabled else "general",
                }
            ],
        )

    async def async_set_auto_eco(self) -> None:
        """Put the inverter back into fully automatic ECO/Time-of-Use mode.

        Turns ECO work mode on (when it is not already) and re-enables the
        automatic re-check, so the integration keeps the plan optimal on its own.
        """
        self.auto_replan_enabled = True
        self.planner_manual_mode = "auto"
        self.planner_manual_resume_at = None
        if self._plan is not None:
            self._plan["planner_manual_mode"] = "auto"
            self._plan["planner_manual_resume_at"] = None
            self._plan["auto_replan_enabled"] = True
            self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        if self.data.get("work_mode") != ECO_WORK_MODE:
            await self.async_set_eco(True)
        self._publish(self.data)
        self._record(
            "mode",
            reason=self._t("log.auto_eco"),
        )

    async def async_set_manual_override(self) -> None:
        """Pause the automatic re-check and leave the windows as they are.

        The windows already on the inverter keep running in ECO mode; only the
        quarter-hour re-check stops, so manual edits are not overwritten. Press
        Auto/ECO mode to resume the automation.
        """
        self.auto_replan_enabled = False
        self.planner_manual_mode = "permanent"
        self.planner_manual_resume_at = None
        if self._plan is not None:
            self._plan["planner_manual_mode"] = "permanent"
            self._plan["planner_manual_resume_at"] = None
            self._plan["auto_replan_enabled"] = False
            self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        self._cancel_plan_retries()
        self._publish(self.data)
        self._record(
            "mode",
            reason=self._t("log.manual_override"),
        )

    async def async_remove_schedule(self) -> None:
        """Leave Time-of-Use entirely and hand control back to the user.

        Pauses the re-check, empties tomorrow's staged plan so the 23:59 job
        cannot re-arm it, and writes four empty windows through the validated
        path. An empty plan also sets general work mode, so the battery covers
        the house load until Auto/ECO mode is pressed again.
        """
        reason = "24 hour self consumption mode"
        self.auto_replan_enabled = False
        self._cancel_plan_retries()
        await self.async_stage_tomorrow([], reason=reason)
        await self.async_set_windows([], reason=reason)
        if not self.write_blocked:
            self._record("mode", reason=self._t("log.remove_schedule"))

    def _manual_window(self) -> int:
        """The window the manual charge/discharge buttons flip."""
        value = int(self._option(CONF_MANUAL_WINDOW, DEFAULT_MANUAL_WINDOW))
        return value if value in WINDOWS else DEFAULT_MANUAL_WINDOW

    def _window_power_percent(self) -> int:
        """The power percentage the planner and the manual buttons write."""
        value = int(self._option(CONF_WINDOW_POWER, DEFAULT_WINDOW_POWER))
        return max(1, min(100, value))

    def manual_mode(self) -> str:
        """The manual window's direction: ``charge``, ``discharge`` or ``off``."""
        window = self.data.get("windows", {}).get(self._manual_window())
        return window.mode if window is not None else "off"

    async def async_set_manual_mode(self, mode: str) -> None:
        """Point the manual window at charge or discharge (or switch it off).

        The manual buttons only flip the direction of one window; its start, stop
        and days are left exactly as the user set them. The automatic re-check is
        paused at the same time, so it cannot undo the manual choice. Pressing the
        button of the mode that is already running turns the window off again.
        """
        number = self._manual_window()
        if mode == self.manual_mode():
            mode = "off"
        power = self._window_power_percent()
        signed = 0 if mode == "off" else (power if mode == "discharge" else -power)
        self.auto_replan_enabled = False
        self._cancel_plan_retries()
        await self.async_set_window_power(
            number,
            signed,
            action="manual_mode",
            reason=self._t(f"log.manual_{mode}", n=number, power=power),
        )

    def _battery_power_kw(self, entity_id: str) -> float | None:
        """Absolute battery power in kW from the configured sensor."""
        state = self._state(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        try:
            value = abs(float(state.state))
        except (TypeError, ValueError):
            return None
        if state.attributes.get("unit_of_measurement") == "W":
            value /= 1000.0
        return value

    async def _measure_calibration_point(
        self, number: int, percent: int, direction: int, entity_id: str, previous: float
    ) -> tuple[float, float]:
        """Write one power percentage and wait for the inverter to settle."""
        signed = direction * percent
        await self.async_set_window_power(
            number,
            signed,
            action="calibration",
            reason=self._t("log.calibration_point", percent=percent),
        )
        start = time.monotonic()
        last = previous
        stable = 0
        first_change: float | None = None
        while time.monotonic() - start < _CALIBRATION_SETTLE_SECONDS:
            await asyncio.sleep(_CALIBRATION_POLL_SECONDS)
            value = self._battery_power_kw(entity_id)
            if value is None:
                continue
            if first_change is None and abs(value - previous) >= _CALIBRATION_CHANGE_KW:
                first_change = time.monotonic() - start
            stable = stable + 1 if abs(value - last) <= _CALIBRATION_STABLE_KW else 0
            last = value
            if stable >= _CALIBRATION_STABLE_READINGS:
                break
        elapsed = first_change if first_change is not None else time.monotonic() - start
        return last, elapsed

    async def async_set_calibration_mode(self, mode: str) -> None:
        """Switch between measured values and asking for the one-time test."""
        self.calibration_mode = mode
        self._publish(self.data)

    async def async_run_charge_calibration(self) -> dict[str, Any]:
        """Sweep window power 0..100%, store the curve and return the summary.

        This writes to the inverter and is only called from an explicit button,
        an automation, or an install that chose "test now". A stored file for
        this inverter is never overwritten: the test runs once by design.
        """
        if self.write_blocked:
            raise HomeAssistantError(self._t("error.calibration_blocked"))
        stored = await self.hass.async_add_executor_job(
            load_calibration, self.calibration_path
        )
        if stored is not None:
            self._apply_calibration(stored)
            return self.charge_control_summary()

        entity_id = str(
            self._option(CONF_CALIBRATION_POWER_ENTITY, DEFAULT_CALIBRATION_POWER_ENTITY)
        )
        if self._state(entity_id) is None:
            raise HomeAssistantError(
                self._t("error.calibration_entity_missing", entity=entity_id)
            )

        number = self._manual_window()
        original_window = replace(self._window(number))
        original_work_mode = self.data.get("work_mode")
        charge_samples: dict[int, float] = {}
        discharge_samples: dict[int, float] = {}
        response_times: list[float] = []
        try:
            if original_work_mode != ECO_WORK_MODE:
                await self.async_set_eco(True)
            await self.async_set_window_time(number, "start", dt.time(0, 0))
            await self.async_set_window_time(number, "stop", dt.time(23, 59))
            await self.async_set_window_days(number, "all")
            for direction, samples in ((-1, charge_samples), (1, discharge_samples)):
                previous = self._battery_power_kw(entity_id) or 0.0
                for percent in TEST_POINTS:
                    value, elapsed = await self._measure_calibration_point(
                        number, percent, direction, entity_id, previous
                    )
                    samples[percent] = round(value, 4)
                    response_times.append(elapsed)
                    previous = value
        finally:
            try:
                await self._write_verified(self._registers_for({number: original_window}))
                if original_work_mode is not None and original_work_mode != ECO_WORK_MODE:
                    await self.async_set_eco(False)
            except Exception:  # pragma: no cover - keep the restore attempt visible
                _LOGGER.exception("Could not restore the inverter after the power test")

        kw_per_percent = float(
            self._option(CONF_KW_PER_PERCENT, DEFAULT_KW_PER_PERCENT)
        )
        cap_percent = int(
            self._option(CONF_CALIBRATION_CAP_PERCENT, DEFAULT_CALIBRATION_CAP_PERCENT)
        )
        record = {
            "inverter_type": str(self._option(CONF_INVERTER_TYPE, DEFAULT_INVERTER_TYPE) or ""),
            "serial_number": str(
                self._option(CONF_INVERTER_SERIAL, DEFAULT_INVERTER_SERIAL)
                or self.config_entry.data[CONF_HOST]
            ),
            "measured_at": dt.datetime.now(dt.UTC).astimezone().isoformat(timespec="seconds"),
            "response_seconds": round(
                sum(response_times) / len(response_times) if response_times else 0.0, 2
            ),
            "charge_kw_by_percent": curve_from_samples(
                charge_samples, kw_per_percent, cap_percent
            ),
            "discharge_kw_by_percent": curve_from_samples(
                discharge_samples, kw_per_percent, cap_percent
            ),
            "planning": {
                "kw_per_percent": kw_per_percent,
                "cap_percent": cap_percent,
                "grid_limit_kw": self._grid_limit(),
            },
        }
        await self.hass.async_add_executor_job(
            save_calibration, self.calibration_path, record
        )
        self._apply_calibration(record)
        self._record("calibration", reason=self._t("log.calibration"))
        return self.charge_control_summary()

    def _apply_calibration(self, record: Mapping[str, Any]) -> None:
        """Use a measurement (from disk or the just-finished sweep)."""
        self.charge_curve = list(record["charge_kw_by_percent"])
        self.discharge_curve = list(record["discharge_kw_by_percent"])
        self.calibration_source = "measured"
        self.calibration_measured_at = record.get("measured_at")
        self.calibration_response_seconds = float(record.get("response_seconds") or 0)
        self.calibration_mode = CALIBRATION_MODE_ASSUMED
        self._publish(self.data)

    # -- cheapest hours ----------------------------------------------------

    def _option(self, key: str, default: Any) -> Any:
        if key in self._settings:
            return self._settings[key]
        if key in self.config_entry.options:
            return self.config_entry.options[key]
        # Installation choices (language, inverter identity, calibration mode)
        # live in the entry data until the user changes them in the options.
        return self.config_entry.data.get(key, default)

    def setting_value(self, key: str) -> float | str:
        """Current value of an editable setting, in the entity's unit."""
        default = self.SETTING_DEFAULTS.get(key)
        stored = self._option(key, default)
        if isinstance(stored, str):
            return stored
        if stored is None:
            return 0.0
        scale = self.SETTING_SCALE.get(key, 1.0)
        return float(stored) / scale

    async def async_stage_setting(self, key: str, value: float | str) -> None:
        """Hold an edit until Apply; do not touch the stored options yet."""
        if isinstance(value, str):
            self._settings[key] = value
        else:
            self._settings[key] = float(value) * self.SETTING_SCALE.get(key, 1.0)
        self.async_update_listeners()

    async def async_apply_settings(self, values: Mapping[str, Any] | None = None) -> None:
        """Write staged conditions and service fields into the options once."""
        staged = dict(self._settings)
        staged.update(values or {})
        if not staged:
            return
        options = dict(self.config_entry.options)
        options.update(staged)
        self._settings.clear()
        self.hass.config_entries.async_update_entry(self.config_entry, options=options)
        self.async_update_listeners()
        if CONF_PROFILE_DAYS in staged:
            self.hass.async_create_task(self.async_refresh_profile())

    async def async_revert_settings(self) -> None:
        """Restore the default conditions."""
        self._settings.clear()
        options = dict(self.config_entry.options)
        options.update(self.SETTING_DEFAULTS)
        self.hass.config_entries.async_update_entry(self.config_entry, options=options)
        self.async_update_listeners()

    def _log_size(self) -> int:
        """How many activity-log entries to keep (newest first)."""
        value = int(self._option(CONF_LOG_SIZE, DEFAULT_LOG_SIZE))
        return max(0, min(MAX_LOG_SIZE, value))

    def _min_cell_voltage(self) -> int:
        """The cell voltage (mV) below which the automation must stop."""
        value = float(self._option(CONF_MIN_CELL_VOLTAGE, DEFAULT_MIN_CELL_VOLTAGE))
        # Accept volts (e.g. 3.15) or mV (e.g. 3150)
        if value <= 10:
            value = value * 1000
        value = int(value)
        # Upgrade old default (3020mV) to safer 3150mV danger-zone threshold.
        if value <= 3020:
            value = 3150
        return max(0, value)

    @property
    def min_cell_voltage_threshold(self) -> int:
        """The configured low-cell stop threshold, in mV."""
        return self._min_cell_voltage()

    def _power_settings(
        self, overrides: Mapping[str, Any]
    ) -> tuple[float, float]:
        """Effective charge/discharge power derived from inverter+battery settings."""

        def setting(key: str, default: Any) -> Any:
            if key in overrides and overrides[key] is not None:
                return overrides[key]
            return self._option(key, default)

        inverter_count = max(1, int(float(setting(CONF_INVERTER_COUNT, DEFAULT_INVERTER_COUNT))))
        battery_count = max(1, int(float(setting(CONF_BATTERY_COUNT, DEFAULT_BATTERY_COUNT))))
        inv_charge = max(0.0, float(setting(CONF_INVERTER_CHARGE_KW, DEFAULT_INVERTER_CHARGE_KW)))
        inv_discharge = max(0.0, float(setting(CONF_INVERTER_DISCHARGE_KW, DEFAULT_INVERTER_DISCHARGE_KW)))
        bat_charge = max(0.0, float(setting(CONF_BATTERY_CHARGE_KW, DEFAULT_BATTERY_CHARGE_KW)))
        bat_discharge = max(0.0, float(setting(CONF_BATTERY_DISCHARGE_KW, DEFAULT_BATTERY_DISCHARGE_KW)))

        legacy = setting(CONF_POWER_KW, None)
        if legacy is not None and CONF_INVERTER_CHARGE_KW not in self.config_entry.options:
            inv_charge = inv_discharge = max(0.0, float(legacy))

        # Coupled batteries share one connection => combined battery power limited to one battery string.
        # Separate phases/connections => each battery/phase can contribute its own power.
        coupled = str(setting(CONF_BATTERY_COUPLED, DEFAULT_BATTERY_COUPLED))
        # shared/coupled on one connection => one battery string limit; separate phases/connections => sum.
        battery_factor = battery_count if coupled in ("separate", "split", "separate_phases") else 1

        # Inverter rated power capped by configured usable % (GoodWe: 10kW * 70% = 7kW).
        rated = max(0.0, float(setting(CONF_INVERTER_RATED_KW, DEFAULT_INVERTER_RATED_KW)))
        cap_percent = max(1.0, min(100.0, float(setting(CONF_CALIBRATION_CAP_PERCENT, DEFAULT_CALIBRATION_CAP_PERCENT))))
        inverter_cap_kw = rated * cap_percent / 100.0 if rated > 0 else curve_value(self.charge_curve, 100)

        grid = self._grid_limit()
        charge = min(
            inv_charge * inverter_count,
            bat_charge * battery_factor,
            inverter_cap_kw * inverter_count,
            curve_value(self.charge_curve, 100),
            grid,
        )
        discharge = min(
            inv_discharge * inverter_count,
            bat_discharge * battery_factor,
            inverter_cap_kw * inverter_count,
            curve_value(self.discharge_curve, 100),
            grid,
        )
        return (charge, discharge)

    def _state(self, entity_id: str) -> State | None:
        return self.hass.states.get(entity_id) if entity_id else None

    def _resolve_price_entity(self, entity_id: str) -> str:
        if self._state(entity_id) is not None:
            return entity_id
        for st in self.hass.states.async_all("sensor"):
            attrs = st.attributes or {}
            if attrs.get("prices") or attrs.get("raw_today") or attrs.get("prices_today"):
                eid = str(st.entity_id)
                if "price" in eid or "tibber" in eid or "enerprice" in eid or "nordpool" in eid:
                    return eid
        return entity_id

    def _price_slots(self, entity_id: str) -> list:
        entity_id = self._resolve_price_entity(entity_id)
        state = self._state(entity_id)
        if state is None:
            raise HomeAssistantError(
                self._t("error.price_entity_missing", entity=entity_id)
            )
        attributes = state.attributes
        raw = attributes.get("prices")
        if not raw:
            raw = list(attributes.get("prices_today") or []) + list(
                attributes.get("prices_tomorrow") or []
            )
        if not raw:
            # Nordpool style.
            raw = list(attributes.get("raw_today") or []) + list(
                attributes.get("raw_tomorrow") or []
            )
        raw = visible_slots(raw, dt.datetime.now(dt.UTC).astimezone())
        slots = slots_from_prices(raw)
        if not slots:
            raise HomeAssistantError(
                self._t("error.price_entity_no_forecast", entity=entity_id)
            )
        return self._apply_export_prices(slots)

    def _with_tomorrow_estimate(self, slots: list) -> list:
        """If tomorrow prices are missing, clone today's prices as estimate."""
        if not slots:
            return slots
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        has_tomorrow = any(getattr(s.time, "date", lambda: None)() == tomorrow for s in slots)
        if has_tomorrow:
            return slots
        today_slots = [s for s in slots if getattr(s.time, "date", lambda: None)() == today]
        if not today_slots:
            return slots
        est = list(slots)
        for s in today_slots:
            t = s.time + dt.timedelta(days=1)
            est.append(type(s)(time=t, price=s.price, export_price=getattr(s, "export_price", None)))
        return est

    def _pricing_switchover_date(self) -> dt.date | None:
        raw = str(self._option(CONF_PRICING_SWITCHOVER_DATE, "") or "").strip() or str(
            self._option(CONF_SALDERING_END_DATE, DEFAULT_SALDERING_END_DATE) or ""
        ).strip()
        if not raw:
            return None
        try:
            return dt.date.fromisoformat(raw)
        except ValueError:
            return None

    def _saldering_active(self, when: dt.datetime | None = None) -> bool:
        """True when saldering/this-year pricing applies (before switchover date)."""
        end = self._pricing_switchover_date()
        if end is None:
            return True
        now = when or dt.datetime.now(dt.UTC).astimezone()
        return now.date() < end

    def _pricing_profile(self, when: dt.datetime | None = None) -> dict[str, float | str | bool]:
        sw = self._pricing_switchover_date()
        now = when or dt.datetime.now(dt.UTC).astimezone()
        next_year = sw is not None and now.date() >= sw
        if next_year:
            import_fee = float(self._option(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH) or 0)
            export_fee = float(self._option(CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH) or 0)
            sell_fee = float(self._option(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH) or 0)
            network = float(self._option(CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR, DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR) or 0)
            supplier = float(self._option(CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR, DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR) or 0)
        else:
            import_fee = float(self._option(CONF_IMPORT_FEE_PER_KWH, DEFAULT_IMPORT_FEE_PER_KWH) or 0)
            export_fee = float(self._option(CONF_EXPORT_FEE_PER_KWH, DEFAULT_EXPORT_FEE_PER_KWH) or 0)
            sell_fee = float(self._option(CONF_SELL_FEE_PER_KWH, DEFAULT_SELL_FEE_PER_KWH) or 0)
            network = float(self._option(CONF_NETWORK_MONTHLY_EUR, DEFAULT_NETWORK_MONTHLY_EUR) or 0)
            supplier = float(self._option(CONF_SUPPLIER_MONTHLY_EUR, DEFAULT_SUPPLIER_MONTHLY_EUR) or 0)
        return {
            "next_year": next_year,
            "import_fee_per_kwh": import_fee,
            "export_fee_per_kwh": export_fee,
            "sell_fee_per_kwh": sell_fee,
            "network_monthly_eur": network,
            "supplier_monthly_eur": supplier,
        }

    def _apply_export_prices(self, slots: list) -> list:
        """Apply import/export tariff adjustments and optional export price source.

        TODO(tax): 2027 Zonneplan-methode is approximated as on/off export-tax penalty.
        Real correction is supplier settlement (battery in/out vs smart meter volumes).
        Also wire periodic CSV export writer (see AGENTS.md TODO).

        Uses this-year config before switchover date and next-year config on/after it.
        Export comes from export price entity when configured, otherwise mirrors import
        (saldering) or mirrors import + post-saldering adjustment after switchover.
        """
        from .optimizer import PriceSlot as _PS

        post_adj = float(self._option(CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH, DEFAULT_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH) or 0)
        tax_this = float(self._option(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH) or 0)
        tax_next = float(self._option(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH) or 0)
        vat = float(self._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT) or 0)
        net_exporter = bool(self._option(CONF_NET_EXPORTER, DEFAULT_NET_EXPORTER))
        zonneplan_method = bool(self._option(CONF_ZONNEPLAN_METHOD, DEFAULT_ZONNEPLAN_METHOD))

        export_entity = str(self._option(CONF_EXPORT_PRICE_ENTITY, "") or "").strip()
        by_time: dict[str, float] = {}
        if export_entity:
            state = self._state(export_entity)
            if state is not None:
                attrs = state.attributes
                raw = attrs.get("prices") or list(attrs.get("prices_today") or []) + list(attrs.get("prices_tomorrow") or []) or list(attrs.get("raw_today") or []) + list(attrs.get("raw_tomorrow") or [])
                by_time = {s.time: s.price for s in slots_from_prices(raw)}

        sw = self._pricing_switchover_date()
        out = []
        for s in slots:
            when = s.time
            if not isinstance(when, dt.datetime):
                try:
                    when = dt.datetime.fromisoformat(str(when))
                except Exception:
                    when = dt.datetime.now(dt.UTC).astimezone()
            next_year = sw is not None and when.date() >= sw
            prof = self._pricing_profile(when)
            import_fee = float(prof["import_fee_per_kwh"])
            export_fee = float(prof["export_fee_per_kwh"])
            sell_fee = float(prof["sell_fee_per_kwh"])
            import_price = float(s.price) + import_fee
            export_base = by_time.get(s.time)
            if export_base is None:
                export_base = float(s.price)
                if next_year:
                    # Zonneplan method (2027+): supplier corrects double energy tax for
                    # grid-charged battery energy exported back; no post-saldering tax penalty.
                    if zonneplan_method and post_adj == 0:
                        adj = 0.0
                    else:
                        adj = post_adj if post_adj != 0 else (-(tax_next * (1 + vat / 100)) if tax_next > 0 else 0.0)
                    export_base += adj
                elif net_exporter and tax_this > 0:
                    # 2026 net exporter surplus: no energy tax (+ BTW on it) refund (jeroen.nl salderen rules)
                    export_base += -(tax_this * (1 + vat / 100))
            export_price = float(export_base) + export_fee - sell_fee
            out.append(_PS(s.time, import_price, export_price))
        return out

    def _tibber_slots(self) -> list:
        """The Tibber prices this integration fetched itself, as price slots.

        Uses the dedicated price coordinator's data rather than the price sensor,
        so the choice keeps working even when the sensor entity is disabled.
        """
        coordinator = self.price_coordinator
        records = (coordinator.data or {}).get("prices") if coordinator else None
        if not records:
            raise HomeAssistantError(self._t("error.tibber_not_fetched"))
        records = visible_slots(records, dt.datetime.now(dt.UTC).astimezone())
        slots = slots_from_prices(records)
        if not slots:
            raise HomeAssistantError(self._t("error.tibber_no_values"))
        return self._apply_export_prices(slots)

    def _apply_reference_price_slots(self, slots: list, ref_slots: list) -> list:
        """Replace today/tomorrow price slots with reference-day slots shifted to those days."""
        if not ref_slots:
            return slots
        from .optimizer import PriceSlot
        now = dt.datetime.now(dt.UTC).astimezone()
        tomorrow = (now + dt.timedelta(days=1)).date()
        today = now.date()
        ref_day = ref_slots[0].time.astimezone(now.tzinfo).date()
        out = [s for s in slots if s.time.astimezone(now.tzinfo).date() not in (today, tomorrow)]
        for target_day in (today, tomorrow):
            for s in ref_slots:
                t = s.time.astimezone(now.tzinfo)
                shifted = t if ref_day == target_day else t.replace(year=target_day.year, month=target_day.month, day=target_day.day)
                out.append(PriceSlot(shifted, float(s.price), float(s.export_price if s.export_price is not None else s.price)))
        out.sort(key=lambda x: x.time)
        return out

    def _pv_profile_for_reference_date(self, date_str: str) -> dict[dt.datetime, float] | None:
        """Build a per-slot PV yield profile (kWh per 15 min) from recorder history."""
        try:
            day = dt.date.fromisoformat(str(date_str)[:10])
        except Exception:
            return None
        start = dt.datetime.combine(day, dt.time.min).astimezone()
        end = start + dt.timedelta(days=1)
        cfg = self._option(CONF_PV_POWER_ENTITY, DEFAULT_PV_POWER_ENTITY)
        configured = cfg if isinstance(cfg, list) else [cfg]
        candidates = list(configured) + [
            "sensor.envoy_122017039973_lifetime_energy_production",
            "sensor.total_pv_generation",
            "sensor.solaredge_lifetime_energy",
            "sensor.pv_power", "sensor.goodwe_pv_power", "sensor.solaredge_current_power", "sensor.solaredge_ac_power",
        ]
        for st in self.hass.states.async_all("sensor"):
            eid = str(st.entity_id or "")
            if "envoy" in eid and ("current_power_production" in eid or "lifetime_energy_production" in eid):
                candidates.append(eid)
        seen = set()
        total = [0.0] * 96
        used = False
        for ent in candidates:
            ent = str(ent or "")
            if not ent or ent in seen:
                continue
            seen.add(ent)
            st_obj = self._state(ent)
            unit = str((getattr(st_obj, "attributes", None) or {}).get("unit_of_measurement") or "").lower()
            is_energy = unit in ("kwh", "wh", "mwh")
            if is_energy:
                try:
                    from homeassistant.components.recorder.statistics import statistics_during_period
                    stats = statistics_during_period(self.hass, start, end, {ent}, "hour", None, {"change"})
                    rows = stats.get(ent, []) or []
                except Exception:
                    rows = []
                if not rows:
                    continue
                buckets = [0.0] * 96
                ent_used = False
                for r in rows:
                    ts = r.get("start")
                    if ts is None:
                        continue
                    if isinstance(ts, (int, float)):
                        t = dt.datetime.fromtimestamp(ts, tz=dt.UTC).astimezone()
                    elif isinstance(ts, dt.datetime):
                        t = ts.astimezone() if ts.tzinfo else ts.replace(tzinfo=dt.UTC).astimezone()
                    else:
                        continue
                    change = r.get("change")
                    if change is None:
                        continue
                    kwh = float(change)
                    if unit == "wh":
                        kwh = kwh / 1000.0
                    elif unit == "mwh":
                        kwh = kwh * 1000.0
                    hour = t.hour
                    for q in range(4):
                        idx = hour * 4 + q
                        if 0 <= idx < 96:
                            buckets[idx] += max(0.0, kwh) / 4.0
                            ent_used = True
                if ent_used:
                    used = True
                    for i in range(96):
                        total[i] += buckets[i]
                continue
            try:
                from homeassistant.components.recorder.history import state_changes_during_period
                states = state_changes_during_period(self.hass, start, end, ent, no_attributes=True).get(ent.lower(), [])
            except Exception:
                states = []
            if not states:
                continue
            buckets = [0.0] * 96
            counts = [0] * 96
            for st in states:
                try:
                    v = float(st.state)
                except Exception:
                    continue
                when = st.last_changed
                if when is None:
                    continue
                if when.tzinfo is None:
                    when = when.replace(tzinfo=dt.UTC)
                when = when.astimezone()
                idx = min(95, (when.hour * 60 + when.minute) // 15)
                buckets[idx] += max(0.0, v)
                counts[idx] += 1
            if not any(counts):
                continue
            avg = [(buckets[i] / counts[i]) if counts[i] else 0.0 for i in range(96)]
            is_w = unit == "w"
            is_kw = unit == "kw"
            if is_w or ((not is_kw) and max(avg) > 100):
                avg = [v / 1000.0 * 0.25 for v in avg]  # W -> kWh/15min
            else:
                avg = [v * 0.25 for v in avg]  # kW -> kWh/15min
            if any(v > 0 for v in avg):
                used = True
                for i in range(96):
                    total[i] += avg[i]
        if used:
            base = start
            return {(base + dt.timedelta(minutes=15*i)).replace(second=0, microsecond=0): total[i] for i in range(96)}
        return None

    def _load_profile_for_reference_date(self, date_str: str) -> list[float] | None:
        """Build a 96-slot kW load profile from recorder history for a reference date."""
        try:
            day = dt.date.fromisoformat(str(date_str)[:10])
        except Exception:
            return None
        start = dt.datetime.combine(day, dt.time.min).astimezone()
        end = start + dt.timedelta(days=1)
        candidates = ['sensor.house_consumption', 'sensor.home_consumption']
        seen = set()
        for ent in candidates:
            if not ent or ent in seen:
                continue
            seen.add(ent)
            try:
                from homeassistant.components.recorder.history import state_changes_during_period
                states = state_changes_during_period(self.hass, start, end, ent, no_attributes=True).get(ent.lower(), [])
            except Exception:
                states = []
            rows = []
            for st in states:
                try:
                    v = float(st.state)
                except Exception:
                    continue
                when = st.last_changed
                if when is None:
                    continue
                if when.tzinfo is None:
                    when = when.replace(tzinfo=dt.UTC)
                rows.append((when.astimezone(), v))
            if not rows:
                continue
            buckets = [0.0] * 96
            counts = [0] * 96
            for when, v in rows:
                idx = min(95, (when.hour * 60 + when.minute) // 15)
                buckets[idx] += max(0.0, v)
                counts[idx] += 1
            out = [(buckets[i] / counts[i]) if counts[i] else 0.0 for i in range(96)]
            if (sum(out) / 96) > 50:  # values look like W
                out = [v / 1000.0 for v in out]
            if any(v > 0 for v in out):
                return out
        return None

    def _price_slots_for_reference_date(self, entity_id: str, date_str: str) -> list:
        """Build price slots from recorder history for a reference date."""
        try:
            day = dt.date.fromisoformat(str(date_str)[:10])
        except Exception:
            return []
        start = dt.datetime.combine(day, dt.time.min).astimezone()
        end = start + dt.timedelta(days=1)

        def _load(ent):
            try:
                from homeassistant.components.recorder.history import state_changes_during_period
                states = state_changes_during_period(self.hass, start, end, ent, no_attributes=True).get(ent.lower(), [])
            except Exception:
                return []
            raw = []
            for st in states:
                try:
                    v = float(st.state)
                except Exception:
                    continue
                when = st.last_changed
                if when is None:
                    continue
                if when.tzinfo is None:
                    when = when.replace(tzinfo=dt.UTC)
                when = when.astimezone()
                when = when.replace(minute=(when.minute // 15) * 15, second=0, microsecond=0)
                raw.append({"time": when.isoformat(), "price": v})
            if not raw:
                return []
            dedup = {}
            for r in raw:
                dedup[r["time"]] = r
            raw = list(dedup.values())
            from .optimizer import slots_from_prices
            return slots_from_prices(raw)

        candidates = [entity_id]
        for st in self.hass.states.async_all("sensor"):
            eid = st.entity_id
            if eid in candidates:
                continue
            if "price" in eid or "nordpool" in eid or "tibber" in eid or "entsoe" in eid:
                candidates.append(eid)
        best = []
        for ent in candidates:
            slots = _load(ent)
            if len(slots) > len(best):
                best = slots
            if len(best) >= 80:
                return best
        return best

    def _price_slots_for(self, overrides: Mapping[str, Any]) -> list:
        """The forecast slots for the configured price source.

        ``price_source`` picks between an existing price entity (ENTSO-e/Nordpool
        style, the default) and the Tibber prices the integration fetches itself.
        """
        source = overrides.get(CONF_PRICE_SOURCE) or self._option(
            CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE
        )
        entity = overrides.get(CONF_PRICE_ENTITY) or self._option(
            CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY
        )
        if source == PRICE_SOURCE_TIBBER:
            try:
                slots = self._tibber_slots()
            except HomeAssistantError:
                # Tibber missing/empty still leaves the ENTSO-e price entity usable.
                slots = self._price_slots(entity)
        else:
            slots = self._price_slots(entity)
        slots = self._with_tomorrow_estimate(slots)
        ref_slots = overrides.get("_price_slots_override")
        if ref_slots:
            slots = self._apply_reference_price_slots(slots, list(ref_slots))
        return slots

    async def _async_refresh_tibber_prices(self) -> None:
        """Fetch prices on demand if the Tibber coordinator is still empty.

        Tibber can load after us on a cold start; without this the planner would
        silently fall back to a price entity that has no data either.
        """
        prices = self.price_coordinator
        if prices is None or (prices.data or {}).get("prices"):
            return
        await prices.async_refresh()

    def _soc_reserve_adjustment(self) -> float:
        """Extra reserve above GoodWe BMS reserve (danger zone)."""
        danger = float(self._option(CONF_MIN_SOC, DEFAULT_MIN_SOC) or 20)
        bms_reserve = 20.0
        dod = self._float_state("number.goodwe_depth_of_discharge_on_grid", None)
        if dod is not None and 0 < float(dod) <= 100:
            bms_reserve = max(0.0, 100.0 - float(dod))
        return max(0.0, danger - bms_reserve)

    def _planning_soc(self, raw_soc: float | None) -> float | None:
        if raw_soc is None:
            return None
        adj = self._soc_reserve_adjustment()
        return max(0.0, min(100.0, float(raw_soc) - adj))

    def _float_state(self, entity_id: str, default: float) -> float:
        state = self._state(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return default
        try:
            return float(state.state)
        except (TypeError, ValueError):
            return default

    def _plan_cheapest_hours(
        self, overrides: Mapping[str, Any] | None = None
    ) -> Plan:
        """Work out the cheapest charging / most expensive discharging hours.

        Pure computation: it reads the configured price/SoC/PV entities and
        returns the plan (with the reasoning behind every window), but never
        touches the inverter. Both the ``set_cheapest_hours`` and
        ``calculate_cheapest_hours`` services are built on this.
        """
        overrides = overrides or {}

        def setting(key: str, default: Any) -> Any:
            if key in overrides and overrides[key] is not None:
                return overrides[key]
            return self._option(key, default)

        # Prefer configured SOC entity; default is inverter SOC.
        soc_entity = str(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY) or DEFAULT_SOC_ENTITY)
        pv_entity = setting(CONF_PV_ENTITY, DEFAULT_PV_ENTITY)
        battery_count = int(float(setting(CONF_BATTERY_COUNT, DEFAULT_BATTERY_COUNT)))
        battery_capacity = float(setting(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH))
        capacity_kwh = max(0.0, battery_count * battery_capacity)
        if CONF_CAPACITY_KWH in overrides and overrides[CONF_CAPACITY_KWH] is not None:
            capacity_kwh = float(overrides[CONF_CAPACITY_KWH])
        charge_kw, discharge_kw = self._power_settings(overrides)
        standby_kw = self._standby_setting(overrides)
        export_hours = setting(CONF_EXPORT_HOURS, DEFAULT_EXPORT_HOURS)
        export_min_spread = float(
            setting(CONF_EXPORT_MIN_SPREAD, DEFAULT_EXPORT_MIN_SPREAD)
        )
        target_soc = float(setting(CONF_TARGET_SOC, DEFAULT_TARGET_SOC))
        min_soc = max(20.0, float(setting(CONF_MIN_SOC, DEFAULT_MIN_SOC)))
        # Protect against emptying on expensive hours when near-empty.
        cell_v = self.data.get("min_cell_voltage")
        cell_spread = self.data.get("cell_spread")
        soc_now_raw = self._float_state(soc_entity, target_soc)
        soc_adjust = self._soc_reserve_adjustment()
        soc_now = max(0.0, min(100.0, soc_now_raw - soc_adjust))
        # LFP BMS can report unusable remaining capacity near empty; when cell-protection
        # is active, treat remaining usable battery as 0.
        if str(self._option(CONF_BATTERY_CHEMISTRY, DEFAULT_BATTERY_CHEMISTRY)) == BATTERY_CHEMISTRY_LFP and getattr(self, '_cell_guard_active', False):
            soc_now = min(soc_now, min_soc)
        threshold_mv = self._min_cell_voltage()
        critical_cell = cell_v is not None and cell_v <= 3000
        low_cell = cell_v is not None and cell_v <= threshold_mv
        if low_cell or (cell_spread is not None and cell_spread >= 150 and (cell_v or 9999) < 3300) or soc_now <= 5:
            min_soc = max(min_soc, target_soc)  # hold reserve, no discharge below current target
        pv_factor = float(setting(CONF_PV_FACTOR, DEFAULT_PV_FACTOR))
        rte = float(setting(CONF_RTE, DEFAULT_RTE))
        battery_cost_per_kwh = float(
            setting(
                CONF_BATTERY_COST_PER_KWH, DEFAULT_BATTERY_COST_PER_KWH
            )
        )
        charge_windows = int(setting(CONF_CHARGE_WINDOWS, DEFAULT_CHARGE_WINDOWS))
        discharge_windows = int(
            setting(CONF_DISCHARGE_WINDOWS, DEFAULT_DISCHARGE_WINDOWS)
        )
        window_power = max(1, min(100, int(setting(CONF_WINDOW_POWER, DEFAULT_WINDOW_POWER))))

        # The optimizer scales a full-scale power by the window percentage. A
        # measured curve is not necessarily linear (GoodWe flattens above 70%),
        # so convert the curve's value at this percentage back to full scale.
        charge_kw = min(
            charge_kw, curve_value(self.charge_curve, window_power) * 100 / window_power
        )
        discharge_kw = min(
            discharge_kw,
            curve_value(self.discharge_curve, window_power) * 100 / window_power,
        )

        slots = self._price_slots_for(overrides)
        soc = self._float_state(soc_entity, target_soc)
        pv_remaining = self._float_state(pv_entity, 0.0)
        now = dt.datetime.now(dt.UTC).astimezone()
        # Plan from the current 15-min slot onward; past slots cannot be changed.
        now = now.replace(second=0, microsecond=0)
        now = now - dt.timedelta(minutes=now.minute % 15)
        pv_factor = self._pv_reliability_factor_sync(now)
        # Conservative solar: use learned forecast reliability (fallback 0.85).
        pv_credit_kwh = max(0.0, pv_remaining * pv_factor)
        # Hourly solar forecast split into 15-min segments (kWh per slot).
        pv_profile = self._pv_forecast_slots(now, slot_minutes=15)
        ov_pv = overrides.get("_pv_profile_override")
        if isinstance(ov_pv, dict) and ov_pv:
            pv_profile = ov_pv
        else:
            if pv_profile and abs(pv_factor - 1.0) > 0.001:
                pv_profile = {k: v * pv_factor for k, v in pv_profile.items()}
            lux_entity = str(self._option("pv_irradiance_entity", "") or "") or ("sensor.bresser_7in1_33868_illuminance" if self._state("sensor.bresser_7in1_33868_illuminance") else "") or ("sensor.bresser_7in1_33868_illuminance" if self._state("sensor.bresser_7in1_33868_illuminance") else "")
            if lux_entity and pv_profile:
                ratio = self._pv_irradiance_ratio_sync(now, lux_entity)
                if ratio is not None:
                    slot_now = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
                    today = now.date()
                    pv_profile = {k: (v * ratio if (k.date() == today and k >= slot_now) else v) for k, v in pv_profile.items()}
                    pv_credit_kwh = max(0.0, pv_credit_kwh * ratio)

        # The measured quarter-hour load profile replaces the flat standby when we
        # have one, so the plan follows the real daily rhythm.
        load_profile = self._load_profile_sequence()
        ov_load = overrides.get("load_profile")
        if isinstance(ov_load, list) and len(ov_load) == QUARTERS:
            load_profile = [max(0.0, float(v)) for v in ov_load]
        if load_profile is None:
            cur = self._float_state("sensor.house_consumption", None)
            if cur is not None and float(cur) > 0:
                kw = float(cur) / 1000.0 if float(cur) > 50 else float(cur)
                load_profile = [max(0.0, kw)] * QUARTERS
        # Anchor load profile to live load (keeps shape/same-temp pattern, fixes underestimation).
        live_kw = self._live_load_kw()
        if live_kw and isinstance(load_profile, list) and len(load_profile) == QUARTERS:
            qi_now = min((now.hour * 60 + now.minute) // 15, QUARTERS - 1)
            prof_now = float(load_profile[qi_now] or 0.0)
            if prof_now > 0.05:
                scale = max(0.7, min(2.5, live_kw / prof_now))
                # Scale full profile (keeps shape, incl. same-temp evening pattern) to current load level.
                for qi in range(QUARTERS):
                    load_profile[qi] = max(0.0, float(load_profile[qi]) * scale)
        elif live_kw and isinstance(load_profile, dict):
            flat = load_profile.get("flat")
            if isinstance(flat, list) and len(flat) == QUARTERS:
                qi_now = min((now.hour * 60 + now.minute) // 15, QUARTERS - 1)
                prof_now = float(flat[qi_now] or 0.0)
                if prof_now > 0.05:
                    scale = max(0.7, min(2.5, live_kw / prof_now))
                    load_profile = dict(load_profile)
                    load_profile["flat"] = [max(0.0, float(v)) * scale for v in flat]
                    tb = load_profile.get("temp_bins")
                    if isinstance(tb, dict):
                        load_profile["temp_bins"] = {k: ([max(0.0, float(v)) * scale for v in vals] if isinstance(vals, list) and len(vals) == QUARTERS else vals) for k, vals in tb.items()}
        tomorrow_start = (now + dt.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        limit = horizon_end(now)
        scope = str((overrides or {}).get("scope") or "all").lower()
        plan_start = now
        if scope == "tomorrow":
            plan_start = tomorrow_start
        elif scope == "today":
            limit = min(limit, tomorrow_start - dt.timedelta(microseconds=1))

        def build(window_slots, moment, current_soc, end):
            return build_slot_match_plan(
                window_slots,
                moment,
                soc=current_soc,
                capacity_kwh=capacity_kwh,
                charge_power_kw=charge_kw,
                discharge_power_kw=discharge_kw,
                target_soc=target_soc,
                min_soc=min_soc,
                load_profile=load_profile,
                pv_profile=pv_profile,
                standby_kw=standby_kw,
                rte=rte,
                battery_cost_per_kwh=battery_cost_per_kwh,
                export_min_spread=export_min_spread,
                pv_credit_kwh=pv_credit_kwh,
                export_hours=None if export_hours is None else float(export_hours),
                high_price_threshold=float(setting("high_price_threshold", 0.30)),
                low_spread_buffer_enabled=bool(setting("low_spread_buffer_enabled", True)),
                low_spread_buffer_threshold=float(setting("low_spread_buffer_threshold", 0.05)),
                charge_windows=charge_windows,
                discharge_windows=discharge_windows,
                power_percent=window_power,
                slot_minutes=15,
                lang=self.language,
                end=end,
            )

        # One optimisation over the whole published horizon (now to tomorrow's
        # midnight), split into the two columns the user can edit. Charging today
        # is judged against tomorrow's prices too, and the 15-minute re-check
        # keeps both columns on the minimum-cost line.
        build_start = tomorrow_start if scope == "tomorrow" else now
        build_end = min(limit, tomorrow_start - dt.timedelta(microseconds=1)) if scope == "today" else limit
        build_soc = soc
        if scope == "tomorrow":
            # Experiment mode: full tomorrow day (00:00-24:00), start SOC = end-of-today SOC.
            ov_soc = overrides.get("soc_start")
            if ov_soc is not None:
                try:
                    build_soc = max(0.0, min(100.0, float(ov_soc)))
                except Exception:
                    pass
            else:
                try:
                    pts = getattr(self, "_soc_forecast_cache", None) or []
                    for p in reversed(pts):
                        t = p[0] if isinstance(p, (list, tuple)) else None
                        if t is not None and t <= tomorrow_start:
                            build_soc = max(0.0, min(100.0, float(p[1])))
                            break
                except Exception:
                    pass
        full = build(slots, build_start, build_soc, build_end)
        pairs = list(zip(full.windows, full.reasons, strict=False))
        tomorrow_bit = day_bit(tomorrow_start)
        today_pairs = [pair for pair in pairs if not pair[0].mask & tomorrow_bit]
        tomorrow_pairs = [pair for pair in pairs if pair[0].mask & tomorrow_bit]

        def split(selected, notes):
            return Plan(
                windows=[window for window, _ in selected],
                reasons=[
                    PlanReason(number, reason.mode, reason.text)
                    for number, (_, reason) in enumerate(selected, start=1)
                ],
                notes=list(notes),
                lang=full.lang,
                export_min_spread=full.export_min_spread,
            )

        plan = split(today_pairs, full.notes)
        plan.tomorrow = (
            split(tomorrow_pairs, [self._t("plan.tomorrow_predicted_prices")])
            if tomorrow_pairs
            else Plan(lang=full.lang, notes=["24 hour self consumption mode"])
        )
        baseline = self._current_windows()
        if baseline:
            parts = [
                f"W{i} {window.start:%H:%M}\u2013{window.stop:%H:%M} "
                f"{window.signed_power:+d}% ({window.days})"
                for i, window in enumerate(baseline, start=1)
                if window.enabled and window.signed_power
            ]
            plan.notes.append(
                self._t("plan.baseline_read", windows="; ".join(parts) if parts else self._t("plan.all_windows_off"))
            )

        chosen = (self._trust or {}).get("chosen")
        if chosen:
            accuracy = (
                (self._trust.get("sources") or {})
                .get(chosen, {})
                .get("accuracy")
            )
            note = self._t(
                "plan.trust_chosen_accuracy"
                if accuracy is not None
                else "plan.trust_chosen",
                source=chosen,
                accuracy=accuracy,
            )
        else:
            note = self._t("plan.trust_none")
        note += self._profile_temp_note()
        plan.notes.append(note)
        availability = self.price_availability()
        plan.notes.append(
            self._t(
                "plan.prices_available"
                if availability["tomorrow_available"]
                else "plan.prices_unavailable"
            )
        )
        # shortcut: when cell is below the safe margin, force a charge window so
        # the battery is not left empty overnight (economic skip must not override safety).
        if (critical_cell or low_cell) and soc_now < target_soc:
            has_charge = any(w.enabled and w.mode == "charge" for w in plan.windows)
            if not has_charge:
                now = dt.datetime.now().astimezone()
                today = day_bit(now)
                charge_window = TouWindow(
                    start=dt.time(0, 0),
                    stop=dt.time(23, 59),
                    mode="charge",
                    power=100,
                    days=mask_to_days(today),
                )
                plan.windows.insert(0, charge_window)
                plan.reasons.insert(
                    0,
                    PlanReason(
                        1,
                        "charge",
                        self._t("plan.critical_cell_charge", voltage=cell_v, threshold=threshold_mv),
                    ),
                )
                plan.reasons = [
                    PlanReason(i, r.mode, r.text) for i, r in enumerate(plan.reasons, start=1)
                ]
                plan.notes.insert(
                    0, self._t("plan.critical_cell_charge", voltage=cell_v, threshold=threshold_mv)
                )
                plan.windows = plan.windows[: len(WINDOWS)]

        if not plan.windows:
            plan.notes.insert(0, "24 hour self consumption mode")
        sr, ss = self._sun_rise_set(now)
        _LOGGER.info(
            "TOU plan: soc=%.1f%% min=%s target=%s pv_factor=%.2f pv_rem=%.2fkWh tomorrow_prices=%s sunrise=%s sunset=%s live_load=%.3fkW windows=%s",
            soc_now, min_soc, target_soc, pv_factor, pv_remaining,
            availability.get("tomorrow_available"), sr, ss, (self._live_load_kw() or 0.0),
            [(w.start.strftime('%H:%M'), w.stop.strftime('%H:%M'), w.mode, w.power, w.days) for w in plan.windows],
        )
        for note in (plan.notes or [])[:8]:
            _LOGGER.info("TOU plan note: %s", note)
        for reason in (plan.reasons or [])[:12]:
            _LOGGER.info("TOU plan reason: %s", getattr(reason, 'text', reason))
        return plan

    def decisions(
        self, index: int | None = None
    ) -> list[dict[str, Any]] | dict[str, Any] | None:
        """Return stored decision snapshots for replay, newest first."""
        history = list((self._plan or {}).get("decision_history") or [])
        if index is None:
            return history
        return history[index] if index < len(history) else None

    def training_data(self, days: int = 4) -> list[dict[str, Any]]:
        """Return raw training snapshots (predicted/plan vs actual), newest first."""
        self._prune_training(keep_days=max(1, min(14, int(days))))
        return list(reversed(self._training))

    def _decision_snapshot(self, plan: Plan) -> dict[str, Any]:
        """Compact snapshot of inputs/influencers for replay and tuning."""
        now = dt.datetime.now(dt.UTC).astimezone()
        try:
            slots = self._price_slots_for({})
        except Exception:
            slots = []
        soc_entity = str(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY))
        pv_entity = str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY))
        weather_entity = str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY))
        pv2_entity = str(self._option("pv2_entity", ""))
        decision_entities = {
            "soc": soc_entity, "pv": pv_entity, "pv2": pv2_entity,
            "weather": weather_entity, "price": str(self._option(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE)),
        }
        for cand in ("sensor.bresser_7in1_33868_illuminance", "sensor.bresser_illuminance"):
            if self.hass.states.get(cand) is not None:
                decision_entities["illuminance"] = cand
                break
        entity_values = {}
        for k, eid in decision_entities.items():
            st = self.hass.states.get(eid) if isinstance(eid, str) and eid else None
            if st is None:
                entity_values[k] = {"entity_id": eid, "state": None}
            else:
                attrs = {a: st.attributes.get(a) for a in ("unit_of_measurement","friendly_name","temperature","humidity","wind_speed","prices","prices_today","raw_today") if a in st.attributes}
                entity_values[k] = {"entity_id": eid, "state": st.state, "attributes": attrs}
        influencers = {
            "weather": {k: entity_values.get(k) for k in ("weather","illuminance") if k in entity_values},
            "forecast_trust": self._trust,
            "pv_factor": self._option(CONF_PV_FACTOR, DEFAULT_PV_FACTOR),
            "battery_cost_per_kwh": self._option(CONF_BATTERY_COST_PER_KWH, DEFAULT_BATTERY_COST_PER_KWH),
            "rte": self._option(CONF_RTE, DEFAULT_RTE),
            "export_min_spread": self._option(CONF_EXPORT_MIN_SPREAD, DEFAULT_EXPORT_MIN_SPREAD),
            "load_profile_days": self._option(CONF_PROFILE_DAYS, DEFAULT_PROFILE_DAYS),
        }
        return {
            "time": now.isoformat(timespec="seconds"),
            "decision_entities": entity_values,
            "influencers": influencers,
            "chosen_source": (self._trust or {}).get("chosen"),
            "source_scores": (self._trust or {}).get("sources") or {},
            "prices": [{"t": s.time.isoformat(timespec="minutes"), "p": s.price} for s in slots[:192]],
            "planned_windows": [window_to_dict(window) for window in plan.windows],
            "reasons": plan.reason_texts(),
            "plan_summary": plan.summary,
            "tomorrow_summary": plan.tomorrow.summary if plan.tomorrow else "",
        }

    def _remember_plan(self, plan: Plan) -> None:
        """Remember the reasons behind a computed plan, for the status card.

        The windows on the inverter only carry ``start``/``stop``/``power``/``days``;
        the *why* lives in the planner. Storing the last computed plan here lets
        the dashboard show the reason next to each window without recomputing it.
        """
        staged = self._plan.get("tomorrow") if self._plan else None
        if plan.tomorrow is not None:
            staged = {
                "windows": [window_to_dict(window) for window in plan.tomorrow.windows],
                "reasons": plan.tomorrow.reason_texts(),
                "summary": plan.tomorrow.summary,
                "notes": list(plan.tomorrow.notes),
            }
        history = list((self._plan or {}).get("decision_history") or [])
        history.insert(0, self._decision_snapshot(plan))
        del history[96:]
        self._slot_schedule = list(plan.slot_schedule or [])
        now = dt.datetime.now(dt.UTC).astimezone()
        rolling_candidates = list(plan.windows)
        if plan.tomorrow is not None:
            rolling_candidates.extend(plan.tomorrow.windows)
        rolling = self._rolling_windows_for_inverter(rolling_candidates, now)
        self._plan = {
            "windows": [window_to_dict(window) for window in plan.windows],
            "reasons": plan.reason_texts(),
            "summary": plan.summary,
            "notes": list(plan.notes),
            "export_min_spread": plan.export_min_spread,
            "fixed_price": float(self._option(CONF_FIXED_PRICE, DEFAULT_FIXED_PRICE)),
            "capacity_kwh": float(self._option(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH) or 0),
            "min_soc": float(self._option(CONF_MIN_SOC, DEFAULT_MIN_SOC) or 0),
            "target_soc": float(self._option(CONF_TARGET_SOC, DEFAULT_TARGET_SOC) or 0),
            "pricing": {
                "supplier_name": str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or ""),
                "import_fee_per_kwh": float(self._option(CONF_IMPORT_FEE_PER_KWH, DEFAULT_IMPORT_FEE_PER_KWH) or 0),
                "export_fee_per_kwh": float(self._option(CONF_EXPORT_FEE_PER_KWH, DEFAULT_EXPORT_FEE_PER_KWH) or 0),
                "sell_fee_per_kwh": float(self._option(CONF_SELL_FEE_PER_KWH, DEFAULT_SELL_FEE_PER_KWH) or 0),
                "saldering_end_date": str(self._option(CONF_SALDERING_END_DATE, DEFAULT_SALDERING_END_DATE) or ""),
                "switchover_date": str(self._option(CONF_PRICING_SWITCHOVER_DATE, self._option(CONF_SALDERING_END_DATE, DEFAULT_SALDERING_END_DATE)) or ""),
                "saldering_active": self._saldering_active(now),
                "post_saldering_export_adjustment_per_kwh": float(self._option(CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH, DEFAULT_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH) or 0),
                "energy_tax_this_year_per_kwh": float(self._option(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH) or 0),
                "energy_tax_next_year_per_kwh": float(self._option(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH) or 0),
                "vat_percent": float(self._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT) or 0),
                "net_exporter": bool(self._option(CONF_NET_EXPORTER, DEFAULT_NET_EXPORTER)),
                "zonneplan_method": bool(self._option(CONF_ZONNEPLAN_METHOD, DEFAULT_ZONNEPLAN_METHOD)),
                "network_monthly_eur": float(self._option(CONF_NETWORK_MONTHLY_EUR, DEFAULT_NETWORK_MONTHLY_EUR) or 0),
                "supplier_monthly_eur": float(self._option(CONF_SUPPLIER_MONTHLY_EUR, DEFAULT_SUPPLIER_MONTHLY_EUR) or 0),
                "systembeheer_per_day_eur": float(self._option(CONF_SYSTEMBEHEER_PER_DAY_EUR, DEFAULT_SYSTEMBEHEER_PER_DAY_EUR) or 0),
                "vaste_levering_per_month_eur": float(self._option(CONF_VASTE_LEVERING_PER_MONTH_EUR, DEFAULT_VASTE_LEVERING_PER_MONTH_EUR) or 0),
                "vermindering_eb_per_day_eur": float(self._option(CONF_VERMINDERING_EB_PER_DAY_EUR, DEFAULT_VERMINDERING_EB_PER_DAY_EUR) or 0),
                "next_year": {
                    "import_fee_per_kwh": float(self._option(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH) or 0),
                    "export_fee_per_kwh": float(self._option(CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH) or 0),
                    "sell_fee_per_kwh": float(self._option(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH) or 0),
                    "network_monthly_eur": float(self._option(CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR, DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR) or 0),
                    "supplier_monthly_eur": float(self._option(CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR, DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR) or 0),
                },
            },
            "tomorrow": staged,
            "slot_schedule": self._slot_schedule,
            "rolling_windows": [window_to_dict(w) for w in rolling],
            "planner_manual_mode": self.planner_manual_mode,
            "planner_manual_resume_at": self.planner_manual_resume_at,
            "planned_at": now.isoformat(timespec="seconds"),
            "decision_history": history,
        }
        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        self._record_training_snapshot("plan")
        # Keep full planning rationale in the activity log (mirrored per-day).
        try:
            notes = [str(n) for n in (list(plan.notes) + list(plan.reason_texts()) + [plan.paragraphs]) if str(n).strip()]
            # de-dup while preserving order
            seen=set(); dedup=[]
            for n in notes:
                if n in seen: continue
                seen.add(n); dedup.append(n)
            self._record("plan_reason", reason=plan.summary or "plan", result="ok", notes=dedup)
        except Exception:
            pass
        self._publish(self.data)

    @staticmethod
    def _windows_from_staged(staged: Sequence[Mapping[str, Any]]) -> list[TouWindow]:
        """Turn service-shaped windows back into inverter windows."""
        return [
            TouWindow.from_signed_power(
                start=_as_time(item["start"]),
                stop=_as_time(item["stop"]),
                signed_power=int(item["power"]),
                days=str(item.get("days") or "all"),
            )
            for item in staged
        ]

    def _apply_planner_manual_mode(self, mode: str) -> str:
        order = ["auto", "auto_plus", "manual", "m1", "permanent", "until_tomorrow", "keep_today", "keep_tomorrow", "preview"]
        aliases = {"A": "auto", "A+": "auto_plus", "M": "manual", "M1": "m1"}
        raw = str(mode or "auto").strip()
        nxt = aliases.get(raw, aliases.get(raw.upper(), raw))
        if nxt not in order:
            nxt = "auto"
        self.planner_manual_mode = nxt
        now = dt.datetime.now(dt.UTC).astimezone()
        if nxt in ("auto", "auto_plus"):
            self.planner_manual_resume_at = None
            self.auto_replan_enabled = True
        elif nxt in ("manual", "permanent", "keep_today", "keep_tomorrow", "preview"):
            self.planner_manual_resume_at = None
            self.auto_replan_enabled = False
        else:  # m1 / until_tomorrow: keep manual plan through tomorrow, resume day-after-tomorrow 00:00
            resume = (now + dt.timedelta(days=2)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            self.planner_manual_resume_at = resume.isoformat(timespec="seconds")
            self.auto_replan_enabled = False
        if self._plan is None:
            self._plan = {}
        self._plan["planner_manual_mode"] = nxt
        self._plan["planner_manual_resume_at"] = self.planner_manual_resume_at
        self._plan["auto_replan_enabled"] = self.auto_replan_enabled
        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        self._publish(self.data)
        return nxt

    async def async_cycle_planner_manual_mode(self) -> str:
        """Cycle planner mode: auto -> permanent -> until_tomorrow -> keep_today -> keep_tomorrow -> auto."""
        order = ["auto", "permanent", "until_tomorrow", "keep_today", "keep_tomorrow"]
        cur = self.planner_manual_mode if self.planner_manual_mode in order else "auto"
        nxt = order[(order.index(cur) + 1) % len(order)]
        return self._apply_planner_manual_mode(nxt)

    async def async_set_planner_manual_mode(self, mode: str) -> str:
        """Set planner mode directly."""
        return self._apply_planner_manual_mode(mode)

    async def async_stage_tomorrow(
        self,
        windows: Sequence[Mapping[str, Any]],
        *,
        reason: str | None = None,
    ) -> None:
        """Keep tomorrow's four windows ready for the 23:59 write without writing."""
        staged = [window_to_dict(window) for window in self._windows_from_staged(windows)]
        if self._plan is None:
            self._plan = {}
        self._plan["tomorrow"] = {
            "windows": staged,
            "reasons": [],
            "summary": reason or "",
            "notes": [],
        }
        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        self._publish(self.data)

    async def async_copy_today_to_tomorrow(self) -> None:
        """Copy today's inverter windows to tomorrow's staged plan."""
        current = self._current_windows()
        if not current:
            return
        windows = [window_to_dict(w) for w in current if w.enabled]
        await self.async_stage_tomorrow(windows, reason="Copied from today")

    async def async_copy_tomorrow_to_today(self) -> None:
        """Copy tomorrow's staged plan to today's windows (applies to inverter)."""
        staged = (self._plan or {}).get("tomorrow") or {}
        windows = list(staged.get("windows") or [])
        if not windows:
            return
        await self.async_set_windows(windows, reason="Copied from tomorrow")

    async def async_clear_plan_schemes(
        self, *, today: bool = False, tomorrow: bool = False
    ) -> None:
        """Clear today/tomorrow schemes from plan/UI without writing inverter."""
        if self._plan is None:
            self._plan = {}
        now = dt.datetime.now(dt.UTC).astimezone()
        if today:
            self._plan["windows"] = []
            self._plan["reasons"] = []
            self._plan["summary"] = ""
        if tomorrow:
            self._plan["tomorrow"] = {"windows": [], "reasons": [], "summary": "", "notes": []}
        try:
            wins = self._windows_from_staged(self._plan.get("windows") or [])
            tw = (self._plan.get("tomorrow") or {}).get("windows") or []
            wins.extend(self._windows_from_staged(tw))
            self._plan["rolling_windows"] = [window_to_dict(w) for w in self._rolling_windows_for_inverter(wins, now)]
        except Exception:
            pass
        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        self._publish(self.data)

    async def async_swap_to_tomorrow(self) -> None:
        """At 23:59, put tomorrow's plan into the single inverter window bank."""
        if self.write_blocked:
            self._record(
                "guard", result="error", reason="23:59 swap skipped: write is blocked"
            )
            self._publish(self.data)
            return
        staged = (self._plan or {}).get("tomorrow") or {}
        windows = list(staged.get("windows") or [])
        reason = staged.get("summary") or "Tomorrow's staged plan"
        if self.auto_replan_enabled:
            # The last re-check before midnight uses the newest prices and SoC,
            # so an error in an earlier forecast cannot survive the whole day.
            try:
                await self._async_refresh_tibber_prices()
                fresh = self._plan_cheapest_hours().tomorrow
            except HomeAssistantError as err:  # pragma: no cover - best effort
                _LOGGER.debug("23:59 swap could not recalculate: %s", err)
            else:
                if fresh is not None:
                    windows = [window_to_dict(window) for window in fresh.windows]
                    reason = fresh.summary or reason
        if not windows:
            reason = "24 hour self consumption mode"
        await self.async_set_windows(windows, reason=reason)
        # Keep both days the same after midnight: copy applied scheme to tomorrow too.
        if windows:
            await self.async_stage_tomorrow(windows, reason=reason)

    def _selected_profile_temp_bin(self) -> dict[str, Any] | None:
        """Selected temp bin used for profile estimate (temp, bin, dates, kwh)."""
        summary = self.profile_summary()
        temp_bins = summary.get("temp_bins") or {}
        bin_dates = summary.get("temp_bin_dates") or {}
        if not temp_bins:
            return None
        temp = None
        weather = self.hass.states.get("weather.forecast_home")
        if weather:
            try:
                fc = weather.attributes.get("forecast") or []
                now = dt.datetime.now(dt.UTC).astimezone()
                today = now.date()
                tomorrow = today + dt.timedelta(days=1)
                by_day = {}
                for f in fc:
                    dtv = f.get("datetime")
                    if dtv is None:
                        continue
                    try:
                        fd = dt.datetime.fromisoformat(str(dtv).replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    fd = fd.astimezone().date() if fd.tzinfo else fd.date()
                    if fd in (today, tomorrow) and f.get("temperature") is not None:
                        by_day.setdefault(fd, []).append(float(f["temperature"]))
                # For planning/reporting prefer tomorrow forecast (the period being optimized), then today.
                for day in (tomorrow, today):
                    vals = by_day.get(day) or []
                    if vals:
                        temp = sum(vals) / len(vals)
                        break
            except Exception:
                pass
            if temp is None:
                temp = weather.attributes.get("temperature")
        if temp is None:
            return None
        try:
            tr = round(float(temp))
        except (TypeError, ValueError):
            return None
        keys = []
        for k in temp_bins.keys():
            try:
                keys.append(int(k))
            except (TypeError, ValueError):
                pass
        if not keys:
            return None
        best = min(keys, key=lambda k: abs(k - tr))
        bkey = str(best)
        dates = bin_dates.get(bkey) or []
        vals = temp_bins.get(bkey) or []
        try:
            day_kwh = sum(float(v) for v in vals) * 0.25
        except (TypeError, ValueError):
            day_kwh = None
        return {"temp": float(temp), "bin": best, "bin_c": float(summary.get("bin_c", TEMP_BIN_C) or 2.0), "dates": dates, "day_kwh": day_kwh}

    def _profile_temp_note(self) -> str:
        """Human note: which temp/date range was used for consumption estimate."""
        info = self._selected_profile_temp_bin()
        if not info:
            return ""
        lang = self.language
        b = int(info["bin"])
        c = float(info.get("bin_c") or 2.0)
        lo = b - c / 2.0
        hi = b + c / 2.0
        dates = info.get("dates") or []
        n = len(dates)
        shown = ", ".join(dates[-3:]) if dates else ("geen" if lang == "nl" else "none")
        kwh = info.get("day_kwh")
        kwh_txt = f", gem. {kwh:.1f} kWh/dag" if isinstance(kwh, (int, float)) else (f", avg {kwh:.1f} kWh/day" if isinstance(kwh, (int, float)) else "")
        # rebuild with language-specific labels
        if lang == "nl":
            kwh_txt = f", gem. huisverbruik {kwh:.1f} kWh/dag" if isinstance(kwh, (int, float)) else ""
            more = f" (+{n-3} meer)" if n > 3 else ""
            return f" Verbruiksschatting: temp {info['temp']:.1f}°C → bin {lo:.0f}..{hi:.0f}°C; {n} dag(en) ({shown}{more}){kwh_txt}."
        kwh_txt = f", avg house use {kwh:.1f} kWh/day" if isinstance(kwh, (int, float)) else ""
        more = f" (+{n-3} more)" if n > 3 else ""
        return f" Consumption estimate: temp {info['temp']:.1f}°C → bin {lo:.0f}..{hi:.0f}°C; {n} day(s) ({shown}{more}){kwh_txt}."

    def _log_profile_temp_bin_days(self) -> None:
        """Log the days that form the selected temperature bin (midnight)."""
        summary = self.profile_summary()
        temp_bins = summary.get("temp_bins") or {}
        if not temp_bins:
            return
        info = self._selected_profile_temp_bin()
        if not info:
            return
        best = int(info["bin"])
        bkey = str(best)
        dates = info.get("dates") or []
        # entities used
        load_entity = summary.get("load_entity") or self._option(CONF_LOAD_ENTITY, "")
        temp_entities = ",".join(self._profile_temp_entities()) or "weather.forecast_home"
        lines = [f"entities: load={load_entity}; temp={temp_entities}", f"selected_bin:{best}C; days:{len(dates)}"]
        lines.extend(dates)
        self._record("profile_temp_days", reason="\n".join(lines))

    async def async_rotate_plans(self) -> None:
        """After midnight, promote tomorrow's plan and clear the new tomorrow."""
        if self._plan is None:
            return
        staged = self._plan.get("tomorrow")
        if staged:
            self._plan["windows"] = staged.get("windows") or []
            self._plan["reasons"] = staged.get("reasons") or []
            self._plan["summary"] = staged.get("summary") or ""
            self._plan["notes"] = staged.get("notes") or []
        self._plan["tomorrow"] = None
        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        # Store yesterday's actual values into temp bins (keeps profile available without long history).
        try:
            await self.async_refresh_profile()
        except Exception:
            _LOGGER.debug("Midnight profile refresh failed", exc_info=True)
        self._log_profile_temp_bin_days()
        self._publish(self.data)

    async def async_calculate_cheapest_hours(
        self, overrides: Mapping[str, Any] | None = None
    ) -> Plan:
        """Return the cheapest-hours plan without writing it to the inverter.

        Used by the planner card, which fills its windows with the result so the
        user can review and adjust the plan before applying it.
        """
        await self._async_refresh_tibber_prices()
        overrides = dict(overrides or {})
        ref = overrides.get("price_reference_date")
        if ref:
            entity = overrides.get(CONF_PRICE_ENTITY) or self._option(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY)
            entity = self._resolve_price_entity(entity)
            ref_slots = await self.hass.async_add_executor_job(self._price_slots_for_reference_date, entity, str(ref))
            if ref_slots:
                overrides["_price_slots_override"] = ref_slots
        load_ref = overrides.get("load_reference_date")
        if load_ref and not overrides.get("load_profile"):
            lp = await self.hass.async_add_executor_job(self._load_profile_for_reference_date, str(load_ref))
            if lp:
                overrides["load_profile"] = lp
        pv_ref = overrides.get("pv_reference_date")
        if pv_ref:
            ref_pv = await self.hass.async_add_executor_job(self._pv_profile_for_reference_date, str(pv_ref))
            if ref_pv:
                now = dt.datetime.now(dt.UTC).astimezone()
                scope = str(overrides.get("scope") or "both").lower()
                target_day = (now + dt.timedelta(days=1)).date() if scope == "tomorrow" else now.date()
                remapped = {}
                for t, v in ref_pv.items():
                    remapped[dt.datetime.combine(target_day, t.time(), tzinfo=t.tzinfo or now.tzinfo)] = v
                if scope != "tomorrow":
                    today_day = now.date()
                    for t, v in ref_pv.items():
                        remapped.setdefault(dt.datetime.combine(today_day, t.time(), tzinfo=t.tzinfo or now.tzinfo), v)
                overrides["_pv_profile_override"] = remapped
        plan = self._plan_cheapest_hours(overrides)
        try:
            await self._async_save_plan_history(plan, overrides)
        except Exception:
            _LOGGER.debug("Failed to save plan history", exc_info=True)
        return plan

    async def async_forecast_soc(
        self, overrides: Mapping[str, Any] | None = None
    ) -> list[tuple[dt.datetime, float]]:
        """Project the battery state of charge for the *current* windows.

        Starts at the battery's current state of charge and walks forward to the
        end of tomorrow, following the Time-of-Use windows that are configured on
        the inverter right now. The house's standby consumption is drawn from the
        battery too, so the forecast shows the real drain. This is what the week
        card draws after the measured part of its graph: the state of charge you
        get if you leave the plan as it is.
        """
        overrides = dict(overrides or {})
        load_ref = overrides.get("load_reference_date")
        if load_ref and not overrides.get("load_profile"):
            lp = await self.hass.async_add_executor_job(self._load_profile_for_reference_date, str(load_ref))
            if lp:
                overrides["load_profile"] = lp

        def setting(key: str, default: Any) -> Any:
            if key in overrides and overrides[key] is not None:
                return overrides[key]
            return self._option(key, default)

        # Prefer configured SOC entity; for chart/forecast prefer real SOC when available.
        soc_entity = str(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY) or DEFAULT_SOC_ENTITY)
        real_soc = self._float_state("sensor.battery_state_of_charge", None)
        capacity_kwh = float(setting(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH))
        charge_kw, discharge_kw = self._power_settings(overrides)
        standby_kw = self._standby_setting(overrides)
        target_soc = float(setting(CONF_TARGET_SOC, DEFAULT_TARGET_SOC))
        min_soc = max(20.0, float(setting(CONF_MIN_SOC, DEFAULT_MIN_SOC)))
        max_soc = float(overrides.get("max_soc", DEFAULT_TARGET_SOC))
        rte = float(setting(CONF_RTE, DEFAULT_RTE))

        soc = self._float_state(soc_entity, target_soc)
        if real_soc is not None and overrides.get("soc_start") is None:
            # chart forecast should start at real measured SOC, not reserve-adjusted planning SOC
            soc = max(0.0, min(100.0, float(real_soc)))
        ov_soc = overrides.get("soc_start")
        if ov_soc is not None:
            try:
                soc = max(0.0, min(100.0, float(ov_soc)))
            except Exception:
                pass
        raw_windows = overrides.get("windows")
        if isinstance(raw_windows, list) and raw_windows:
            windows = []
            for w in raw_windows:
                if not isinstance(w, dict):
                    continue
                try:
                    start = w.get("start", "00:00")
                    stop = w.get("stop", "00:00")
                    raw_power = int(float(w.get("power", 0)))
                    mode = str(w.get("mode", "off"))
                    if mode == "charge":
                        power = min(100, abs(raw_power))
                    elif mode == "discharge":
                        power = min(100, abs(raw_power))
                    else:
                        # Infer from signed power if mode missing/off
                        if raw_power < 0:
                            mode, power = "charge", min(100, abs(raw_power))
                        elif raw_power > 0:
                            mode, power = "discharge", min(100, abs(raw_power))
                        else:
                            power = 0
                    windows.append(
                        TouWindow(
                            start=dt.time.fromisoformat(str(start)[:5]),
                            stop=dt.time.fromisoformat(str(stop)[:5]),
                            mode=mode,
                            power=power,
                            days=str(w.get("days", "none")),
                        )
                    )
                except Exception:
                    continue
            if not windows:
                windows = list(self.data["windows"].values())
        else:
            windows = list(self.data["windows"].values())

        now = dt.datetime.now(dt.UTC).astimezone()
        end = (now + dt.timedelta(days=2)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        pv_profile = self._pv_forecast_slots(now, slot_minutes=15)
        pv_ref = overrides.get("pv_reference_date")
        if pv_ref:
            ref_pv = await self.hass.async_add_executor_job(self._pv_profile_for_reference_date, str(pv_ref))
            if ref_pv:
                target_day = (now + dt.timedelta(days=1)).date()
                remapped = {}
                for t, v in ref_pv.items():
                    remapped[dt.datetime.combine(target_day, t.time(), tzinfo=t.tzinfo or now.tzinfo)] = v
                today_day = now.date()
                for t, v in ref_pv.items():
                    remapped.setdefault(dt.datetime.combine(today_day, t.time(), tzinfo=t.tzinfo or now.tzinfo), v)
                pv_profile = remapped
        else:
            pv_factor = await self._pv_reliability_factor(now)
            if pv_profile and abs(pv_factor - 1.0) > 0.001:
                pv_profile = {k: v * pv_factor for k, v in pv_profile.items()}
            lux_entity = str(self._option("pv_irradiance_entity", "") or "") or ("sensor.bresser_7in1_33868_illuminance" if self._state("sensor.bresser_7in1_33868_illuminance") else "")
            if lux_entity and pv_profile:
                ratio = self._pv_irradiance_ratio_sync(now, lux_entity)
                if ratio is not None:
                    slot_now = now.replace(minute=(now.minute // 15) * 15, second=0, microsecond=0)
                    today = now.date()
                    pv_profile = {k: (v * ratio if (k.date() == today and k >= slot_now) else v) for k, v in pv_profile.items()}
        load_profile = overrides.get("load_profile")
        if not (isinstance(load_profile, list) and len(load_profile) == QUARTERS):
            seq = self._load_profile_sequence()
            if isinstance(seq, list) and len(seq) == QUARTERS:
                load_profile = [max(0.0, float(v)) for v in seq]
            elif isinstance(seq, dict):
                load_profile = [max(0.0, float(v)) for v in (seq.get("flat") or [standby_kw] * QUARTERS)][:QUARTERS]
            else:
                live = self._live_load_kw()
                load_profile = [live] * QUARTERS if live else [standby_kw] * QUARTERS
        else:
            load_profile = [max(0.0, float(v)) for v in load_profile]
        # Today remaining: anchor to live load to avoid underestimating evening usage.
        # Tomorrow keeps historical temp-matched profile (same-temp days).
        live_kw = self._live_load_kw()
        sr, ss = self._sun_rise_set(now)
        if live_kw and isinstance(load_profile, list) and len(load_profile) == QUARTERS:
            qi_now = min((now.hour * 60 + now.minute) // 15, QUARTERS - 1)
            prof_now = float(load_profile[qi_now] or 0.0)
            if prof_now > 0.05:
                scale = max(0.7, min(2.5, live_kw / prof_now))
                # Scale full profile (keeps shape, incl. same-temp evening pattern) to current load level.
                for qi in range(QUARTERS):
                    load_profile[qi] = max(0.0, float(load_profile[qi]) * scale)
        _LOGGER.info("TOU forecast load: live=%.3fkW sunrise=%s sunset=%s prof_now=%.3fkW", live_kw or 0.0, sr, ss, (load_profile[min((now.hour * 60 + now.minute) // 15, QUARTERS - 1)] if load_profile else 0.0))
        def _run(lp, pv):
            return forecast_soc(
                windows,
                now,
                end,
                soc=soc,
                capacity_kwh=capacity_kwh,
                charge_power_kw=charge_kw,
                discharge_power_kw=discharge_kw,
                charge_curve=self.charge_curve,
                discharge_curve=self.discharge_curve,
                base_load_kw=standby_kw,
                load_profile=lp,
                pv_profile=pv,
                min_soc=min_soc,
                max_soc=max_soc,
                rte=rte,
            )
        base = _run(load_profile, pv_profile)
        pv_low = {k: v * 0.7 for k, v in (pv_profile or {}).items()} if isinstance(pv_profile, dict) else pv_profile
        pv_high = {k: v * 1.2 for k, v in (pv_profile or {}).items()} if isinstance(pv_profile, dict) else pv_profile
        load_high = [v * 1.15 for v in load_profile] if isinstance(load_profile, list) else load_profile
        load_low = [v * 0.85 for v in load_profile] if isinstance(load_profile, list) else load_profile
        low = _run(load_high, pv_low)
        high = _run(load_low, pv_high)
        return {"points": base, "points_low": low, "points_high": high}

    async def async_set_cheapest_hours(
        self,
        overrides: Mapping[str, Any] | None = None,
        *,
        action: str = "cheapest_hours",
        reason: str | None = None,
        plan: Plan | None = None,
    ) -> Plan:
        """Plan and apply the cheapest charging / most expensive discharging hours."""
        await self._async_refresh_tibber_prices()
        if plan is None:
            plan = self._plan_cheapest_hours(overrides)
        self._remember_plan(plan)
        now = dt.datetime.now(dt.UTC).astimezone()
        after = dict(zip(WINDOWS, self._rolling_windows_for_inverter(plan.windows, now), strict=True))
        changes = window_changes(dict(self.data["windows"]), after)
        targets = [window_summary(number, after[number]) for number in WINDOWS]

        # The windows are *not* updated optimistically: the coordinator's state is
        # only trusted once the inverter reads the new values back. If every send
        # fails, the state keeps the inverter's real (old) schedule, so the next
        # quarter-hour re-check sees the difference and sends the plan again.
        mapping = self._registers_for(after)
        mapping.update(self._export_registers(overrides))
        if not plan.windows:
            # No window means self-consumption covers the whole day; keep the
            # all-off windows so a stale charge window cannot survive.
            mapping[WORK_MODE_REGISTER] = GENERAL_WORK_MODE
        if self.write_blocked:
            return plan
        # A manual "Set cheapest hours" has no reason of its own, so log the
        # plan's explanation. That is where the battery-cost and export-spread
        # calculation lives, and it makes the activity log show why the windows
        # were chosen (the auto-replan path passes its own, larger reason).
        logged_reason = reason if reason is not None else plan.paragraphs
        await self._logged(
            "set_windows",
            action,
            lambda: self._write_verified(mapping),
            changes=changes,
            windows=targets,
            reason=logged_reason,
            plan=True,
        )
        return plan

    async def async_set_slot_schedule(self, slots: list[dict[str, Any]]) -> None:
        """Store a 15-min slot schedule programmed by the user/UI."""
        cleaned: list[dict[str, Any]] = []
        for s in slots or []:
            if not isinstance(s, dict):
                continue
            t = str(s.get("time", ""))
            mode = str(s.get("mode", "off"))
            if mode not in ("charge", "discharge", "off"):
                mode = "off"
            try:
                power = int(float(s.get("power", 0)))
            except Exception:
                power = 0
            cleaned.append({"time": t, "mode": mode, "power": max(0, min(100, power))})
        self._slot_schedule = cleaned
        if self._plan is None:
            self._plan = {}
        self._plan["slot_schedule"] = list(self._slot_schedule)
        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
        self._publish(self.data)

    # -- quarter-hour re-check ---------------------------------------------

    def _current_windows(self) -> list[TouWindow] | None:
        """The four windows that are on the inverter right now, or ``None``."""
        windows = self.data.get("windows") or {}
        current = [windows.get(number) for number in WINDOWS]
        if any(window is None for window in current):
            return None
        return current  # type: ignore[return-value]

    def _active_window(self, now: dt.datetime | None = None) -> TouWindow | None:
        """The Time-of-Use window that is running right now, if any.

        A window is active when it is enabled, its day mask covers today and its
        start has passed while its stop has not — the same test the state-of-charge
        forecast uses, so the dashboard and the re-check agree on what is running.
        """
        current = self._current_windows()
        if current is None:
            return None
        if now is None:
            now = dt.datetime.now(dt.UTC).astimezone()
        moment = now.time()
        weekday_bit = day_bit(now.date())
        for window in current:
            if not window.enabled or not (window.mask & weekday_bit):
                continue
            if window.start <= moment < window.stop:
                return window
        return None

    @staticmethod
    def _same_windows(left: Sequence[TouWindow], right: Sequence[TouWindow]) -> bool:
        """Whether two sets of windows are exactly the same."""
        if len(left) != len(right):
            return False
        for a, b in zip(left, right, strict=True):
            if (
                a.start != b.start
                or a.stop != b.stop
                or a.mode != b.mode
                or a.power != b.power
                or a.mask != b.mask
            ):
                return False
        return True

    def _replan_reason(
        self,
        current: Sequence[TouWindow],
        plan: Plan,
        slots: Sequence,
    ) -> str:
        """Explain why the freshly planned windows differ from the current ones."""
        now = dt.datetime.now(dt.UTC).astimezone()
        target = self._rolling_windows_for_inverter(plan.windows, now)
        changed: list[str] = []
        for number, (old, new) in enumerate(
            zip(current, target, strict=True), start=1
        ):
            if self._same_windows([old], [new]):
                continue
            if old.mode != new.mode or old.power != new.power:
                changed.append(
                    self._t(
                        "log.window_change_mode",
                        n=number,
                        old_mode=old.mode,
                        old_power=old.power,
                        new_mode=new.mode,
                        new_power=new.power,
                    )
                )
            else:
                changed.append(
                    self._t(
                        "log.window_change_time",
                        n=number,
                        old_start=f"{old.start:%H:%M}",
                        old_stop=f"{old.stop:%H:%M}",
                        new_start=f"{new.start:%H:%M}",
                        new_stop=f"{new.stop:%H:%M}",
                    )
                )
        parts = [plan.paragraphs, self.forecast_reason()]
        if changed:
            parts.append(self._t("log.replan_changed", changes="; ".join(changed)))
        try:
            before = windows_cost(
                current, slots, dt.datetime.now(dt.UTC).astimezone()
            )
            after = windows_cost(
                target, slots, dt.datetime.now(dt.UTC).astimezone()
            )
            if before > after:
                parts.append(self._t("log.replan_benefit", amount=before - after))
        except Exception:  # pragma: no cover - cost estimate is best effort
            pass
        return "\n\n".join(part for part in parts if part)

    def _cell_guard_reason(self) -> str | None:
        """Why automation must stop: LFP cell near empty or high cell spread.

        LFP voltage is flat then drops steeply near 3.00V; a large max-min spread
        near empty is also risky. Stop automation and alert user.
        """
        threshold = self._min_cell_voltage()
        voltage = self.data.get("min_cell_voltage")
        spread = self.data.get("cell_spread")
        max_spread = int(DEFAULT_MAX_CELL_SPREAD)
        if voltage is not None and threshold > 0 and voltage < threshold:
            return self._t("log.guard", voltage=voltage, threshold=threshold)
        if threshold > 0 and spread is not None and max_spread > 0 and spread >= max_spread and voltage is not None and voltage < 3300:
            return f"Battery cell spread {spread}mV (min {voltage}mV) is high; stopping automation"
        # LFP temperature danger zone (5C warning margin).
        t_min = self._float_state("sensor.battery_min_cell_temperature", None)
        t_max = self._float_state("sensor.battery_max_cell_temperature", None)
        if t_min is not None and t_min < 5.0:
            return f"Battery min cell temp {t_min:.1f}C is below 5C warning zone; battery unavailable"
        if t_min is not None and t_min > 55.0:
            return f"Battery min cell temp {t_min:.1f}C is too high; battery unavailable"
        if t_max is not None and t_max > 50.0:
            return f"Battery max cell temp {t_max:.1f}C is above 50C warning zone; battery unavailable"
        if t_max is not None and t_max < 0.0:
            return f"Battery max cell temp {t_max:.1f}C is below 0C; battery unavailable"
        return None

    async def _async_force_safe_idle(self) -> None:
        """CEW-inspired safety: stop discharge when cells are in danger."""
        try:
            # Disable discharge by setting all windows to no-op/off.
            windows = {}
            for n in WINDOWS:
                windows[n] = TouWindow(start=dt.time(0,0), stop=dt.time(0,0), mode="off", power=0, days="none")
            await self._write_verified(self._registers_for(windows))
            self._publish(await self._call(self._read_all))
            self._record("guard", result="ok", reason="Cell danger: forced idle (CEW-style safety)")
        except Exception as err:
            _LOGGER.warning("Cell safety idle failed: %s", err)

    def _apply_cell_guard(self) -> bool:
        """Stop the automation when the battery is too flat. Returns ``True``."""
        reason = self._cell_guard_reason()
        if reason is None:
            self._cell_guard_active = False
            return False
        if self.auto_replan_enabled or not getattr(self, '_cell_guard_active', False):
            self.auto_replan_enabled = False
            self._cell_guard_active = True
            self._record("guard", result="error", reason=reason)
            self._publish(self.data)
            # Force safe idle once (CEW-inspired).
            self.hass.async_create_task(self._async_force_safe_idle())
        return True

    def _rolling_windows_for_inverter(
        self, windows: Sequence[TouWindow], now: dt.datetime, count: int = 3
    ) -> list[TouWindow]:
        """Select the next ``count`` active/upcoming windows for the 4-slot inverter.

        Extra windows are rolled in as earlier ones finish. Slot 4 is always off.
        """
        if len(windows) <= len(WINDOWS):
            return plan_registers(windows)
        now_min = now.hour * 60 + now.minute
        day_mask = day_bit(now)
        upcoming: list[tuple[int, int, TouWindow]] = []
        for idx, w in enumerate(windows):
            if not w.enabled:
                continue
            start = w.start.hour * 60 + w.start.minute
            stop = w.stop.hour * 60 + w.stop.minute
            if stop <= start:
                stop += 24 * 60
            # Skip windows fully in the past for their applicable day
            if (w.mask & day_mask) and stop <= now_min:
                continue
            # Prefer windows active now or upcoming today, then others
            active_today = bool(w.mask & day_mask)
            key0 = 0 if active_today else 1
            key1 = start if active_today else start
            upcoming.append((key0, key1, w))
        upcoming.sort(key=lambda x: (x[0], x[1]))
        selected = [w for _, _, w in upcoming[:count]]
        while len(selected) < len(WINDOWS):
            selected.append(TouWindow(start=dt.time(0, 0), stop=dt.time(0, 0), mode="off", power=0, days="none"))
        return selected

    def _abc_windows_from_schedule(self, now: dt.datetime) -> list[TouWindow] | None:
        """Build 3 TOU windows: A=previous, B=current, C=next 15-min slot.

        The 4th window is always off. Sent every 15 minutes so inverter
        follows the programmed schedule.
        """
        sched = self._slot_schedule or []
        if not sched:
            return None
        from .registers import mask_to_days
        slot_min = 15
        base = now.replace(second=0, microsecond=0)
        base = base - dt.timedelta(minutes=base.minute % slot_min)
        targets = [base - dt.timedelta(minutes=slot_min), base, base + dt.timedelta(minutes=slot_min)]
        # index schedule by epoch minute for robust matching
        by_min: dict[int, dict[str, Any]] = {}
        for entry in sched:
            try:
                t = dt.datetime.fromisoformat(str(entry.get("time")))
                if t.tzinfo is None:
                    t = t.replace(tzinfo=now.tzinfo)
                t = t.replace(second=0, microsecond=0)
                by_min[int(t.timestamp() // 60)] = entry
            except Exception:
                continue
        windows: list[TouWindow] = []
        for t in targets:
            entry = by_min.get(int(t.replace(second=0, microsecond=0).timestamp() // 60))
            mode = str((entry or {}).get("mode", "off"))
            power = int((entry or {}).get("power", 0))
            if mode in ("extra_charge", "protective_charge"):
                mode = "charge"  # physical charge; label is UI-only
            if mode not in ("charge", "discharge"):
                mode, power = "off", 0
            stop = t + dt.timedelta(minutes=slot_min)
            mask = day_bit(t)
            windows.append(TouWindow(
                start=t.time().replace(tzinfo=None),
                stop=stop.time().replace(tzinfo=None),
                mode=mode,
                power=max(0, min(100, power)),
                days=mask_to_days(mask),
            ))
        windows.append(TouWindow(start=dt.time(0, 0), stop=dt.time(0, 0), mode="off", power=0, days="none"))
        return windows

    async def async_recalculate_costs(self) -> Plan | None:
        """Recompute plan/costs every 15 min without writing to inverter."""
        try:
            await self._async_refresh_tibber_prices()
            if self.planner_manual_mode != "auto":
                self._record_training_snapshot("interval")
                return None
            plan = self._plan_cheapest_hours()
            self._remember_plan(plan)
            self._publish(self.data)
            return plan
        except Exception as err:
            _LOGGER.debug("Cost recalculation skipped: %s", err)
            return None

    async def _async_adjust_danger_zone_from_voltage(self) -> None:
        """If 3.15V danger reached, move danger-zone SOC to current BMS SOC."""
        cell_v = self.data.get("min_cell_voltage")
        if cell_v is None or float(cell_v) > 3150:
            return
        # Prefer reported BMS SOC.
        bms_soc = self._float_state("sensor.battery_state_of_charge", None)
        if bms_soc is None:
            bms_soc = self._float_state(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY), None)
        if bms_soc is None:
            return
        new_min = int(max(0, min(100, round(float(bms_soc)))))
        old_min = int(self._option(CONF_MIN_SOC, DEFAULT_MIN_SOC))
        if new_min == old_min:
            return
        options = {**self.entry.options, CONF_MIN_SOC: new_min}
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self._record("guard", reason=f"Min cell {cell_v}mV <= 3150mV: danger zone SOC adjusted {old_min}% -> {new_min}% (BMS SOC)")
        self._publish(self.data)

    async def async_auto_replan(self, *, force: bool = False) -> Plan | None:
        """Re-check the plan and apply it when it is no longer optimal.

        Runs every quarter hour, a minute before the boundary. When the freshly
        planned windows differ from the ones on the inverter, the new plan is
        written and the reason is logged. Returns the applied :class:`Plan`, or
        ``None`` when nothing changed (or auto-replanning is paused).

        A window that is running right now is never re-planned: the inverter only
        switches a window on about a minute after its configured start, and
        re-planning mid-window drops the slots that have already elapsed, which
        slid the window a quarter hour later on every re-check. ``force=True``
        overrides the pause *and* this guard (an explicit "replan now").
        """
        await self._async_adjust_danger_zone_from_voltage()
        if self._apply_cell_guard():
            return None
        now = dt.datetime.now(dt.UTC).astimezone()
        if self.planner_manual_mode == "until_tomorrow" and self.planner_manual_resume_at:
            try:
                resume = dt.datetime.fromisoformat(str(self.planner_manual_resume_at))
                if resume.tzinfo is None:
                    resume = resume.replace(tzinfo=now.tzinfo)
                if now >= resume:
                    self.planner_manual_mode = "auto"
                    self.planner_manual_resume_at = None
                    self.auto_replan_enabled = True
                    if self._plan is not None:
                        self._plan["planner_manual_mode"] = "auto"
                        self._plan["planner_manual_resume_at"] = None
                        self._plan_store.async_delay_save(lambda: self._plan, 2.0)
                        self._publish(self.data)
            except Exception:
                pass
        has_schedule = bool(self._slot_schedule)
        if not self.auto_replan_enabled and not force and not has_schedule:
            await self.async_recalculate_costs()
            return None
        now = dt.datetime.now(dt.UTC).astimezone()
        # The dedicated 23:59 job owns the last write of the day; a quarter-hour
        # re-check must not replace the staged tomorrow plan at that moment.
        if now.hour == 23 and now.minute >= 59:
            return None
        # A+ (auto_plus): wait until last defined interval (today/tomorrow) has ended.
        if self.planner_manual_mode == "auto_plus" and not force:
            try:
                last_end = None
                for w in list((self._plan or {}).get("windows") or []):
                    st = str((w or {}).get("start") or "")
                    en = str((w or {}).get("stop") or "")
                    days = str((w or {}).get("days") or "")
                    if not st or not en or days in ("none", ""):
                        continue
                    sh, sm = [int(x) for x in st.split(":")[:2]]
                    eh, em = [int(x) for x in en.split(":")[:2]]
                    # assume windows apply today/tomorrow; take latest end on tomorrow as safe bound
                    base = now.replace(hour=eh, minute=em, second=0, microsecond=0)
                    # if end is tomorrow window, push by 1 day
                    if "tomorrow" in days.lower() or (now + dt.timedelta(days=1)).strftime('%a').lower()[:3] in days.lower():
                        base = base + dt.timedelta(days=1)
                    if last_end is None or base > last_end:
                        last_end = base
                if last_end is not None and now < last_end:
                    await self.async_recalculate_costs()
                    return None
            except Exception:
                pass
        has_schedule = bool(self._slot_schedule)
        if not force and not has_schedule and self._active_window() is not None:
            _LOGGER.debug("Auto-replan skipped: a Time-of-Use window is running")
            return None
        current = self._current_windows()
        if current is None:
            return None

        try:
            await self._async_refresh_tibber_prices()
            plan = self._plan_cheapest_hours()
            slots = self._price_slots_for({})
        except HomeAssistantError as err:
            _LOGGER.debug("Auto-replan skipped: %s", err)
            return None

        # Keep full plan for UI; rolling selects next windows for inverter.
        target = self._rolling_windows_for_inverter(plan.windows, now)
        if not has_schedule and self._same_windows(current, target):
            self._remember_plan(plan)
            return None

        reason = self._replan_reason(current, plan, slots)
        return await self.async_set_cheapest_hours(
            action="auto_replan", reason=reason, plan=plan
        )
