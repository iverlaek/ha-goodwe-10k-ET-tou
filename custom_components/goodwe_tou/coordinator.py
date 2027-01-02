"""Data update coordinator for the Goodwe Time-Of-Use optimiser integration."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
import math
import random
import time
from pathlib import Path
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from functools import partial
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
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
    CONF_EXTRA_SAFETY_MARGIN,
    CONF_EXTRA_SAFETY_MARGIN_AT,
    CONF_EXTRA_SAFETY_MARGIN_SOC,
    CONF_EXTRA_SAFETY_MARGIN_VOLTAGE,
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
    CONF_JEROEN_API_KEY_FILE,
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
    CONF_GAS_ENTITY,
    CONF_GAS_PRICE_PER_M3,
    CONF_GAS_CALORIFIC_KWH_PER_M3,
    CONF_WATER_ENTITY,
    CONF_COMFORT_TEMP_C,
    CONF_HEATING_TEMP_OFFSET_C,
    CONF_HEATING_MIN_DAYS,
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
    DEFAULT_EXTRA_SAFETY_MARGIN,
    DEFAULT_MIN_SOC,
    DEFAULT_PRICE_ENTITY,
    DEFAULT_PRICE_SOURCE,
    DEFAULT_JEROEN_API_KEY_FILE,
    JEROEN_API_URL,
    JEROEN_FORECAST_URL,
    PLANNER_HORIZON_DAYS,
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
    DEFAULT_GAS_ENTITY,
    DEFAULT_GAS_PRICE_PER_M3,
    DEFAULT_GAS_CALORIFIC_KWH_PER_M3,
    DEFAULT_WATER_ENTITY,
    DEFAULT_COMFORT_TEMP_C,
    DEFAULT_HEATING_TEMP_OFFSET_C,
    DEFAULT_HEATING_MIN_DAYS,
    DEFAULT_HEATING_BASE_TEMP_C,
    DEFAULT_RTE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_ENTITY,
    DEFAULT_SOLCAST_ENTITY,
    DEFAULT_STANDBY_KW,
    DEFAULT_TARGET_SOC,
    DEFAULT_WEATHER_ENTITY,
    DEFAULT_WINDOW_POWER,
    DEVICE_SLUG,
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
    PRICE_SOURCE_JEROEN,
    WINDOWS,
    WORK_MODE_REGISTER,
)
from .forecast import (
    as_local,
    scores_summary,
    tomorrow_available,
    visible_slots,
)
from .gas_model import (
    fit_heating_model,
    fit_water_model,
    forecast_m3 as gas_forecast_m3,
    heating_months,
    predict_hotwater_m3,
    resolve_day_m3,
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
    PriceSlot,
    build_aggressive_plan,
    build_plan,
    evaluate_plan_cost,
    forecast_soc,
    horizon_end,
    plan_registers,
    slots_from_prices,
    windows_cost,
)
from .prices import (
    TIBBER_DOMAIN,
    TIBBER_SERVICE,
    apply_jeroen_tariff,
    infer_jeroen_tariff,
    jeroen_forecast_market_prices,
    jeroen_prices,
    jeroen_tariff,
    tibber_prices,
)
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
    data = {
        "start": window.start.strftime("%H:%M"),
        "stop": window.stop.strftime("%H:%M"),
        "power": window.signed_power,
        "days": window.days,
        "mode": window.mode,
        "enabled": window.enabled,
    }
    if window.forced:
        data["forced"] = True
    return data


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


class _JeroenRateLimited(Exception):
    """Raised when Jeroen.nl asks us to stop requesting until later."""

    def __init__(self, retry_after: int) -> None:
        super().__init__("rate_limited")
        self.retry_after = max(60, int(retry_after or 60))


class JeroenPriceCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Fetch the Jeroen.nl dynamic prices for the price card and planner.

    The API token is entered directly in the masked options field. For backward
    compatibility a value that points to an existing local token file (for
    example ``/config/.jeroen_token``) is still read from that file.
    Day-ahead prices are static once published, so today/tomorrow are only
    requested when missing and the result is cached across restarts. Prices for
    the rest of the week come from Jeroen.nl's public forecast page, which needs
    no API key and therefore works even when the daily API limit is exhausted.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        api_key_file: str = DEFAULT_JEROEN_API_KEY_FILE,
        *,
        fallback_tax: float = 0.0,
        fallback_vat: float = 0.21,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_jeroen_prices",
            update_interval=dt.timedelta(minutes=15),
        )
        self.api_key_file = str(api_key_file or DEFAULT_JEROEN_API_KEY_FILE)
        self.fallback_tax = max(0.0, float(fallback_tax or 0.0))
        self.fallback_vat = max(0.0, float(fallback_vat or 0.21))
        self._store = Store(hass, 1, f"{DOMAIN}_jeroen_prices")
        self._blocked_until: dt.datetime | None = None
        self.data = {
            "prices": [],
            "home": None,
            "updated": None,
            "error": None,
            "tariff": None,
            "forecast_updated": None,
        }

    async def async_load_cache(self) -> None:
        """Restore cached prices/backoff so a restart does not spend requests."""
        try:
            saved = await self._store.async_load()
        except Exception:  # pragma: no cover - missing/corrupt cache is harmless
            saved = None
        if not isinstance(saved, Mapping):
            return
        prices = saved.get("prices")
        if isinstance(prices, list):
            self.data["prices"] = [
                dict(record)
                for record in prices
                if isinstance(record, Mapping)
                and isinstance(record.get("time"), str)
            ]
        self.data["home"] = saved.get("home")
        self.data["updated"] = saved.get("updated")
        self.data["error"] = saved.get("error")
        tariff = saved.get("tariff")
        if isinstance(tariff, (list, tuple)) and len(tariff) == 2:
            try:
                self.data["tariff"] = [float(tariff[0]), float(tariff[1])]
            except (TypeError, ValueError):
                self.data["tariff"] = None
        elif isinstance(tariff, Mapping):
            try:
                self.data["tariff"] = [
                    float(tariff.get("energiebelasting", 0.0)),
                    float(tariff.get("vat_rate", 0.21)),
                ]
            except (TypeError, ValueError):
                self.data["tariff"] = None
        self.data["forecast_updated"] = saved.get("forecast_updated")
        blocked = saved.get("blocked_until")
        if isinstance(blocked, str):
            try:
                self._blocked_until = dt.datetime.fromisoformat(blocked)
            except ValueError:
                self._blocked_until = None

    async def _save_cache(self, data: Mapping[str, Any]) -> None:
        try:
            await self._store.async_save(
                {
                    "prices": list(data.get("prices") or []),
                    "home": data.get("home"),
                    "updated": data.get("updated"),
                    "error": data.get("error"),
                    "tariff": data.get("tariff"),
                    "forecast_updated": data.get("forecast_updated"),
                    "blocked_until": (
                        self._blocked_until.isoformat()
                        if self._blocked_until is not None
                        else None
                    ),
                }
            )
        except Exception:  # pragma: no cover - cache is an optimisation only
            _LOGGER.debug("Could not save Jeroen.nl price cache", exc_info=True)

    def _read_api_key(self) -> str | None:
        raw = str(self.api_key_file or "").strip()
        if not raw:
            return None
        # The option normally contains the API token itself. Accept an existing
        # file path as a legacy fallback so installs configured before the field
        # changed keep working without re-entering the secret.
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = Path(self.hass.config.config_dir) / path
        try:
            if path.is_file():
                text = path.read_text(encoding="utf-8").strip()
                if text:
                    return text
        except OSError:
            pass
        return raw

    async def _fetch_period(
        self, session: Any, key: str, period: str
    ) -> list[dict[str, Any]]:
        params = {"period": period, "type": "json", "key": key}
        async with asyncio.timeout(30):
            async with session.get(
                JEROEN_API_URL,
                params=params,
                headers={"Accept": "application/json"},
            ) as response:
                if response.status == 429:
                    retry_after = 60
                    try:
                        retry_after = int(float(response.headers.get("Retry-After", 60)))
                    except (TypeError, ValueError):
                        pass
                    raise _JeroenRateLimited(retry_after)
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                return json.loads(await response.text())

    async def _fetch_forecast_page(self, session: Any) -> str:
        async with asyncio.timeout(30):
            async with session.get(
                JEROEN_FORECAST_URL,
                headers={"Accept": "text/html"},
            ) as response:
                if response.status != 200:
                    raise RuntimeError(f"HTTP {response.status}")
                return await response.text()

    @staticmethod
    def _forecast_is_stale(value: Any, now: dt.datetime) -> bool:
        if not isinstance(value, str):
            return True
        try:
            updated = dt.datetime.fromisoformat(value)
        except ValueError:
            return True
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=now.tzinfo)
        return now - updated > dt.timedelta(hours=1) or updated.date() != now.date()

    async def _async_update_data(self) -> dict[str, Any]:
        now = dt.datetime.now(dt.UTC).astimezone()
        previous = self.data or {}
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        horizon_day = today + dt.timedelta(days=PLANNER_HORIZON_DAYS)
        previous_prices = [
            record
            for record in (previous.get("prices") or [])
            if isinstance(record, Mapping)
            and isinstance(record.get("time"), str)
        ]
        kept: dict[str, dict[str, Any]] = {}
        for record in previous_prices:
            try:
                day = dt.datetime.fromisoformat(record["time"]).date()
            except ValueError:
                continue
            if today <= day <= horizon_day:
                item = dict(record)
                item.setdefault("source", "api")
                kept[record["time"]] = item

        def has_api_day(day: dt.date) -> bool:
            return any(
                dt.datetime.fromisoformat(r["time"]).date() == day
                and r.get("source") != "forecast"
                for r in kept.values()
            )

        # Day-ahead prices are static once published. Fetch today only when
        # missing, and tomorrow only when missing and past the publication
        # window, keeping API calls within the daily Jeroen.nl limit.
        periods: list[tuple[str, dt.date]] = []
        if not has_api_day(today):
            periods.append(("vandaag", today))
        if not has_api_day(tomorrow) and now.hour >= 13:
            periods.append(("morgen", tomorrow))

        errors: list[str] = []
        blocked = self._blocked_until is not None and now < self._blocked_until
        if blocked:
            errors.append("rate_limited")

        key = await self.hass.async_add_executor_job(self._read_api_key)
        if not key:
            _LOGGER.debug("Jeroen.nl API token is missing or empty")
            errors.append("missing_key")
            periods = []

        session = async_get_clientsession(self.hass)
        records: list[dict[str, Any]] = []
        supplier: str | None = None
        tariff: list[float] | None = None
        stored_tariff = previous.get("tariff")
        if isinstance(stored_tariff, (list, tuple)) and len(stored_tariff) == 2:
            try:
                tariff = [float(stored_tariff[0]), float(stored_tariff[1])]
            except (TypeError, ValueError):
                tariff = None

        if periods and key and not blocked:
            for period, day in periods:
                try:
                    rows = await self._fetch_period(session, key, period)
                    parsed = [
                        record
                        for record in jeroen_prices(rows)
                        if dt.datetime.fromisoformat(record["time"]).date() == day
                    ]
                    if parsed:
                        if supplier is None:
                            for row in rows or []:
                                if isinstance(row, Mapping) and row.get("leverancier"):
                                    supplier = str(row["leverancier"])
                                    break
                        tax, vat = jeroen_tariff(rows)
                        tariff = [tax, vat]
                        for record in parsed:
                            records.append({**record, "source": "api"})
                    else:
                        errors.append(f"{period}:empty")
                except _JeroenRateLimited as err:
                    errors.append(f"{period}:rate_limited")
                    self._blocked_until = now + dt.timedelta(seconds=err.retry_after)
                    break
                except Exception as err:  # noqa: BLE001 - never leak URL/key or break setup
                    errors.append(f"{period}:{type(err).__name__}")
                    if previous.get("error") != ";".join(errors):
                        _LOGGER.warning(
                            "Could not fetch Jeroen.nl prices for %s: %s",
                            period,
                            type(err).__name__,
                        )

        # Public 6-day forecast (no API key): fills days after tomorrow and
        # also serves as a fallback for today/tomorrow while the API is limited.
        forecast_updated = previous.get("forecast_updated")
        future_present = any(
            today + dt.timedelta(days=2)
            <= dt.datetime.fromisoformat(r["time"]).date()
            <= horizon_day
            for r in kept.values()
        )
        forecast_due = (
            not future_present
            or tariff is None
            or self._forecast_is_stale(forecast_updated, now)
        )
        forecast_records: list[dict[str, Any]] = []
        if forecast_due:
            try:
                html = await self._fetch_forecast_page(session)
                market = [
                    record
                    for record in jeroen_forecast_market_prices(html, now=now)
                    if today
                    <= dt.datetime.fromisoformat(record["time"]).date()
                    <= horizon_day
                ]
                if market:
                    known = [
                        r
                        for r in kept.values()
                        if r.get("source") != "forecast"
                    ] + records
                    if tariff is None:
                        inferred = infer_jeroen_tariff(market, known)
                        if inferred is not None:
                            tariff = [inferred[0], inferred[1]]
                        else:
                            tariff = [self.fallback_tax, self.fallback_vat]
                    tax, vat = tariff
                    forecast_records = [
                        {**record, "source": "forecast"}
                        for record in apply_jeroen_tariff(market, tax, vat)
                    ]
                    forecast_updated = now.isoformat()
                else:
                    errors.append("forecast:empty")
            except Exception as err:  # noqa: BLE001 - forecast is best effort
                errors.append(f"forecast:{type(err).__name__}")
                if previous.get("error") != ";".join(errors):
                    _LOGGER.warning(
                        "Could not fetch Jeroen.nl forecast page: %s",
                        type(err).__name__,
                    )

        if records:
            for record in records:
                kept[record["time"]] = record
        if forecast_records:
            # Replace old forecast records with the fresh public forecast, but
            # keep API-fetched prices for today/tomorrow.
            for key_time in [
                k
                for k, r in kept.items()
                if r.get("source") == "forecast"
            ]:
                kept.pop(key_time, None)
            for record in forecast_records:
                try:
                    day = dt.datetime.fromisoformat(record["time"]).date()
                except ValueError:
                    continue
                existing = kept.get(record["time"])
                if (
                    existing is not None
                    and existing.get("source") != "forecast"
                    and day <= tomorrow
                ):
                    continue
                kept[record["time"]] = record

        if not kept:
            result = {
                **previous,
                "prices": previous.get("prices") or [],
                "error": ";".join(errors) or "empty",
            }
            await self._save_cache(result)
            return result

        prices = sorted(
            kept.values(),
            key=lambda record: dt.datetime.fromisoformat(record["time"]),
        )
        changed = bool(records or forecast_records)
        result = {
            "prices": prices,
            "home": supplier or previous.get("home"),
            "updated": now.isoformat() if changed else previous.get("updated"),
            "error": ";".join(errors) if errors else None,
            "tariff": tariff,
            "forecast_updated": forecast_updated,
        }
        await self._save_cache(result)
        return result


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
        #: Recent lowest-cell voltage samples (monotonic, 2h window) for detecting
        #: fast voltage sag before the BMS protection limit is reached.
        self._cell_history: list[tuple[dt.datetime, int]] = []
        self._bms_warning_state: tuple[str, tuple[str, ...]] | None = None
        self._bms_notification_active: bool = False
        self._bms_mobile_active: bool = False
        self._bms_mobile_last_at: dt.datetime | None = None
        self._extra_safety_margin_pending: int = 0
        self._high_price_notice_sig: tuple[str, float, float, float] | None = None
        self._high_price_notification_active: bool = False
        #: Display-only demo plan for the cell-balancing protocol; never written.
        self._demo_cell_balance_payload: dict[str, Any] | None = None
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
        #: Cached tax-profile files; loaded in the executor at setup so the
        #: event loop never scans/reads YAML during a plan save.
        self._tax_profile_cache: dict[int, dict[str, Any]] | None = None
        #: Integration version, filled by async_setup_entry; avoids blocking
        #: manifest reads on the event loop when prerequisites are requested.
        self.integration_version: str = "unknown"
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
        self._published_tomorrow_price_sig: str | None = None
        #: Whether the quarter-hour re-check may write a new plan by itself.
        self.auto_replan_enabled: bool = bool(
            entry.options.get(CONF_AUTO_REPLAN, DEFAULT_AUTO_REPLAN)
        )
        #: Planner manual mode: "auto" | "permanent" | "until_tomorrow"
        self.planner_manual_mode: str = "auto"
        self.planner_manual_resume_at: str | None = None
        #: Last failed automatic re-plan, shown as a warning on the planner card.
        self.auto_replan_error: dict[str, str] | None = None
        #: True until the startup recalculation after HA start has completed.
        self.startup_initializing: bool = True
        #: Integration-owned consumption CSV writer state.
        self._last_energy_csv_slot: dt.datetime | None = None
        self._last_energy_csv_price: float | None = None
        self._last_energy_csv_totals: tuple[float, float, float, float] | None = None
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
        #: Optional Jeroen.nl price coordinator backing the price sensor/planner.
        self.jeroen_price_coordinator: JeroenPriceCoordinator | None = None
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
        manual = self.planner_manual_mode not in ("auto", "aggressive")
        if (self._plan or {}).get("windows") and not manual:
            return
        wins = list((self.data or {}).get("windows", {}).values())
        if not wins:
            return
        if not isinstance(self._plan, dict):
            self._plan = {}
        now = dt.datetime.now(dt.UTC).astimezone()
        if manual:
            # The inverter is the source of truth for a manual schedule. Rebuild
            # the displayed today/tomorrow windows from its registers so a
            # stale plan store (or a startup price update) cannot hide the
            # freshly restored windows after reboot.
            today_bit = day_bit(now)
            tomorrow_bit = day_bit(now + dt.timedelta(days=1))
            today_wins = [w for w in wins if w.mask & today_bit]
            tomorrow_wins = [w for w in wins if w.mask & tomorrow_bit]
            self._plan["windows"] = [window_to_dict(w) for w in today_wins]
            if tomorrow_wins:
                prev = self._plan.get("tomorrow") or {}
                self._plan["tomorrow"] = {
                    "windows": [window_to_dict(w) for w in tomorrow_wins],
                    "reasons": prev.get("reasons") or [],
                    "summary": prev.get("summary") or "",
                    "notes": prev.get("notes") or [],
                }
            else:
                self._plan["tomorrow"] = None
            self._slot_schedule = []
            self._plan["slot_schedule"] = []
            try:
                rolling_candidates = list(today_wins)
                rolling_candidates.extend(tomorrow_wins)
                self._plan["rolling_windows"] = [
                    window_to_dict(w)
                    for w in self._rolling_windows_for_inverter(rolling_candidates, now)
                ]
            except Exception:
                pass
            if not self._plan.get("summary"):
                self._plan["summary"] = self._t("log.loaded_from_inverter")
        else:
            self._plan["windows"] = [window_to_dict(w) for w in wins]
            self._plan["summary"] = self._t("log.loaded_from_inverter")
        self._plan["planned_at"] = now.isoformat(timespec="seconds")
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
            if mode in ("auto", "aggressive", "permanent", "until_tomorrow", "keep_today", "keep_tomorrow"):
                self.planner_manual_mode = mode
            self.planner_manual_resume_at = stored.get("planner_manual_resume_at")
            if "planner_manual_mode" not in stored:
                # Very old plan stores had no explicit mode; keep auto replan on.
                self.planner_manual_mode = "auto"
                self.planner_manual_resume_at = None
            if "auto_replan_enabled" in stored:
                self.auto_replan_enabled = bool(stored.get("auto_replan_enabled"))
            else:
                self.auto_replan_enabled = self.planner_manual_mode in ("auto", "aggressive")
            # manual modes always disable auto replan
            if self.planner_manual_mode not in ("auto", "aggressive"):
                self.auto_replan_enabled = False
            if "write_blocked" in stored:
                self.write_blocked = bool(stored.get("write_blocked"))
            if self.planner_manual_mode not in ("auto", "aggressive"):
                # Manual schedules must survive reboot and must not be replaced
                # by a stale rolling ABC slot schedule from an earlier auto plan.
                self._slot_schedule = []
                self._plan["slot_schedule"] = []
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
            for p in sorted(base.glob('activity-*.json'), reverse=True):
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

    def _pv_forecast_remaining(self) -> float | None:
        """The PV forecast that is still ahead for today, in kWh (or ``None``)."""
        entity = str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY))
        state = self._state(entity)
        if state is None or state.state in ("unknown", "unavailable"):
            return None
        return _as_float(state.state)

    def _pv_forecast_slots(self, now: dt.datetime, slot_minutes: int = 15) -> dict[dt.datetime, float]:
        """Per-15-min PV forecast (kWh per slot) from hourly forecast attributes.

        Supports Solcast detailedHourly (pv_estimate/pv_estimation per hour) and
        forecast_solar-style wh_hours/watts. Hour values are split into 4 equal
        15-minute segments.
        """
        out: dict[dt.datetime, float] = {}
        slot_hours = slot_minutes / 60.0

        # Prefer the battery-controller 15-minute PV forecast: it is the same
        # series the planner card graph displays.
        bc_state = self._state("sensor.battery_controller_pv_voorspelling")
        if bc_state is not None:
            bc_attrs = bc_state.attributes or {}
            bc_series = bc_attrs.get("total_forecast_kw")
            if not isinstance(bc_series, (list, tuple)):
                ac_series = bc_attrs.get("forecast_kw")
                dc_series = bc_attrs.get("dc_forecast_kw")
                ac_list = list(ac_series) if isinstance(ac_series, (list, tuple)) else []
                dc_list = list(dc_series) if isinstance(dc_series, (list, tuple)) else []
                if ac_list or dc_list:
                    bc_series = [
                        float(ac_list[i] if i < len(ac_list) else 0.0)
                        + float(dc_list[i] if i < len(dc_list) else 0.0)
                        for i in range(max(len(ac_list), len(dc_list)))
                    ]
                else:
                    bc_series = []
            if bc_series:
                bc_interval = max(1, int(bc_attrs.get("forecast_interval_minutes") or 15))
                base_moment = getattr(bc_state, "last_updated", None)
                if isinstance(base_moment, dt.datetime):
                    bc_start = base_moment.astimezone() if base_moment.tzinfo else base_moment.replace(tzinfo=now.tzinfo)
                else:
                    bc_start = now
                if bc_interval < 60:
                    bc_start = bc_start.replace(
                        minute=(bc_start.minute // bc_interval) * bc_interval,
                        second=0,
                        microsecond=0,
                    )
                else:
                    bc_start = bc_start.replace(minute=0, second=0, microsecond=0)
                for i, raw_kw in enumerate(bc_series):
                    try:
                        kw = max(0.0, float(raw_kw))
                    except (TypeError, ValueError):
                        continue
                    # Ignore model noise (e.g. 0.028 kW at night) below 50 W.
                    if kw < 0.05:
                        continue
                    slot_start = bc_start + dt.timedelta(minutes=i * bc_interval)
                    kwh = kw * bc_interval / 60.0
                    if bc_interval <= slot_minutes:
                        key = slot_start.replace(second=0, microsecond=0)
                        out[key] = out.get(key, 0.0) + kwh
                    else:
                        segments = max(1, int(round(bc_interval / slot_minutes)))
                        per = kwh / segments
                        for j in range(segments):
                            key = (slot_start + dt.timedelta(minutes=j * slot_minutes)).replace(second=0, microsecond=0)
                            out[key] = out.get(key, 0.0) + per
                if out:
                    return out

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
        def dist(day: dt.date, total_kwh: float, start_h: int = 7, end_h: int = 21) -> None:
            hours = list(range(start_h, end_h))
            if not hours or total_kwh <= 0:
                return
            weights = []
            for h in hours:
                x = (h + 0.5 - start_h) / max(1, (end_h - start_h))
                w = math.sin(math.pi * x)
                weights.append(max(0.0, w))
            s = sum(weights) or 1.0
            for h, w in zip(hours, weights):
                add_hour(dt.datetime.combine(day, dt.time(hour=h), tzinfo=now.tzinfo), total_kwh * w / s)

        today = now.date()
        rem = self._pv_forecast_remaining()
        if rem is not None and rem > 0:
            dist(today, rem, start_h=max(7, now.hour), end_h=21)
        else:
            today_total = _as_float((self._state("sensor.energy_production_today") or type("S", (), {"state": ""})()).state)
            if today_total and today_total > 0:
                dist(today, today_total, 7, 21)
        tomorrow_total = _as_float((self._state("sensor.energy_production_tomorrow") or type("S", (), {"state": ""})()).state)
        if tomorrow_total and tomorrow_total > 0:
            dist(today + dt.timedelta(days=1), tomorrow_total, 7, 21)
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
        """Meteo/weather entities for profile binning (local sensors ignored)."""
        entities: list[str] = []
        for key, default in (
            (CONF_PROFILE_TEMP_ENTITY, DEFAULT_PROFILE_TEMP_ENTITY),
            (CONF_PROFILE_TEMP_FALLBACK, DEFAULT_PROFILE_TEMP_FALLBACK),
        ):
            value = str(self._option(key, default) or "").strip()
            if value and value.startswith("weather.") and value not in entities:
                entities.append(value)
        weather = str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY) or "").strip()
        if weather and weather.startswith("weather.") and weather not in entities:
            entities.append(weather)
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
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date()
        # Drop stale keys from forecasts captured on earlier days; historical
        # days use the recorded profile temperatures instead.
        temps = {
            key: float(value)
            for key, value in self._forecast_day_temps.items()
            if key >= today.isoformat()
        }
        today_key = today.isoformat()
        if today_key not in temps:
            current = self._profile_default_temp()
            if current is not None:
                temps[today_key] = current
        # Daily forecasts can be shorter than the 7-day planner horizon.
        # Extend the last known forecast value instead of jumping back to the
        # current temperature (which is often several degrees off).
        last_temp: float | None = None
        for offset in range(PLANNER_HORIZON_DAYS + 1):
            key = (today + dt.timedelta(days=offset)).isoformat()
            if key in temps:
                last_temp = float(temps[key])
            elif last_temp is not None:
                temps[key] = last_temp
        return temps

    @staticmethod
    def _rounded_test_temp(value: Any) -> float | None:
        """Return a whole-degree test temperature, or ``None`` when unset."""
        if value is None or value == "":
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        if number != number or number in (float("inf"), float("-inf")):
            return None
        return float(int(round(number)))

    def _test_temp_overrides(
        self, overrides: Mapping[str, Any] | None
    ) -> tuple[float | None, float | None]:
        data = overrides or {}
        return (
            self._rounded_test_temp(data.get("test_today_temp")),
            self._rounded_test_temp(data.get("test_tomorrow_temp")),
        )

    def available_test_temps(self) -> list[int]:
        """Whole-degree temperatures that have at least one usable past day."""
        profile = self._profile or {}
        day_loads = profile.get("day_loads")
        day_temps = profile.get("day_temps")
        if not isinstance(day_loads, Mapping) or not isinstance(day_temps, Mapping):
            return []
        today = dt.datetime.now(dt.UTC).astimezone().date()
        temps: set[int] = set()
        for key, raw_temp in day_temps.items():
            try:
                day = dt.date.fromisoformat(str(key))
                temp = float(raw_temp)
            except (TypeError, ValueError):
                continue
            if day >= today:
                continue
            loads = day_loads.get(key)
            if not isinstance(loads, list) or len(loads) != QUARTERS:
                continue
            temps.add(int(round(temp)))
        return sorted(temps)

    @staticmethod
    def _select_profile_day(
        target_temp: float,
        today: dt.date,
        day_loads: Mapping[str, Any],
        day_temps: Mapping[str, Any],
    ) -> tuple[str, list[float], float, bool] | None:
        """Pick the most recent past day matching the rounded target temp.

        If no past day rounds to the same temperature, use the closest daily
        mean temperature and prefer the lower one on a tie. Among equally good
        dates the most recent day wins.
        """
        candidates: list[tuple[dt.date, str, float, list[float]]] = []
        for key, raw_temp in day_temps.items():
            try:
                day = dt.date.fromisoformat(str(key))
                temp = float(raw_temp)
            except (TypeError, ValueError):
                continue
            if day >= today:
                continue
            loads = day_loads.get(key)
            if not isinstance(loads, list) or len(loads) != QUARTERS:
                continue
            try:
                values = [float(v) for v in loads]
            except (TypeError, ValueError):
                continue
            candidates.append((day, str(key), temp, values))
        if not candidates:
            return None
        target_rounded = int(round(float(target_temp)))
        exact = [c for c in candidates if int(round(c[2])) == target_rounded]
        if exact:
            _day, key, temp, values = max(exact, key=lambda c: c[0])
            return key, values, temp, True
        _day, key, temp, values = min(
            candidates,
            key=lambda c: (abs(c[2] - float(target_temp)), c[2], -c[0].toordinal()),
        )
        return key, values, temp, False

    def _matched_day_profiles(
        self,
        test_today: float | None = None,
        test_tomorrow: float | None = None,
    ) -> tuple[dict[str, list[float]], dict[str, dict[str, Any]]]:
        """Load curves selected from history for today and tomorrow."""
        profile = self._profile or {}
        day_loads = profile.get("day_loads")
        day_temps = profile.get("day_temps")
        if not isinstance(day_loads, Mapping) or not isinstance(day_temps, Mapping):
            return {}, {}
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        temps = self._profile_day_temps()
        current_temp = temps.get(today.isoformat())
        tomorrow_temp = temps.get(tomorrow.isoformat())
        days: dict[str, list[float]] = {}
        matches: dict[str, dict[str, Any]] = {}
        targets = [
            (today, test_today if test_today is not None else current_temp, test_today is not None),
            (
                tomorrow,
                test_tomorrow if test_tomorrow is not None else tomorrow_temp,
                test_tomorrow is not None,
            ),
        ]
        # Use the same historical-day matching for the rest of the rolling
        # horizon instead of falling back to a single current-temperature bin.
        for offset in range(2, PLANNER_HORIZON_DAYS + 1):
            target_day = today + dt.timedelta(days=offset)
            target_temp = temps.get(target_day.isoformat())
            if target_temp is not None:
                targets.append((target_day, target_temp, False))
        for target_day, target_temp, is_test in targets:
            if target_temp is None:
                continue
            found = self._select_profile_day(float(target_temp), today, day_loads, day_temps)
            if found is None:
                continue
            source_key, values, source_temp, exact = found
            days[target_day.isoformat()] = values
            info: dict[str, Any] = {
                "target_temp": round(float(target_temp), 2),
                "target_rounded": int(round(float(target_temp))),
                "source_date": source_key,
                "source_temp": round(float(source_temp), 2),
                "exact": exact,
            }
            if is_test:
                info["test"] = True
                info["requested_temp"] = int(round(float(target_temp)))
            matches[target_day.isoformat()] = info
        return days, matches

    def _load_profile_sequence(
        self,
        test_today: float | None = None,
        test_tomorrow: float | None = None,
    ) -> list[float] | dict[str, Any] | None:
        """The house-load profile for the planner.

        Returns a dict with the matched historical day curves for today and
        tomorrow when available; otherwise the temperature-bin dict, the flat
        96-slot list, or ``None`` to fall back to standby.
        """
        if not self._profile_enabled():
            return None
        profile = self._profile or {}
        load = profile.get("load")
        if not isinstance(load, list) or len(load) != QUARTERS:
            return None
        flat = [float(value) for value in load]
        temp_bins = profile.get("temp_bins")
        matched_days, matches = self._matched_day_profiles(test_today, test_tomorrow)
        if matched_days:
            return {
                "flat": flat,
                "temp_bins": temp_bins if isinstance(temp_bins, dict) else {},
                "day_temps": self._profile_day_temps(),
                "bin_c": float(profile.get("bin_c", TEMP_BIN_C)),
                "default_temp_c": self._profile_default_temp(),
                "days": matched_days,
                "matches": matches,
            }
        if isinstance(temp_bins, dict) and temp_bins:
            return {
                "flat": flat,
                "temp_bins": temp_bins,
                "day_temps": self._profile_day_temps(),
                "bin_c": float(profile.get("bin_c", TEMP_BIN_C)),
                "default_temp_c": self._profile_default_temp(),
            }
        return flat

    def _profile_payload_from_sequence(
        self,
        sequence: Any,
        test_today: float | None = None,
        test_tomorrow: float | None = None,
    ) -> dict[str, Any]:
        """Compact per-day curves and source metadata for the planner card."""
        days: dict[str, list[float]] = {}
        matches: dict[str, dict[str, Any]] = {}
        if isinstance(sequence, Mapping):
            raw_days = sequence.get("days")
            if isinstance(raw_days, Mapping):
                for key, values in raw_days.items():
                    if isinstance(values, (list, tuple)) and values:
                        days[str(key)] = [float(v) for v in values]
            raw_matches = sequence.get("matches")
            if isinstance(raw_matches, Mapping):
                matches = {
                    str(k): dict(v)
                    for k, v in raw_matches.items()
                    if isinstance(v, Mapping)
                }
        stored = self._profile or {}
        raw_imports = stored.get("day_imports")
        raw_exports = stored.get("day_exports")
        imports: dict[str, list[float]] = {}
        exports: dict[str, list[float]] = {}
        for day_key, info in matches.items():
            source = str(info.get("source_date") or "")
            imp = raw_imports.get(source) if isinstance(raw_imports, Mapping) else None
            if isinstance(imp, (list, tuple)):
                imports[day_key] = [float(v) for v in imp]
            exp = raw_exports.get(source) if isinstance(raw_exports, Mapping) else None
            if isinstance(exp, (list, tuple)):
                exports[day_key] = [float(v) for v in exp]
        return {
            "days": days,
            "imports": imports,
            "exports": exports,
            "matches": matches,
            "test_today_temp": test_today,
            "test_tomorrow_temp": test_tomorrow,
            "available_temps": self.available_test_temps(),
        }

    def planner_profile_payload(
        self, overrides: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        test_today, test_tomorrow = self._test_temp_overrides(overrides or {})
        sequence = self._load_profile_sequence(test_today, test_tomorrow)
        return self._profile_payload_from_sequence(sequence, test_today, test_tomorrow)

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
        load_state = self._state(load_entity)
        if load_state is None:
            # Entity not loaded yet (often at startup); keep the persisted
            # profile rather than replacing it with an empty one.
            return None
        load_attrs = getattr(load_state, "attributes", None) or {}
        load_unit = str(load_attrs.get("unit_of_measurement") or "").strip().lower()
        load_is_energy = (
            str(load_attrs.get("device_class") or "").strip().lower() == "energy"
            or load_unit in ("wh", "kwh", "mwh")
        )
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

        def _stat_moment(raw: Any) -> dt.datetime | None:
            if raw is None:
                return None
            if isinstance(raw, dt.datetime):
                moment = raw if raw.tzinfo else raw.replace(tzinfo=dt.UTC)
                return moment.astimezone()
            try:
                sv = float(raw)
            except (TypeError, ValueError):
                return None
            if sv > 1_000_000_000_000:
                sv /= 1000.0
            return dt.datetime.fromtimestamp(sv, dt.UTC).astimezone()

        if load_is_energy:
            # A cumulative energy sensor gives the real house consumption
            # without the negative PV values of a net power sensor. Use hourly
            # `change` (kWh/h = kW average) for the full recorded history.
            load_points = []
            try:
                energy_res = recorder_stats.statistics_during_period(
                    self.hass,
                    start,
                    now,
                    statistic_ids={load_entity},
                    period="hour",
                    units=None,
                    types={"change"},
                )
            except Exception:
                energy_res = {}
            if load_unit == "mwh":
                energy_to_w = 1_000_000.0
            elif load_unit == "wh":
                energy_to_w = 1.0
            else:
                energy_to_w = 1000.0
            hourly_energy: dict[dt.date, dict[int, float]] = {}
            for row in energy_res.get(load_entity) or []:
                moment = _stat_moment(row.get("start"))
                change = row.get("change")
                if moment is None or change is None:
                    continue
                value = float(change)
                if value < -1e-6:
                    continue
                hourly_energy.setdefault(moment.date(), {})[moment.hour] = max(
                    0.0, value
                )
            for day, hours in sorted(hourly_energy.items()):
                if len(hours) < 20:
                    continue
                total_day = sum(hours.values())
                # Skip corrupted meter jumps/resets (one 419 kWh hour was
                # otherwise enough to flatten every other day).
                if total_day > 150.0 or max(hours.values()) > 50.0:
                    continue
                day_start = dt.datetime.combine(
                    day, dt.time(0, 0), tzinfo=now.tzinfo
                )
                for hour, kwh in hours.items():
                    base_w = kwh * energy_to_w
                    for qi in range(4):
                        load_points.append(
                            (
                                day_start
                                + dt.timedelta(hours=hour, minutes=15 * qi),
                                base_w,
                            )
                        )
        else:
            # Clamp negative samples (e.g. net PV feed-in) before averaging so
            # they cannot cancel real house load.
            load_points = [
                (moment, max(0.0, float(value)))
                for moment, value in self._profile_points(result.get(load_entity))
            ]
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

        # Extend history when 5-minute data is short.
        have_profile_days = {p[0].date() for p in load_points}
        if not load_is_energy and len(have_profile_days) < days:
            # Prefer hourly power means (clamped non-negative) so negative PV
            # hours do not turn a full day into a half-day profile.
            try:
                hourly_res = recorder_stats.statistics_during_period(
                    self.hass,
                    start,
                    now,
                    statistic_ids={load_entity},
                    period="hour",
                    units=None,
                    types={"mean"},
                )
            except Exception:
                hourly_res = {}
            hourly_by_day: dict[dt.date, dict[dt.datetime, float]] = {}
            for moment, value in self._profile_points(hourly_res.get(load_entity)):
                day = moment.date()
                if day in have_profile_days:
                    continue
                hour_start = moment.replace(minute=0, second=0, microsecond=0)
                hourly_by_day.setdefault(day, {})[hour_start] = max(0.0, float(value))
            for day, hours in hourly_by_day.items():
                if len(hours) < 20:
                    continue
                for hour_start, base_w in hours.items():
                    for qi in range(4):
                        load_points.append(
                            (
                                hour_start + dt.timedelta(minutes=15 * qi),
                                base_w,
                            )
                        )
            have_profile_days = {p[0].date() for p in load_points}

        # Last-resort daily synthesis for days without hourly data.
        if not load_is_energy and len(have_profile_days) < days:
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
                day_moment = _stat_moment(row.get("start"))
                dm = row.get("mean")
                if day_moment is None or dm is None:
                    continue
                day = day_moment.date()
                if day in have_profile_days:
                    continue
                base_w = max(0.0, float(dm))
                for qi in range(96):
                    moment = dt.datetime.combine(day, dt.time(0, 0), tzinfo=now.tzinfo) + dt.timedelta(minutes=15 * qi)
                    load_points.append((moment, base_w * shape_ratios[qi]))
            # grid daily synthesis (for import/export split approximation not possible from mean; skip)
        if len({p[0].date() for p in load_points}) > len(have_profile_days):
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
        _LOGGER.debug("Profile temp fallback check: merged=%s days=%s min=%s", len(day_temps_merged), days, min(days,14))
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
                    _LOGGER.debug("Profile temp fallback day-count failed %s: %s", eid, err)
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
                        _LOGGER.debug("Profile temp fallback hour-res %s keys=%s rows=%s stat_days=%s sample=%s", eid, list(t_res_h.keys())[:3], len(rows_h), stat_days_h, sample_start)
                        if stat_days_h > stat_days:
                            stat_days = stat_days_h
                            hourly_only = True
                    except Exception as err:
                        _LOGGER.debug("Profile temp fallback hour-count failed %s: %s", eid, err)
                if stat_days <= best_days and not (known_stat and stat_days > 0):
                    return
                _LOGGER.debug("Profile temp fallback fetch %s hourly_only=%s stat_days=%s", eid, hourly_only, stat_days)
                tp = []
                if not hourly_only:
                    try:
                        t_result2 = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids={eid}, period="5minute", units=None, types={"mean"}
                        )
                        tp = self._profile_points(t_result2.get(eid))
                    except Exception as err:
                        _LOGGER.debug("Profile temp fallback 5m-pts failed %s: %s", eid, err)
                        tp = []
                if not tp:
                    try:
                        t_result2 = recorder_stats.statistics_during_period(
                            self.hass, start, now, statistic_ids={eid}, period="hour", units=None, types={"mean"}
                        )
                        tp = self._profile_points(t_result2.get(eid))
                    except Exception as err:
                        _LOGGER.debug("Profile temp fallback hour-pts failed %s: %s", eid, err)
                        tp = []
                _LOGGER.debug("Profile temp fallback points %s tp=%s", eid, len(tp))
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
                _LOGGER.debug("Profile temp fallback candidate %s: stat_days=%s merged=%s", eid, stat_days, len(merged2))
                if len(merged2) > best_days:
                    best_days = len(merged2)
                    best_eid = eid
                    day_temps_merged = merged2

            for eid, cur in (temp_cands or []):
                _try_temp_eid(eid, cur)
            # Statistic-only outdoor sensors imported from another HA (no state entity).
            for eid in ("sensor.buiten_temperature_avg", "sensor.outside_temperature_avg", "sensor.openweathermap_temperature"):
                if any(e == eid for e, _ in (temp_cands or [])):
                    continue
                _try_temp_eid(eid, None, known_stat=True)
            if best_eid:
                temp_history_warning = f"used_fallback_temp:{best_eid}"
        if not day_temps_merged:
            temp_history_warning = "no_historic_temperature_data"
        elif len(day_temps_merged) < min(days, 7):
            temp_history_warning = temp_history_warning or f"sparse_temp_history:{len(day_temps_merged)}d"

        day_loads: dict[str, list[float]] = {}
        day_temps_out: dict[str, float] = {}
        day_imports: dict[str, list[float]] = {}
        day_exports: dict[str, list[float]] = {}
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

            # Keep each past day's own quarter-hour load curve and daily mean
            # temperature, so the planner can reuse the most recent day with a
            # matching rounded temperature instead of averaging a temperature bin.
            points_by_day: dict[dt.date, list[tuple[dt.datetime, float]]] = {}
            for moment, value in load_points:
                points_by_day.setdefault(moment.date(), []).append((moment, value))
            for day, points in points_by_day.items():
                temp = day_temps_merged.get(day)
                if temp is None:
                    continue
                covered = {(m.hour * 60 + m.minute) // 15 for m, _ in points}
                if len(covered) < 90:
                    continue
                quarter_w = average_by_quarter(points)
                if not any(v > 0 for v in quarter_w):
                    continue
                day_loads[day.isoformat()] = [
                    round(max(0.0, float(v)) / 1000.0, 4) for v in quarter_w
                ]
                day_temps_out[day.isoformat()] = round(float(temp), 2)

            def _day_grid_curves(
                points: list[tuple[dt.datetime, float]],
            ) -> dict[str, list[float]]:
                grouped: dict[dt.date, list[tuple[dt.datetime, float]]] = {}
                for moment, value in points:
                    grouped.setdefault(moment.date(), []).append((moment, value))
                curves: dict[str, list[float]] = {}
                for day, day_points in grouped.items():
                    key = day.isoformat()
                    if key not in day_loads:
                        continue
                    covered = {(m.hour * 60 + m.minute) // 15 for m, _ in day_points}
                    if len(covered) < 90:
                        continue
                    quarter_w = average_by_quarter(day_points)
                    curves[key] = [
                        round(max(0.0, float(v)) / 1000.0, 4) for v in quarter_w
                    ]
                return curves

            day_imports = _day_grid_curves(imports)
            day_exports = _day_grid_curves(exports)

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
        if day_loads:
            data["day_loads"] = day_loads
            data["day_temps"] = day_temps_out
        if day_imports:
            data["day_imports"] = day_imports
        if day_exports:
            data["day_exports"] = day_exports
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
            profile = await self._async_recorder_job(self._collect_profile, temp_cands)
        except Exception:  # pragma: no cover - executor/DB hiccups
            _LOGGER.warning("Could not build the consumption profile", exc_info=True)
            return self._profile
        if profile is not None:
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

    async def _async_record_energy_csv(self) -> None:
        """Write one quarter-hour P1/counter row into /config/goodwe_tou CSV."""
        from pathlib import Path
        from .invoice import append_energy_csv_row

        now = dt.datetime.now().astimezone()
        slot_minute = (now.minute // 15) * 15
        slot = now.replace(minute=slot_minute, second=0, microsecond=0)
        if getattr(self, "_last_energy_csv_slot", None) == slot:
            return

        ct1 = self._float_state("sensor.p1_meter_energy_import_tariff_1", None)
        ct2 = self._float_state("sensor.p1_meter_energy_import_tariff_2", None)
        pt1 = self._float_state("sensor.p1_meter_energy_export_tariff_1", None)
        pt2 = self._float_state("sensor.p1_meter_energy_export_tariff_2", None)
        if None in (ct1, ct2, pt1, pt2):
            return

        price = None
        try:
            slots = self._price_slots_for({})
            nearest = None
            for ps in slots:
                t = ps.time
                if t.tzinfo is None:
                    t = t.replace(tzinfo=slot.tzinfo)
                local = t.astimezone(slot.tzinfo).replace(second=0, microsecond=0)
                if local == slot:
                    price = float(ps.price)
                    break
                if local <= slot and (nearest is None or local > nearest[0]):
                    nearest = (local, float(ps.price))
            if price is None and nearest is not None and (slot - nearest[0]).total_seconds() <= 3600:
                price = nearest[1]
        except Exception:
            price = None
        if price is None:
            price = getattr(self, "_last_energy_csv_price", None)
        if price is None:
            return

        prev = getattr(self, "_last_energy_csv_totals", None)
        if prev is not None:
            imp_delta = max(0.0, (float(ct1) + float(ct2)) - (prev[0] + prev[1]))
            exp_delta = max(0.0, (float(pt1) + float(pt2)) - (prev[2] + prev[3]))
        else:
            imp_delta = 0.0
            exp_delta = 0.0

        row = {
            "tijd": slot.strftime("%Y.%m.%d-%H:%M:%S"),
            "consumptie[kWh]": f"{imp_delta:.3f}",
            "production[kWh]": f"{exp_delta:.3f}",
            "Prod Tarif 1[kWh]": f"{float(pt1):.3f}",
            "Prod Tarif 2 [kWh]": f"{float(pt2):.3f}",
            "Cons Tarif 1 [kWh]": f"{float(ct1):.3f}",
            "Cons Tarif 2[kWh]": f"{float(ct2):.3f}",
            "gasverbruik [m3]": "",
            "temp[deg]": "",
            "graad dag[deg]": "",
            "kwh-kwartierprijs (entso)": "",
            "kwh prijs Tibber": f"{float(price):.5f}",
        }
        base = Path(self.hass.config.path("goodwe_tou"))
        await self.hass.async_add_executor_job(append_energy_csv_row, base, row, slot)
        self._last_energy_csv_totals = (float(ct1), float(ct2), float(pt1), float(pt2))
        self._last_energy_csv_price = float(price)
        self._last_energy_csv_slot = slot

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
            soc_entity = self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY)
            add(self._t("prereq.goodwe_name"), soc is not None, self._t("prereq.detail_soc", entity=soc_entity), True, self._t("prereq.tested_goodwe"))
            batt_candidates = ['sensor.goodwe_battery_power', 'sensor.battery_power']
            batt_found = next((e for e in batt_candidates if self._state(e) is not None), None)
            add(self._t("prereq.battery_power"), batt_found is not None, batt_found or " / ".join(batt_candidates), True, "")
            pv = self._state(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY))
            add(self._t("prereq.pv_entity"), pv is not None, str(self._option(CONF_PV_ENTITY, DEFAULT_PV_ENTITY)), True, "")

            # P1 meter
            from .const import CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY
            p1 = self._state(self._option(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY))
            add(self._t("prereq.p1_meter"), p1 is not None, str(self._option(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY)), True, self._t("prereq.tested_p1"))
            # price source
            src = self._option(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE)
            price = self._state(self._option(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY))
            tibber = self.hass.services.has_service('tibber','get_prices')
            if src == 'tibber':
                add(self._t("prereq.tibber"), tibber, "service tibber.get_prices", True, self._t("prereq.tested_tibber"))
            else:
                add(self._t("prereq.price_entity"), price is not None, str(self._option(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY)), True, self._t("prereq.tested_price_entity"))
            # weather
            weather = self._state(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY))
            add(self._t("prereq.weather"), weather is not None, str(self._option(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY)), False, "")
            # recorder
            rec = 'recorder' in self.hass.config.components
            add(self._t("prereq.recorder"), rec, self._t("prereq.recorder_detail"), True, self._t("prereq.ha_builtin"))
            # solar forecast
            solcast = self._state(self._option(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY))
            add(self._t("prereq.solcast"), solcast is not None, str(self._option(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY)), False, self._t("prereq.optional"))
        except Exception as err:
            add(self._t("prereq.error"), False, str(err), False, "")
        # Every configured entity option is checked so the settings page can
        # warn when a copied configuration references entities that do not
        # exist on this Home Assistant instance.
        missing_by_entity: dict[str, dict[str, Any]] = {}

        def note_entity(
            option_key: str,
            default: str,
            *,
            required: bool = False,
            purpose: str = "",
            warn_default: bool = True,
        ) -> None:
            explicit = option_key in (self.config_entry.options or {}) or option_key in (self.config_entry.data or {})
            if not explicit and not warn_default:
                return
            entity_id = str(self._option(option_key, default) or "").strip()
            if not entity_id or "." not in entity_id:
                return
            if self._state(entity_id) is not None:
                return
            entry = missing_by_entity.setdefault(
                entity_id,
                {
                    "entity_id": entity_id,
                    "options": [],
                    "purposes": [],
                    "required": False,
                },
            )
            if option_key not in entry["options"]:
                entry["options"].append(option_key)
            if purpose and purpose not in entry["purposes"]:
                entry["purposes"].append(purpose)
            entry["required"] = bool(entry["required"] or required)

        price_source = str(self._option(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE) or "")
        note_entity(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY, required=True, purpose="SOC")
        note_entity(CONF_PV_ENTITY, DEFAULT_PV_ENTITY, required=True, purpose="PV forecast")
        note_entity(CONF_PV_POWER_ENTITY, DEFAULT_PV_POWER_ENTITY, purpose="PV power")
        note_entity(CONF_LOAD_ENTITY, DEFAULT_LOAD_ENTITY, purpose="house load")
        note_entity(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY, required=True, purpose="P1 meter")
        note_entity(
            CONF_PRICE_ENTITY,
            DEFAULT_PRICE_ENTITY,
            required=price_source not in (PRICE_SOURCE_TIBBER, PRICE_SOURCE_JEROEN),
            purpose="electricity price",
        )
        note_entity(CONF_EXPORT_PRICE_ENTITY, "", purpose="export price")
        note_entity(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY, purpose="weather/temperature")
        note_entity(CONF_PROFILE_LOAD_ENTITY, DEFAULT_PROFILE_LOAD_ENTITY, purpose="profile load")
        note_entity(CONF_PROFILE_GRID_ENTITY, DEFAULT_PROFILE_GRID_ENTITY, purpose="profile grid")
        note_entity(CONF_PROFILE_TEMP_ENTITY, DEFAULT_PROFILE_TEMP_ENTITY, purpose="profile temperature")
        note_entity(CONF_PROFILE_TEMP_FALLBACK, DEFAULT_PROFILE_TEMP_FALLBACK, purpose="profile temperature fallback")
        note_entity(CONF_GAS_ENTITY, DEFAULT_GAS_ENTITY, purpose="gas", warn_default=False)
        note_entity(CONF_WATER_ENTITY, DEFAULT_WATER_ENTITY, purpose="water", warn_default=False)
        note_entity(CONF_SOLCAST_ENTITY, DEFAULT_SOLCAST_ENTITY, purpose="Solcast", warn_default=False)
        ver = str(getattr(self, "integration_version", "") or "unknown")
        return {
            "checks": checks,
            "integration_version": ver,
            "min_soc": int(self._base_min_soc()),
            "extra_safety_margin": int(self._extra_safety_margin()),
            "effective_min_soc": int(round(self._effective_min_soc())),
            "extra_safety_margin_at": str(self._option(CONF_EXTRA_SAFETY_MARGIN_AT, "") or ""),
            "extra_safety_margin_soc": self._option(CONF_EXTRA_SAFETY_MARGIN_SOC, None),
            "extra_safety_margin_voltage_mv": self._option(CONF_EXTRA_SAFETY_MARGIN_VOLTAGE, None),
            "missing_entities": sorted(
                missing_by_entity.values(),
                key=lambda item: (not item.get("required"), str(item.get("entity_id"))),
            ),
        }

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

        month = await self._async_recorder_job(_sum, start_month)
        year = await self._async_recorder_job(_sum, start_year)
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
        """Compute monthly invoice from the integration-owned CSV in /config/goodwe_tou."""
        from pathlib import Path
        from .invoice import load_all_rows, available_months, compute_invoice

        data_dir = Path(self.hass.config.path("goodwe_tou"))
        rows, csv_names = await self.hass.async_add_executor_job(load_all_rows, data_dir, "nl", None)
        if not rows:
            return {"error": "csv_not_found", "searched_in": str(data_dir), "expected": "verbruiksgegevens_YYYY-MM.csv in /config/goodwe_tou"}
        months = available_months(rows)
        if not month:
            now = dt.datetime.now().date()
            prev = (now.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
            month = prev if prev in months else (months[0] if months else "")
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
        month_csv = f"verbruiksgegevens_{month}.csv"
        inv["csv"] = month_csv if month_csv in csv_names else (csv_names[-1] if csv_names else None)
        inv["csv_files"] = csv_names
        return inv
    def _gas_entity(self) -> str | None:
        """Gas meter entity: configured one, or the first gas sensor available."""
        configured = str(self._option(CONF_GAS_ENTITY, DEFAULT_GAS_ENTITY) or "").strip()
        if configured and self._state(configured) is not None:
            return configured
        for state in self.hass.states.async_all("sensor"):
            attrs = state.attributes or {}
            if str(attrs.get("device_class") or "").lower() != "gas":
                continue
            unit = str(attrs.get("unit_of_measurement") or "").lower()
            if unit in ("m³", "m3", "ft³", "ft3", "cft"):
                return state.entity_id
        return None

    def _water_entity(self) -> str | None:
        """Water meter entity: configured one, or a water total sensor."""
        configured = str(
            self._option(CONF_WATER_ENTITY, DEFAULT_WATER_ENTITY) or ""
        ).strip()
        if configured and self._state(configured) is not None:
            return configured
        for state in self.hass.states.async_all("sensor"):
            attrs = state.attributes or {}
            if str(attrs.get("device_class") or "").lower() != "water":
                continue
            unit = str(attrs.get("unit_of_measurement") or "").strip().lower()
            if unit in (
                "m³",
                "m3",
                "l",
                "liter",
                "litre",
                "ft³",
                "ft3",
                "cft",
            ):
                return state.entity_id
        return None

    def _water_unit_factor(self, entity: str | None = None) -> float:
        entity = entity or self._water_entity()
        state = self._state(entity) if entity else None
        unit = str(
            ((getattr(state, "attributes", None) or {}) if state else {}).get(
                "unit_of_measurement"
            )
            or ""
        ).strip().lower()
        if unit in ("l", "liter", "litre"):
            return 0.001
        if "ft" in unit or unit == "cft":
            return 0.0283168466
        return 1.0

    def _water_daily_usage(
        self, start_d: dt.date, end_d: dt.date
    ) -> dict[str, float]:
        """Actual water use per local day in m³ from recorder statistics."""
        entity = self._water_entity()
        if not entity or end_d < start_d:
            return {}
        try:
            from homeassistant.components.recorder import statistics as recorder_stats
        except Exception:  # pragma: no cover
            return {}
        tz = dt.datetime.now().astimezone().tzinfo
        start = dt.datetime.combine(start_d, dt.time.min, tzinfo=tz)
        end = dt.datetime.combine(
            end_d + dt.timedelta(days=1), dt.time.min, tzinfo=tz
        )
        try:
            result = recorder_stats.statistics_during_period(
                self.hass,
                start,
                end,
                statistic_ids={entity},
                period="day",
                units=None,
                types={"change"},
            )
        except Exception:
            return {}
        factor = self._water_unit_factor(entity)
        usage: dict[str, float] = {}
        for row in result.get(entity) or []:
            moment = self._stat_row_moment(row.get("start"))
            change = row.get("change")
            if moment is None or change is None:
                continue
            key = moment.date().isoformat()
            usage[key] = usage.get(key, 0.0) + max(0.0, float(change)) * factor
        return usage

    def _comfort_temp_c(self) -> float:
        return float(
            self._option(CONF_COMFORT_TEMP_C, DEFAULT_COMFORT_TEMP_C)
            or DEFAULT_COMFORT_TEMP_C
        )

    def _heating_temp_offset_c(self) -> float:
        return float(
            self._option(CONF_HEATING_TEMP_OFFSET_C, DEFAULT_HEATING_TEMP_OFFSET_C)
            or DEFAULT_HEATING_TEMP_OFFSET_C
        )

    def _heating_min_days(self) -> int:
        return max(
            1,
            int(
                self._option(CONF_HEATING_MIN_DAYS, DEFAULT_HEATING_MIN_DAYS)
                or DEFAULT_HEATING_MIN_DAYS
            ),
        )

    def _gas_price_per_m3(self) -> float:
        return max(
            0.0,
            float(self._option(CONF_GAS_PRICE_PER_M3, DEFAULT_GAS_PRICE_PER_M3) or 0),
        )

    def _gas_calorific_kwh_per_m3(self) -> float:
        value = float(
            self._option(
                CONF_GAS_CALORIFIC_KWH_PER_M3,
                DEFAULT_GAS_CALORIFIC_KWH_PER_M3,
            )
            or DEFAULT_GAS_CALORIFIC_KWH_PER_M3
        )
        return max(1.0, value)

    @staticmethod
    def _stat_row_moment(raw: Any) -> dt.datetime | None:
        if raw is None:
            return None
        if isinstance(raw, dt.datetime):
            moment = raw if raw.tzinfo else raw.replace(tzinfo=dt.UTC)
            return moment.astimezone()
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return None
        if value > 1_000_000_000_000:
            value /= 1000.0
        return dt.datetime.fromtimestamp(value, dt.UTC).astimezone()

    def _gas_unit_factor(self, entity: str | None = None) -> float:
        entity = entity or self._gas_entity()
        state = self._state(entity) if entity else None
        unit = str(
            ((getattr(state, "attributes", None) or {}) if state else {}).get(
                "unit_of_measurement"
            )
            or ""
        ).strip().lower()
        if "ft" in unit or unit == "cft":
            return 0.0283168466
        return 1.0

    def _gas_daily_usage(
        self, start_d: dt.date, end_d: dt.date
    ) -> dict[str, float]:
        """Actual gas use per local day in m³ from recorder statistics."""
        entity = self._gas_entity()
        if not entity or end_d < start_d:
            return {}
        try:
            from homeassistant.components.recorder import statistics as recorder_stats
        except Exception:  # pragma: no cover
            return {}
        tz = dt.datetime.now().astimezone().tzinfo
        start = dt.datetime.combine(start_d, dt.time.min, tzinfo=tz)
        end = dt.datetime.combine(end_d + dt.timedelta(days=1), dt.time.min, tzinfo=tz)
        try:
            result = recorder_stats.statistics_during_period(
                self.hass,
                start,
                end,
                statistic_ids={entity},
                period="day",
                units=None,
                types={"change"},
            )
        except Exception:
            return {}
        factor = self._gas_unit_factor(entity)
        usage: dict[str, float] = {}
        for row in result.get(entity) or []:
            moment = self._stat_row_moment(row.get("start"))
            change = row.get("change")
            if moment is None or change is None:
                continue
            key = moment.date().isoformat()
            usage[key] = usage.get(key, 0.0) + max(0.0, float(change)) * factor
        return usage

    def _gas_present_this_year(self, today: dt.date | None = None) -> bool:
        """Whether any gas was actually consumed in the current calendar year."""
        today = today or dt.datetime.now(dt.UTC).astimezone().date()
        usage = self._gas_daily_usage(dt.date(today.year, 1, 1), today)
        return sum(max(0.0, float(v)) for v in usage.values()) > 0.005

    def _recent_day_temps(
        self, start_d: dt.date, end_d: dt.date
    ) -> dict[str, float]:
        """Daily mean temperatures from a recent outdoor temperature sensor."""
        if end_d < start_d:
            return {}
        try:
            from homeassistant.components.recorder import statistics as recorder_stats
        except Exception:  # pragma: no cover
            return {}
        tz = dt.datetime.now().astimezone().tzinfo
        start = dt.datetime.combine(start_d, dt.time.min, tzinfo=tz)
        end = dt.datetime.combine(
            end_d + dt.timedelta(days=1), dt.time.min, tzinfo=tz
        )
        weather_now = self._profile_default_temp()
        skip_words = (
            "inverter",
            "battery",
            "radiator",
            "dewpoint",
            "module",
            "internal",
            "cpu",
            "gpu",
            "disk",
            "vloer",
            "aanvoer",
            "afvoer",
            "goodwe_",
            "mosquitto_broker",
        )
        outdoor_hints = (
            "buiten",
            "outside",
            "outdoor",
            "bresser",
            "7in1",
            "weather",
            "meteo",
            "ambient",
        )
        candidates: list[tuple[int, float, str, bool, str]] = []
        for state in self.hass.states.async_all("sensor"):
            attrs = state.attributes or {}
            if attrs.get("device_class") != "temperature":
                continue
            unit = str(attrs.get("unit_of_measurement") or "").strip().lower()
            if unit not in ("°c", "°f", "c"):
                continue
            label = (
                f"{state.entity_id} {attrs.get('friendly_name') or ''}"
            ).lower()
            if any(word in label for word in skip_words):
                continue
            try:
                current = float(state.state)
            except (TypeError, ValueError):
                current = None
            if (
                current is not None
                and weather_now is not None
                and abs(current - float(weather_now)) > 6.0
            ):
                continue
            distance = (
                abs(current - float(weather_now))
                if current is not None and weather_now is not None
                else 99.0
            )
            outdoor = any(word in label for word in outdoor_hints)
            candidates.append(
                (0 if outdoor else 1, distance, state.entity_id, outdoor, unit)
            )
        candidates.sort()
        cutoff = end_d - dt.timedelta(days=9)
        best: dict[str, float] | None = None
        best_score: tuple[int, int, float] | None = None
        for _, distance, entity_id, outdoor, unit in candidates[:5]:
            try:
                result = recorder_stats.statistics_during_period(
                    self.hass,
                    start,
                    end,
                    statistic_ids={entity_id},
                    period="day",
                    units=None,
                    types={"mean"},
                )
            except Exception:
                continue
            daily: dict[str, float] = {}
            for row in result.get(entity_id) or []:
                moment = self._stat_row_moment(row.get("start"))
                value = row.get("mean")
                if moment is None or value is None:
                    continue
                day = moment.date()
                if day < start_d or day > end_d:
                    continue
                try:
                    temp = float(value)
                except (TypeError, ValueError):
                    continue
                if unit == "°f":
                    temp = (temp - 32.0) * 5.0 / 9.0
                if -30.0 <= temp <= 55.0:
                    daily[day.isoformat()] = round(temp, 2)
            recent_count = sum(
                1
                for key in daily
                if dt.date.fromisoformat(key) >= cutoff
            )
            if recent_count < 2:
                continue
            score = (0 if outdoor else 1, -recent_count, distance)
            if best_score is None or score < best_score:
                best_score = score
                best = daily
        return best or {}

    def _gas_history_day_temps(
        self, start_d: dt.date, end_d: dt.date
    ) -> dict[str, float]:
        """Merge recorded profile temperatures with recent local sensor days."""
        profile = self._profile or {}
        raw = profile.get("day_temps")
        temps: dict[str, float] = {}
        if isinstance(raw, Mapping):
            for key, value in raw.items():
                try:
                    temps[str(key)] = float(value)
                except (TypeError, ValueError):
                    continue
        temps.update(self._recent_day_temps(start_d, end_d))
        return temps

    def _gas_forecast_m3(
        self, temp_c: float | None, model: Mapping[str, Any]
    ) -> float:
        return gas_forecast_m3(temp_c, dict(model) if model else None)

    def _heating_month_sets(
        self, day_temps: Mapping[str, float]
    ) -> tuple[set[str], set[int]]:
        comfort = self._comfort_temp_c()
        offset = self._heating_temp_offset_c()
        min_days = self._heating_min_days()
        months = heating_months(
            day_temps,
            comfort_temp_c=comfort,
            offset_c=offset,
            min_days=min_days,
        )
        counts: dict[str, int] = {}
        for key in day_temps:
            text = str(key)
            if len(text) >= 7:
                counts[text[:7]] = counts.get(text[:7], 0) + 1
        month_numbers = {
            int(month[5:7]) for month in months if len(month) >= 7
        }
        # A future month may only have a few forecast days. Reuse the month
        # number classification from the historical heating seasons.
        for month_key, count in counts.items():
            if month_key in months or count >= min_days:
                continue
            try:
                month_number = int(month_key[5:7])
            except (TypeError, ValueError):
                continue
            if month_number in month_numbers:
                months.add(month_key)
        return months, month_numbers

    @staticmethod
    def _is_heating_day(
        day: dt.date,
        day_key: str,
        day_temps: Mapping[str, float],
        heating_keys: set[str],
        month_numbers: set[int],
    ) -> bool:
        if day_key[:7] in heating_keys:
            return True
        if day_key in day_temps:
            return False
        return day.month in month_numbers

    def _gas_split_context(
        self,
        today: dt.date,
        history_temps: Mapping[str, float],
        all_temps: Mapping[str, float],
        heating_keys: set[str],
        month_numbers: set[int],
    ) -> dict[str, Any]:
        history_start = today - dt.timedelta(days=365)
        gas_usage = self._gas_daily_usage(
            history_start, today - dt.timedelta(days=1)
        )
        water_usage = self._water_daily_usage(
            history_start, today - dt.timedelta(days=1)
        )
        water_samples: list[tuple[dt.date, float, float]] = []
        nonheating_gas: list[float] = []
        for key, gas_m3 in gas_usage.items():
            try:
                day = dt.date.fromisoformat(str(key))
            except (TypeError, ValueError):
                continue
            if self._is_heating_day(
                day, key, all_temps, heating_keys, month_numbers
            ):
                continue
            nonheating_gas.append(max(0.0, float(gas_m3)))
            if key in water_usage:
                water_samples.append(
                    (day, float(water_usage[key]), max(0.0, float(gas_m3)))
                )

        water_model = fit_water_model(water_samples, today)
        water_values = [max(0.0, float(v)) for v in water_usage.values()]
        avg_water = (
            sum(water_values) / len(water_values)
            if water_values
            else float(water_model.get("avg_water_m3") or 0.0)
        )
        avg_hotwater = (
            sum(nonheating_gas) / len(nonheating_gas)
            if nonheating_gas
            else float(water_model.get("avg_gas_m3") or 0.0)
        )

        heating_samples: list[tuple[dt.date, float, float]] = []
        total_samples: list[tuple[dt.date, float, float]] = []
        for key, gas_m3 in gas_usage.items():
            try:
                day = dt.date.fromisoformat(str(key))
            except (TypeError, ValueError):
                continue
            temp = history_temps.get(key)
            if temp is None:
                temp = all_temps.get(key)
            if temp is None:
                continue
            gas_total = max(0.0, float(gas_m3))
            total_samples.append((day, float(temp), gas_total))
            if not self._is_heating_day(
                day, key, all_temps, heating_keys, month_numbers
            ):
                continue
            water_value = water_usage.get(key)
            if water_value is not None and int(water_model.get("samples") or 0) > 0:
                hotwater = predict_hotwater_m3(float(water_value), water_model)
            else:
                hotwater = avg_hotwater
            hotwater = min(gas_total, max(0.0, hotwater))
            heating_samples.append(
                (day, float(temp), max(0.0, gas_total - hotwater))
            )

        base_temp = float(DEFAULT_HEATING_BASE_TEMP_C)
        heating_model = fit_heating_model(
            heating_samples, today, base_temp_c=base_temp
        )
        total_model = fit_heating_model(
            total_samples, today, base_temp_c=base_temp
        )
        return {
            "water_model": water_model,
            "heating_model": heating_model,
            "total_model": total_model,
            "avg_water_m3": avg_water,
            "avg_hotwater_m3": avg_hotwater,
            "heating_keys": heating_keys,
            "month_numbers": month_numbers,
        }

    def _gas_series_payload(
        self,
        start_d: dt.date,
        end_d: dt.date,
        prefer_actual_today: bool = False,
    ) -> dict[str, Any]:
        """Daily gas totals with hot-water/heating split and diagnostics."""
        entity = self._gas_entity()
        water_entity = self._water_entity()
        today = dt.datetime.now(dt.UTC).astimezone().date()
        gas_present = self._gas_present_this_year(today) if entity else False
        if not entity or end_d < start_d or not gas_present:
            return {
                "days": [],
                "split": {
                    "water_entity": water_entity or "",
                    "heating_model": {"available": False},
                    "water_model": {"available": False},
                    "correlation": None,
                    "r2": None,
                    "has_gas": False,
                    "gas_present_this_year": False,
                    "comfort_temp_c": self._comfort_temp_c(),
                    "heating_temp_offset_c": self._heating_temp_offset_c(),
                    "heating_min_days": self._heating_min_days(),
                    "heating_month_keys": [],
                },
            }
        actual_usage = self._gas_daily_usage(
            min(start_d, today), min(end_d, today)
        ) if start_d <= today else {}
        water_actual_usage = self._water_daily_usage(
            min(start_d, today), min(end_d, today)
        ) if start_d <= today and water_entity else {}
        history_temps = self._gas_history_day_temps(
            today - dt.timedelta(days=60),
            today - dt.timedelta(days=1),
        )
        forecast_temps = self._profile_day_temps()
        all_temps = dict(history_temps)
        all_temps.update(forecast_temps)
        heating_keys, month_numbers = self._heating_month_sets(all_temps)
        context = self._gas_split_context(
            today,
            history_temps,
            all_temps,
            heating_keys,
            month_numbers,
        )
        water_model = context["water_model"]
        heating_model = context["heating_model"]
        total_model = context["total_model"]
        avg_water = float(context["avg_water_m3"] or 0.0)
        avg_hotwater = float(context["avg_hotwater_m3"] or 0.0)
        water_model_samples = int(water_model.get("samples") or 0)
        default_temp = self._profile_default_temp()
        price = self._gas_price_per_m3()
        calorific = self._gas_calorific_kwh_per_m3()
        days: list[dict[str, Any]] = []
        count = (end_d - start_d).days + 1
        for offset in range(count):
            day = start_d + dt.timedelta(days=offset)
            key = day.isoformat()
            actual = actual_usage.get(key)
            water_actual = water_actual_usage.get(key)
            temp = all_temps.get(key)
            if temp is None:
                temp = default_temp
            is_heating = self._is_heating_day(
                day, key, all_temps, heating_keys, month_numbers
            )

            if water_actual is not None and day < today:
                water_for_model = float(water_actual)
            elif water_actual is not None and day == today:
                water_for_model = max(float(water_actual), avg_water)
            else:
                water_for_model = avg_water
            if water_model_samples > 0:
                hotwater_fc = predict_hotwater_m3(water_for_model, water_model)
            else:
                hotwater_fc = avg_hotwater
            if is_heating:
                if heating_model.get("available"):
                    heating_fc = gas_forecast_m3(temp, heating_model)
                elif total_model.get("available"):
                    heating_fc = max(
                        0.0,
                        gas_forecast_m3(temp, total_model) - hotwater_fc,
                    )
                else:
                    heating_fc = 0.0
            else:
                heating_fc = 0.0
            total_fc = hotwater_fc + heating_fc

            m3, estimated = resolve_day_m3(
                actual,
                total_fc,
                is_today=day == today,
                prefer_actual_today=prefer_actual_today,
            )
            if actual is not None and (
                day < today or (prefer_actual_today and day == today)
            ):
                if not is_heating:
                    hotwater_m3 = m3
                    heating_m3 = 0.0
                else:
                    if water_actual is not None and water_model_samples > 0:
                        hotwater_est = predict_hotwater_m3(
                            float(water_actual), water_model
                        )
                    else:
                        hotwater_est = avg_hotwater
                    hotwater_m3 = min(m3, max(0.0, hotwater_est))
                    heating_m3 = max(0.0, m3 - hotwater_m3)
            elif day == today:
                if not is_heating:
                    hotwater_m3 = m3
                    heating_m3 = 0.0
                else:
                    hotwater_m3 = min(m3, max(0.0, hotwater_fc))
                    heating_m3 = max(0.0, m3 - hotwater_m3)
            else:
                if is_heating:
                    hotwater_m3 = min(m3, max(0.0, hotwater_fc))
                    heating_m3 = max(0.0, m3 - hotwater_m3)
                else:
                    hotwater_m3 = m3
                    heating_m3 = 0.0

            water_shown = (
                float(water_actual) if water_actual is not None else avg_water
            )
            days.append(
                {
                    "day": key,
                    "m3": round(m3, 4),
                    "kwh": round(m3 * calorific, 3),
                    "cost": round(m3 * price, 4),
                    "hotwater_m3": round(hotwater_m3, 4),
                    "heating_m3": round(heating_m3, 4),
                    "hotwater_kwh": round(hotwater_m3 * calorific, 3),
                    "heating_kwh": round(heating_m3 * calorific, 3),
                    "hotwater_cost": round(hotwater_m3 * price, 4),
                    "heating_cost": round(heating_m3 * price, 4),
                    "water_m3": round(water_shown, 4),
                    "water_estimated": water_actual is None,
                    "heating_month": is_heating,
                    "actual_m3": None if actual is None else round(float(actual), 4),
                    "forecast_m3": round(total_fc, 4),
                    "temperature": None if temp is None else round(float(temp), 2),
                    "estimated": estimated,
                }
            )

        split = {
            "water_entity": water_entity or "",
            "water_model": water_model,
            "heating_model": heating_model,
            "total_model": total_model,
            "correlation": water_model.get("correlation"),
            "r2": water_model.get("r2"),
            "samples": water_model.get("samples"),
            "avg_daily_water_m3": round(avg_water, 4),
            "avg_daily_hotwater_m3": round(avg_hotwater, 4),
            "comfort_temp_c": self._comfort_temp_c(),
            "heating_temp_offset_c": self._heating_temp_offset_c(),
            "heating_min_days": self._heating_min_days(),
            "heating_month_keys": sorted(heating_keys),
            "has_gas": True,
            "gas_present_this_year": True,
        }
        return {"days": days, "split": split}

    def _gas_series_days(
        self,
        start_d: dt.date,
        end_d: dt.date,
        prefer_actual_today: bool = False,
    ) -> list[dict[str, Any]]:
        """Daily gas m³/kWh/cost: actual for passed days, forecast for future days."""
        return self._gas_series_payload(
            start_d, end_d, prefer_actual_today
        ).get("days") or []

    async def async_get_gas_series(
        self, start: str | None = None, end: str | None = None
    ) -> dict[str, Any]:
        """Daily gas energy series with hot-water/heating split."""
        today = dt.datetime.now(dt.UTC).astimezone().date()
        try:
            end_d = dt.date.fromisoformat(end) if end else today
            start_d = dt.date.fromisoformat(start) if start else end_d
        except ValueError:
            return {"error": "invalid_date", "has_gas": False, "days": []}
        if end_d < start_d:
            start_d, end_d = end_d, start_d
        payload = await self._async_recorder_job(
            self._gas_series_payload, start_d, end_d, False
        )
        days = payload.get("days") or []
        split = dict(payload.get("split") or {})
        total_m3 = sum(float(d.get("m3") or 0) for d in days)
        total_water = sum(float(d.get("water_m3") or 0) for d in days)
        total_hotwater = sum(float(d.get("hotwater_m3") or 0) for d in days)
        total_heating = sum(float(d.get("heating_m3") or 0) for d in days)
        calorific = self._gas_calorific_kwh_per_m3()
        price = self._gas_price_per_m3()
        split.update(
            {
                "water_m3": round(total_water, 3),
                "hotwater_m3": round(total_hotwater, 3),
                "heating_m3": round(total_heating, 3),
                "hotwater_kwh": round(total_hotwater * calorific, 2),
                "heating_kwh": round(total_heating * calorific, 2),
                "hotwater_cost": round(total_hotwater * price, 2),
                "heating_cost": round(total_heating * price, 2),
            }
        )
        return {
            "entity": self._gas_entity() or "",
            "water_entity": split.get("water_entity") or "",
            "has_gas": total_m3 > 0.005,
            "calorific_kwh_per_m3": calorific,
            "price_per_m3": price,
            "base_temp_c": DEFAULT_HEATING_BASE_TEMP_C,
            "total_m3": round(total_m3, 3),
            "total_kwh": round(total_m3 * calorific, 2),
            "total_cost": round(total_m3 * price, 2),
            "hotwater_m3": round(total_hotwater, 3),
            "heating_m3": round(total_heating, 3),
            "hotwater_kwh": round(total_hotwater * calorific, 2),
            "heating_kwh": round(total_heating * calorific, 2),
            "hotwater_cost": round(total_hotwater * price, 2),
            "heating_cost": round(total_heating * price, 2),
            "water_m3": round(total_water, 3),
            "water_gas_correlation": split.get("correlation"),
            "water_gas_r2": split.get("r2"),
            "gas_present_this_year": bool(split.get("gas_present_this_year")),
            "split": split,
            "days": days,
        }

    async def async_get_cost_series(self, start: str | None = None, end: str | None = None) -> dict[str, Any]:
        """Daily cost series using the same calculation/rates as the invoice."""
        from pathlib import Path
        from .invoice import load_all_rows, compute_cost_series

        data_dir = Path(self.hass.config.path("goodwe_tou"))
        rows, _csv_names = await self.hass.async_add_executor_job(load_all_rows, data_dir, "nl", None)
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
        result = compute_cost_series(
            rows, start_d, end_d,
            vat_percent=vat_percent if vat_percent else 21.0,
            inkoop_per_kwh=inkoop if inkoop else 0.0205,
            sell_fee_per_kwh=sell if sell else 0.0205,
            energy_tax_per_kwh=tax if tax else 0.0916,
            systembeheer_per_day=float(self._option(CONF_SYSTEMBEHEER_PER_DAY_EUR, DEFAULT_SYSTEMBEHEER_PER_DAY_EUR) or 1.0772),
            vaste_levering_per_month=float(self._option(CONF_VASTE_LEVERING_PER_MONTH_EUR, DEFAULT_VASTE_LEVERING_PER_MONTH_EUR) or 4.95),
            vermindering_eb_per_day=float(self._option(CONF_VERMINDERING_EB_PER_DAY_EUR, DEFAULT_VERMINDERING_EB_PER_DAY_EUR) or -1.4242),
        )
        # Add gas per day (actual for passed days; forecast only if no actual).
        gas_payload = await self._async_recorder_job(
            self._gas_series_payload, start_d, end_d, True
        )
        gas_days = gas_payload.get("days") or []
        gas_split = gas_payload.get("split") or {}
        gas_by_day = {row["day"]: row for row in gas_days}
        vat = 1 + (vat_percent if vat_percent else 21.0) / 100.0
        gas_price = self._gas_price_per_m3()
        gas_cal = self._gas_calorific_kwh_per_m3()
        series = result.get("series") or []
        cum = 0.0
        cum_el = 0.0
        cum_gas = 0.0
        total_gas_m3 = 0.0
        total_hotwater_m3 = 0.0
        total_heating_m3 = 0.0
        for row in series:
            gas = gas_by_day.get(row.get("day")) or {}
            m3 = float(gas.get("m3") or 0.0)
            hotwater_m3 = float(gas.get("hotwater_m3") or 0.0)
            heating_m3 = float(gas.get("heating_m3") or 0.0)
            gas_kwh = m3 * gas_cal
            gas_cost_excl = m3 * gas_price / vat
            row["electricity_net"] = row["net"]
            row["gas_m3"] = round(m3, 3)
            row["gas_kwh"] = round(gas_kwh, 2)
            row["gas_cost"] = round(gas_cost_excl, 4)
            row["gas_cost_incl_vat"] = round(m3 * gas_price, 4)
            row["gas_hotwater_m3"] = round(hotwater_m3, 3)
            row["gas_heating_m3"] = round(heating_m3, 3)
            row["gas_hotwater_kwh"] = round(hotwater_m3 * gas_cal, 2)
            row["gas_heating_kwh"] = round(heating_m3 * gas_cal, 2)
            row["gas_hotwater_cost"] = round(hotwater_m3 * gas_price / vat, 4)
            row["gas_heating_cost"] = round(heating_m3 * gas_price / vat, 4)
            row["gas_hotwater_cost_incl_vat"] = round(
                hotwater_m3 * gas_price, 4
            )
            row["gas_heating_cost_incl_vat"] = round(
                heating_m3 * gas_price, 4
            )
            row["gas_water_m3"] = round(float(gas.get("water_m3") or 0.0), 3)
            row["gas_water_estimated"] = bool(gas.get("water_estimated"))
            row["gas_heating_month"] = bool(gas.get("heating_month"))
            row["gas_estimated"] = bool(gas.get("estimated"))
            row["net"] = round(row["electricity_net"] + gas_cost_excl, 4)
            cum += row["net"]
            cum_el += row["electricity_net"]
            cum_gas += gas_cost_excl
            total_gas_m3 += m3
            total_hotwater_m3 += hotwater_m3
            total_heating_m3 += heating_m3
            row["cumActual"] = round(cum, 4)
            row["cumActualElectricity"] = round(cum_el, 4)
            row["cumActualGas"] = round(cum_gas, 4)
        result["subtotal_excl_btw"] = round(cum, 2)
        result["total_incl_btw"] = round(cum * vat, 2)
        result["gas"] = {
            "entity": self._gas_entity() or "",
            "water_entity": gas_split.get("water_entity") or "",
            "has_gas": total_gas_m3 > 0.005,
            "calorific_kwh_per_m3": gas_cal,
            "price_per_m3": gas_price,
            "total_m3": round(total_gas_m3, 3),
            "total_kwh": round(total_gas_m3 * gas_cal, 2),
            "total_cost": round(total_gas_m3 * gas_price, 2),
            "total_cost_excl_vat": round(cum_gas, 2),
            "hotwater_m3": round(total_hotwater_m3, 3),
            "heating_m3": round(total_heating_m3, 3),
            "hotwater_kwh": round(total_hotwater_m3 * gas_cal, 2),
            "heating_kwh": round(total_heating_m3 * gas_cal, 2),
            "hotwater_cost": round(total_hotwater_m3 * gas_price, 2),
            "heating_cost": round(total_heating_m3 * gas_price, 2),
            "water_gas_correlation": gas_split.get("correlation"),
            "water_gas_r2": gas_split.get("r2"),
            "gas_present_this_year": bool(gas_split.get("gas_present_this_year")),
            "split": gas_split,
        }
        return result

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
        available = bool(self._actual_tomorrow_price_signature())
        return {
            "tomorrow_available": available,
            "today": "defined",
            "tomorrow": "published" if available else "copied_today",
            "window": "from publication",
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

        # Hourly forecasts usually cover only today/tomorrow. Fill the rest of
        # the 7-day horizon from the daily forecast so those days get a real
        # temperature-matched historical profile instead of the current bin.
        try:
            daily_response = await self.hass.services.async_call(
                "weather",
                "get_forecasts",
                {"entity_id": entity, "type": "daily"},
                blocking=True,
                return_response=True,
            )
            daily_payload = daily_response.get(entity) or daily_response.get(
                "service_response", {}
            ).get(entity, {})
            daily_forecast = (
                daily_payload.get("forecast")
                if isinstance(daily_payload, Mapping)
                else None
            )
        except Exception:
            daily_forecast = None
        for item in daily_forecast or []:
            if not isinstance(item, Mapping):
                continue
            moment = self._record_moment(item)
            high = _as_float(item.get("temperature"))
            low = _as_float(item.get("templow"))
            if moment is None or high is None:
                continue
            day_key = moment.date().isoformat()
            if day_key in day_temps:
                continue
            mean_temp = high if low is None else (high + low) / 2.0
            self._forecast_day_temps[day_key] = round(float(mean_temp), 2)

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
        await self._async_recorder_job(self._fill_forecast_actuals, now)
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
        self._attach_cell_warning(data)
        data["activity"] = list(self._activity)
        data["plan"] = self._plan
        data["profile"] = self.profile_summary()
        data["trust"] = dict(self._trust)
        data["price_availability"] = self.price_availability()
        data["retries"] = self.retry_summary()
        data["charge_control"] = self.charge_control_summary()
        data["auto_replan_error"] = self.auto_replan_error
        self.async_set_updated_data(data)

    def record_auto_replan_error(self, error: BaseException) -> None:
        """Remember the latest automatic re-plan failure for the dashboard."""
        now = dt.datetime.now(dt.UTC).astimezone()
        self.auto_replan_error = {
            "time": now.isoformat(timespec="seconds"),
            "message": f"{type(error).__name__}: {error}",
        }
        self._publish(self.data)

    def clear_auto_replan_error(self) -> None:
        """Clear an earlier automatic re-plan failure after a successful run."""
        if self.auto_replan_error is None:
            return
        self.auto_replan_error = None
        self._publish(self.data)

    def set_startup_initializing(self, value: bool) -> None:
        """Mark whether startup initialization/recalculation is still running."""
        value = bool(value)
        if getattr(self, "startup_initializing", False) == value:
            return
        self.startup_initializing = value
        self._publish(self.data)

    # -- device access -----------------------------------------------------

    async def _call(self, func: Callable[..., Any], *args: Any) -> Any:
        """Run a blocking client call in the executor, one at a time."""
        async with self._io_lock:
            return await self.hass.async_add_executor_job(func, *args)

    async def _async_recorder_job(self, func: Callable[..., Any], *args: Any) -> Any:
        """Run a synchronous recorder query on the recorder database executor."""
        try:
            from homeassistant.components.recorder import get_instance

            recorder = get_instance(self.hass)
        except Exception:
            # Test/stub hass without a recorder instance: generic executor.
            return await self.hass.async_add_executor_job(func, *args)
        return await recorder.async_add_executor_job(func, *args)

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
        try:
            await self._async_record_energy_csv()
        except Exception:
            _LOGGER.debug("Failed to record energy CSV", exc_info=True)
        self._attach_cell_warning(data)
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
            price_entity = self._option(CONF_PRICE_ENTITY, "sensor.average_electricity_price")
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
                lines.append(
                    self._t("plan.detail_costs_until_now", import_now=import_now)
                )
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
                    lines.append(
                        self._t(
                            "plan.detail_discharge",
                            start=start,
                            stop=stop,
                            pct=int(pct * 100),
                            kwh=abs(min(0, total_kwh)),
                            rev=abs(min(0, total_cost)),
                        )
                    )
                    lines.append(
                        self._t(
                            "plan.detail_future_revenue",
                            values="; ".join(per15)
                            if per15
                            else self._t("plan.detail_no_price_slots"),
                        )
                    )
                else:
                    lines.append(
                        self._t(
                            "plan.detail_charge",
                            start=start,
                            stop=stop,
                            pct=int(pct * 100),
                            kwh=max(0, total_kwh),
                            cost=max(0, total_cost),
                        )
                    )
                    lines.append(
                        self._t(
                            "plan.detail_future_costs",
                            values="; ".join(per15)
                            if per15
                            else self._t("plan.detail_no_price_slots"),
                        )
                    )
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
            lines.append(
                self._t(
                    "plan.detail_summary",
                    charge=charge_cost,
                    discharge=discharge_rev,
                    net=charge_cost - discharge_rev,
                )
            )
            return "\n".join(lines)
        except Exception as err:
            return self._t("plan.detail_unavailable", error=err)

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
                "guard", result="error", reason=self._t("log.write_blocked_guard")
            )
            self._publish(self.data)
            return
        self._check_window_overlap(windows)
        plan: list[TouWindow] = []
        for item in windows:
            window = TouWindow.from_signed_power(
                start=_as_time(item["start"]),
                stop=_as_time(item["stop"]),
                signed_power=int(item["power"]),
                days=str(item.get("days") or "all"),
            )
            window.forced = bool(item.get("forced"))
            plan.append(window)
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
            # A manual window set is the schedule now; drop any stale rolling
            # ABC slot schedule so auto/startup logic cannot overwrite it.
            self._slot_schedule = []
            self._plan["slot_schedule"] = []
            await self._plan_store.async_save(dict(self._plan))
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
        reason = self._t("plan.self_consumption_mode")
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
        # Accept volts (e.g. 3.0) or mV (e.g. 3000)
        if value <= 10:
            value = value * 1000
        value = int(value)
        # Migrate the old 3150mV default to the validated LFP floor of 3000mV.
        if 3140 <= value <= 3160:
            value = 3000
        return max(0, value)

    @property
    def min_cell_voltage_threshold(self) -> int:
        """The configured low-cell stop threshold, in mV."""
        return self._min_cell_voltage()

    def _record_cell_sample(self, data: Mapping[str, Any], now: dt.datetime) -> None:
        raw = data.get("min_cell_voltage")
        if raw is None:
            return
        try:
            voltage = int(round(float(raw)))
        except (TypeError, ValueError):
            return
        if self._cell_history:
            last_time, last_voltage = self._cell_history[-1]
            if last_voltage == voltage and (now - last_time).total_seconds() < 30:
                return
        self._cell_history.append((now, voltage))
        cutoff = now - dt.timedelta(hours=2)
        self._cell_history = [
            sample for sample in self._cell_history if sample[0] >= cutoff
        ]

    def _cell_drop_mv(
        self, now: dt.datetime, current_mv: int | None, minutes: int
    ) -> int | None:
        if current_mv is None or not self._cell_history:
            return None
        target = now - dt.timedelta(minutes=minutes)
        prior = [sample for sample in self._cell_history if sample[0] <= target]
        if not prior:
            return None
        reference = max(prior, key=lambda sample: sample[0])[1]
        return max(0, int(reference) - int(current_mv))

    def _evaluate_cell_warning(
        self, data: Mapping[str, Any], now: dt.datetime
    ) -> dict[str, Any]:
        """Classify weak-cell / BMS-protection warning signs."""
        raw_v = data.get("min_cell_voltage")
        raw_spread = data.get("cell_spread")
        try:
            cell_v = int(round(float(raw_v))) if raw_v is not None else None
        except (TypeError, ValueError):
            cell_v = None
        try:
            spread = int(round(float(raw_spread))) if raw_spread is not None else None
        except (TypeError, ValueError):
            spread = None
        threshold = self._min_cell_voltage()
        low_warn = (threshold + 200) if threshold > 0 else 3200
        limit = self._float_state("sensor.battery_discharge_limit", None)
        drops = {
            15: self._cell_drop_mv(now, cell_v, 15),
            30: self._cell_drop_mv(now, cell_v, 30),
            60: self._cell_drop_mv(now, cell_v, 60),
        }
        codes: list[str] = []
        critical = False
        if limit is not None and float(limit) <= 0.0:
            codes.append("bms_protection")
            critical = True
        elif limit is not None and 0.0 < float(limit) < 60.0:
            codes.append("bms_limit")
        if spread is not None and spread >= 80:
            codes.append("cell_imbalance")
            if spread >= 150:
                critical = True
        if cell_v is not None and cell_v <= low_warn:
            codes.append("cell_low")
            if threshold > 0 and cell_v <= threshold:
                critical = True
        # A fast voltage sag is only a weak-cell warning when the cell is
        # already in the low-voltage part of the LFP curve. At high SOC the
        # normal charge/load swings (e.g. 3.35–3.45 V) are not danger signs and
        # must not spam warnings/notifications.
        fast_drop = (
            cell_v is not None
            and cell_v <= 3300
            and (
                (drops[15] is not None and drops[15] >= 40)
                or (drops[30] is not None and drops[30] >= 60)
                or (drops[60] is not None and drops[60] >= 80)
            )
        )
        if fast_drop:
            codes.append("cell_fast_drop")
            if (
                (drops[15] is not None and drops[15] >= 80)
                or (drops[30] is not None and drops[30] >= 120)
            ):
                critical = True
        level = "critical" if critical else ("warning" if codes else "ok")
        return {
            "level": level,
            "codes": codes,
            "text": self._cell_warning_text(codes, cell_v, spread, limit, drops),
            "cell_low": "cell_low" in codes,
            "cell_imbalance": "cell_imbalance" in codes,
            "cell_fast_drop": "cell_fast_drop" in codes,
            "bms_protection": "bms_protection" in codes,
            "bms_limit_derated": "bms_limit" in codes,
            "min_cell_voltage_mv": cell_v,
            "cell_spread_mv": spread,
            "discharge_limit_a": limit,
            "drop_15m_mv": drops[15],
            "drop_30m_mv": drops[30],
            "drop_60m_mv": drops[60],
        }

    def _cell_warning_text(
        self,
        codes: Sequence[str],
        cell_v: int | None,
        spread: int | None,
        limit: float | None,
        drops: Mapping[int, int | None],
    ) -> str:
        if not codes:
            return ""
        parts: list[str] = []
        for code in codes:
            if code == "bms_protection":
                parts.append(self._t("bms.code_protection", limit=float(limit or 0)))
            elif code == "bms_limit":
                parts.append(self._t("bms.code_limit", limit=float(limit or 0)))
            elif code == "cell_imbalance":
                parts.append(self._t("bms.code_imbalance", spread=int(spread or 0)))
            elif code == "cell_low":
                parts.append(self._t("bms.code_low", voltage=int(cell_v or 0)))
            elif code == "cell_fast_drop":
                if drops.get(15) is not None and drops[15] >= 40:
                    minutes, drop = 15, int(drops[15])
                elif drops.get(30) is not None and drops[30] >= 60:
                    minutes, drop = 30, int(drops[30])
                else:
                    minutes, drop = 60, int(drops.get(60) or 0)
                parts.append(
                    self._t(
                        "bms.code_fast_drop",
                        drop=drop,
                        minutes=minutes,
                    )
                )
        return self._t("bms.text", parts=", ".join(parts))

    def _maybe_raise_extra_safety_margin(self, warning: Mapping[str, Any]) -> None:
        """Make a low-voltage alarm at the current SOC the new hard floor.

        Example: an alarm at 23% with a 20% base reserve raises the persisted
        extra safety margin to 3%, so the planner keeps 20+3% = 23% as a hard
        minimum reserve from then on (also across Home Assistant restarts).
        """
        if not warning.get("cell_low"):
            return
        hass = getattr(self, "hass", None)
        if hass is None:
            return
        soc = self._float_state(DEFAULT_SOC_ENTITY, None)
        if soc is None:
            soc = self._float_state(self._configured_soc_entity(), None)
        if soc is None:
            return
        base = self._base_min_soc()
        if float(soc) <= base:
            return
        needed = int(math.ceil(float(soc) - base))
        current = int(round(self._extra_safety_margin()))
        pending = int(getattr(self, "_extra_safety_margin_pending", 0) or 0)
        if max(current, pending) >= needed:
            return
        self._extra_safety_margin_pending = needed
        try:
            hass.async_create_task(
                self._async_raise_extra_safety_margin(
                    needed,
                    soc=float(soc),
                    voltage=warning.get("min_cell_voltage_mv"),
                )
            )
        except Exception:
            self._extra_safety_margin_pending = 0
            _LOGGER.debug("Could not schedule extra safety margin update", exc_info=True)

    async def _async_raise_extra_safety_margin(
        self, extra: int, *, soc: float, voltage: Any = None
    ) -> None:
        """Persist a hard extra min-SOC reserve after a low-voltage alarm."""
        try:
            base = self._base_min_soc()
            extra = max(0, min(int(round(extra)), max(0, int(100 - base))))
            current = int(round(self._extra_safety_margin()))
            if extra <= current:
                return
            now = dt.datetime.now(dt.UTC).astimezone()
            label = self._safety_margin_label(base, float(extra))
            message = self._t(
                "log.extra_safety_margin_raised",
                label=label,
                soc=float(soc),
                voltage=int(round(float(voltage))) if voltage is not None else 0,
            )
            _LOGGER.warning("%s", message)
            self._record("safety_margin", result="ok", reason=message)
            try:
                await self._activity_store.async_save(list(self._activity))
                if hasattr(self.hass, "async_add_executor_job"):
                    await self.hass.async_add_executor_job(self._mirror_activity_files)
            except Exception:
                _LOGGER.debug("Could not flush safety-margin activity", exc_info=True)
            options = dict(self.config_entry.options)
            options[CONF_EXTRA_SAFETY_MARGIN] = int(extra)
            options[CONF_EXTRA_SAFETY_MARGIN_AT] = now.isoformat(timespec="seconds")
            options[CONF_EXTRA_SAFETY_MARGIN_SOC] = round(float(soc), 1)
            if voltage is not None:
                try:
                    options[CONF_EXTRA_SAFETY_MARGIN_VOLTAGE] = int(round(float(voltage)))
                except (TypeError, ValueError):
                    pass
            self.hass.config_entries.async_update_entry(self.config_entry, options=options)
        except Exception:
            _LOGGER.warning("Could not update the extra safety margin", exc_info=True)
        finally:
            self._extra_safety_margin_pending = 0

    def _attach_cell_warning(self, data: dict[str, Any]) -> None:
        now = dt.datetime.now(dt.UTC)
        self._record_cell_sample(data, now)
        warning = self._evaluate_cell_warning(data, now)
        data["bms_warning"] = warning
        self._maybe_raise_extra_safety_margin(warning)
        signature = (str(warning["level"]), tuple(warning["codes"]))
        if signature == self._bms_warning_state:
            return
        previous = self._bms_warning_state
        self._bms_warning_state = signature
        prev_level = previous[0] if previous else "ok"
        level = str(warning["level"])
        notify_mobile = False
        clear_mobile = False
        if level != "ok":
            message = str(warning.get("text") or "BMS warning")
            _LOGGER.warning("%s", message)
            self._record("bms_warning", result="error", reason=message)
            now = dt.datetime.now(dt.UTC)
            entering = prev_level == "ok"
            escalating_to_critical = level == "critical" and prev_level != "critical"
            cooldown_ok = (
                self._bms_mobile_last_at is None
                or (now - self._bms_mobile_last_at) >= dt.timedelta(minutes=30)
            )
            notify_mobile = (
                (entering and cooldown_ok)
                or (escalating_to_critical and level == "critical")
            )
            if notify_mobile:
                self._bms_mobile_last_at = now
        elif previous is not None:
            message = self._t("bms.cleared")
            _LOGGER.info("%s", message)
            self._record("bms_warning", result="ok", reason=message)
            clear_mobile = prev_level != "ok"
        if level != "ok" or self._bms_notification_active or clear_mobile or self._bms_mobile_active:
            try:
                self.hass.async_create_task(
                    self._async_sync_bms_warning(
                        dict(warning),
                        notify_mobile=notify_mobile,
                        clear_mobile=clear_mobile,
                    )
                )
            except Exception:  # pragma: no cover - notification is best effort
                _LOGGER.debug("Could not schedule BMS warning notification", exc_info=True)

    async def _async_notify_mobile_users(
        self, title: str, message: str, *, tag: str
    ) -> None:
        """Push a warning to every connected mobile_app notify service."""
        services = self.hass.services.async_services().get("notify", {})
        for name in sorted(services):
            if not name.startswith("mobile_app_"):
                continue
            try:
                await self.hass.services.async_call(
                    "notify",
                    name,
                    {
                        "title": title,
                        "message": message,
                        "data": {"tag": tag, "group": "GoodWe TOU"},
                    },
                    blocking=False,
                )
            except Exception:
                _LOGGER.debug("Mobile notification %s failed", name, exc_info=True)

    async def _async_clear_mobile_bms_warning(self) -> None:
        if not self._bms_mobile_active:
            return
        services = self.hass.services.async_services().get("notify", {})
        for name in sorted(services):
            if not name.startswith("mobile_app_"):
                continue
            try:
                await self.hass.services.async_call(
                    "notify",
                    name,
                    {
                        "message": "clear_notification",
                        "data": {
                            "tag": "goodwe_tou_bms_warning",
                            "group": "GoodWe TOU",
                        },
                    },
                    blocking=False,
                )
            except Exception:
                _LOGGER.debug("Mobile clear %s failed", name, exc_info=True)
        self._bms_mobile_active = False

    async def _async_sync_bms_warning(
        self,
        warning: Mapping[str, Any],
        *,
        notify_mobile: bool = True,
        clear_mobile: bool = False,
    ) -> None:
        if warning.get("level") == "ok":
            if self._bms_notification_active:
                if self.hass.services.has_service("persistent_notification", "dismiss"):
                    try:
                        await self.hass.services.async_call(
                            "persistent_notification",
                            "dismiss",
                            {"notification_id": "goodwe_tou_bms_warning"},
                            blocking=False,
                        )
                    finally:
                        self._bms_notification_active = False
                else:
                    self._bms_notification_active = False
            if clear_mobile:
                await self._async_clear_mobile_bms_warning()
            return
        cell_v = int(warning.get("min_cell_voltage_mv") or 0)
        spread = int(warning.get("cell_spread_mv") or 0)
        limit = float(warning.get("discharge_limit_a") or 0)
        soc = self._float_state(self._configured_soc_entity(), 0.0)
        bms = self._float_state(DEFAULT_SOC_ENTITY, 0.0)
        message = self._t(
            "bms.notification_message",
            warning=warning.get("text") or "",
            bms=bms,
            soc=soc,
            voltage=cell_v,
            spread=spread,
            limit=limit,
        )
        title = self._t("bms.notification_title")
        if self.hass.services.has_service("persistent_notification", "create"):
            try:
                await self.hass.services.async_call(
                    "persistent_notification",
                    "create",
                    {
                        "notification_id": "goodwe_tou_bms_warning",
                        "title": title,
                        "message": message,
                    },
                    blocking=False,
                )
                self._bms_notification_active = True
            except Exception:  # pragma: no cover - notification is best effort
                _LOGGER.debug("Could not create BMS warning notification", exc_info=True)
        if notify_mobile:
            await self._async_notify_mobile_users(
                title, message, tag="goodwe_tou_bms_warning"
            )
            self._bms_mobile_active = True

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

    def _with_tomorrow_price_fallback(
        self, slots: list, now: dt.datetime | None = None
    ) -> list:
        """Copy today's prices to tomorrow until real tomorrow prices exist."""
        if not slots:
            return slots
        now = now or dt.datetime.now(dt.UTC).astimezone()
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        if any(getattr(s, "time", None) and s.time.date() == tomorrow for s in slots):
            return slots
        today_slots = [
            s for s in slots if getattr(s, "time", None) and s.time.date() == today
        ]
        if not today_slots:
            return slots
        out = list(slots)
        for slot in today_slots:
            try:
                copied_time = slot.time + dt.timedelta(days=1)
            except Exception:
                continue
            out.append(
                PriceSlot(
                    time=copied_time,
                    price=float(slot.price),
                    export_price=float(getattr(slot, "export_price", slot.price)),
                )
            )
        out.sort(key=lambda item: item.time)
        return out

    def _price_slots(self, entity_id: str) -> list:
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
        return self._with_tomorrow_price_fallback(self._apply_export_prices(slots))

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

    def invalidate_tax_profile_cache(self) -> None:
        """Drop cached tax-profile file contents after changing a profile."""
        self._tax_profile_cache = None

    async def async_load_tax_profiles(self) -> None:
        """Read tax-profile files off the event loop (called once at setup)."""
        try:
            self._tax_profile_cache = await self.hass.async_add_executor_job(
                self._read_tax_profile_years
            )
        except Exception:
            self._tax_profile_cache = {}

    def _tax_profile_years(self) -> dict[int, dict[str, Any]]:
        """Available tax profile YAML files keyed by their calendar year."""
        cached = getattr(self, "_tax_profile_cache", None)
        if cached is not None:
            return cached
        data = self._read_tax_profile_years()
        self._tax_profile_cache = data
        return data

    def _read_tax_profile_years(self) -> dict[int, dict[str, Any]]:
        """Read the tax profile YAML files from disk (executor)."""
        try:
            base = Path(self.hass.config.path("goodwe_tou_tariffs", "taxes"))
        except Exception:
            return {}
        if not base.is_dir():
            return {}
        try:
            import re

            import yaml
        except Exception:
            return {}
        result: dict[int, dict[str, Any]] = {}
        for path in sorted(base.glob("*.y*ml")):
            try:
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            except Exception:
                continue
            if not isinstance(data, dict):
                continue
            if isinstance(data.get("values"), dict):
                data = {**data["values"]}
            year: int | None = None
            match = re.search(r"(20\d{2})", path.stem)
            if match:
                year = int(match.group(1))
            else:
                raw_date = str(
                    data.get("pricing_switchover_date")
                    or data.get("saldering_end_date")
                    or ""
                )
                match = re.search(r"(20\d{2})", raw_date)
                if match:
                    year = int(match.group(1))
            if year is None:
                continue
            tax: float | None = None
            for key in (
                "energy_tax_per_kwh",
                "energy_tax_this_year_per_kwh",
                "energy_tax_next_year_per_kwh",
            ):
                if data.get(key) is not None:
                    try:
                        tax = float(data[key])
                    except (TypeError, ValueError):
                        tax = None
                    if tax is not None:
                        break
            result[year] = {"file": path.name, "tax": tax, "data": data}
        return result

    def _pricing_year_metadata(self, now: dt.datetime) -> dict[str, Any]:
        """Visible current/next tax-year info for the planner card tooltips.

        ``current_year_values`` always reflects the tariff active today (the
        configured next-year values become current once the switchover date is
        reached). ``next_year_available`` is only True when a tax profile file
        exists for the next calendar year (for example nl_2028.yaml in 2027).
        """
        sw = self._pricing_switchover_date()
        passed = sw is not None and now.date() >= sw
        profile = self._pricing_profile(now)
        tax_this = float(self._option(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH) or 0)
        tax_next = float(self._option(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH) or 0)
        current_values = {
            "importFee": float(profile["import_fee_per_kwh"]),
            "exportFee": float(profile["export_fee_per_kwh"]),
            "sellFee": float(profile["sell_fee_per_kwh"]),
            "networkMonthly": float(profile["network_monthly_eur"]),
            "supplierMonthly": float(profile["supplier_monthly_eur"]),
            "tax": tax_next if passed else tax_this,
        }
        next_year = now.year + 1
        profiles = self._tax_profile_years()
        next_profile = profiles.get(next_year)
        next_available = next_profile is not None
        next_values: dict[str, float] = {}
        next_switchover = ""
        if next_available and next_profile is not None:
            next_values = dict(current_values)
            if sw is not None and sw.year == next_year:
                next_values.update(
                    {
                        "importFee": float(self._option(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH) or 0),
                        "exportFee": float(self._option(CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH) or 0),
                        "sellFee": float(self._option(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH) or 0),
                        "networkMonthly": float(self._option(CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR, DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR) or 0),
                        "supplierMonthly": float(self._option(CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR, DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR) or 0),
                    }
                )
            if next_profile.get("tax") is not None:
                next_values["tax"] = float(next_profile["tax"])
            raw_switch = str(
                next_profile.get("data", {}).get("pricing_switchover_date")
                or f"{next_year}-01-01"
            )
            next_switchover = raw_switch if raw_switch[:4].isdigit() else f"{next_year}-01-01"
        return {
            "current_year": now.year,
            "current_year_values": current_values,
            "next_year_available": next_available,
            "next_year_year": next_year if next_available else None,
            "next_year_switchover": next_switchover,
            "next_year_values": next_values if next_available else {},
        }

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
        Monthly consumption CSV is written to /config/goodwe_tou by the coordinator.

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
        records = visible_slots(
            records,
            dt.datetime.now(dt.UTC).astimezone(),
            hide_tomorrow=False,
        )
        slots = slots_from_prices(records)
        if not slots:
            raise HomeAssistantError(self._t("error.tibber_no_values"))
        return self._with_tomorrow_price_fallback(self._apply_export_prices(slots))

    def _jeroen_slots(self) -> list:
        """The Jeroen.nl API prices as price slots."""
        coordinator = self.jeroen_price_coordinator
        records = (coordinator.data or {}).get("prices") if coordinator else None
        if not records:
            raise HomeAssistantError(self._t("error.jeroen_not_fetched"))
        records = visible_slots(
            records,
            dt.datetime.now(dt.UTC).astimezone(),
            max_days=PLANNER_HORIZON_DAYS,
            hide_tomorrow=False,
        )
        slots = slots_from_prices(records)
        if not slots:
            raise HomeAssistantError(self._t("error.jeroen_no_values"))
        return self._with_tomorrow_price_fallback(self._apply_export_prices(slots))

    def _apply_peak_simulation(
        self, slots: list, overrides: Mapping[str, Any] | None
    ) -> list:
        """Simulate peak time spans by multiplying prices by a factor.

        ``test_peak_simulations`` is a list of rules with ``day_offset`` (0-6),
        ``start``/``end`` (HH:MM), and ``factor`` (-10 to +10). Every quarter-hour
        price inside that local time span on that day is multiplied by the
        factor, which may be negative, zero, or greater than one.
        """
        data = overrides or {}
        raw_rules = data.get("test_peak_simulations")
        if not isinstance(raw_rules, (list, tuple)):
            return list(slots)
        now = dt.datetime.now(dt.UTC).astimezone()
        out = list(slots)

        def _parse_hm(value: Any) -> dt.time:
            parts = str(value or "").strip().split(":")
            if len(parts) < 2:
                raise ValueError(value)
            return dt.time(int(parts[0]), int(parts[1]))

        for rule in raw_rules:
            if not isinstance(rule, Mapping):
                continue
            try:
                day_offset = int(rule.get("day_offset"))
                start_time = _parse_hm(rule.get("start"))
                end_time = _parse_hm(rule.get("end"))
                factor = float(rule.get("factor"))
            except (TypeError, ValueError):
                continue
            if not 0 <= day_offset <= 6:
                continue
            if not -10.0 <= factor <= 10.0:
                continue
            if factor == 1.0 or start_time >= end_time:
                continue
            target_day = now.date() + dt.timedelta(days=day_offset)
            for index, slot in enumerate(out):
                moment = getattr(slot, "time", None)
                if moment is None or moment.date() != target_day:
                    continue
                if not (start_time <= moment.time() < end_time):
                    continue
                export = getattr(slot, "export_price", None)
                if export is None:
                    export = slot.price
                out[index] = replace(
                    slot,
                    price=float(slot.price) * factor,
                    export_price=float(export) * factor,
                )
        return out

    def _price_slots_for(self, overrides: Mapping[str, Any]) -> list:
        """The forecast slots for the configured price source.

        ``price_source`` picks between an existing price entity (ENTSO-e/Nordpool
        style, the default), the Tibber prices the integration fetches itself,
        or the Jeroen.nl dynamic-price API.
        """
        overrides = overrides or {}
        source = overrides.get(CONF_PRICE_SOURCE) or self._option(
            CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE
        )
        entity = overrides.get(CONF_PRICE_ENTITY) or self._option(
            CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY
        )
        if source == PRICE_SOURCE_JEROEN:
            slots = self._jeroen_slots()
        elif source == PRICE_SOURCE_TIBBER:
            try:
                slots = self._tibber_slots()
            except HomeAssistantError:
                # Tibber missing/empty still leaves the ENTSO-e price entity usable.
                slots = self._price_slots(entity)
        else:
            slots = self._price_slots(entity)
        return self._apply_peak_simulation(slots, overrides)

    def _actual_tomorrow_price_signature(self) -> str:
        """Signature of genuinely published tomorrow prices (not the copy)."""
        now = dt.datetime.now(dt.UTC).astimezone()
        tomorrow = now.date() + dt.timedelta(days=1)
        source = self._option(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE)
        entity = str(self._option(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY) or "")
        records: list[Any] = []
        if source == PRICE_SOURCE_JEROEN:
            if self.jeroen_price_coordinator is not None:
                records = list(
                    (self.jeroen_price_coordinator.data or {}).get("prices") or []
                )
        elif source == PRICE_SOURCE_TIBBER or entity == f"sensor.{DEVICE_SLUG}_stroomprijzen":
            if self.price_coordinator is not None:
                records = list((self.price_coordinator.data or {}).get("prices") or [])
        if not records and entity:
            state = self._state(entity)
            if state is not None:
                attrs = state.attributes
                raw = attrs.get("prices")
                if not raw:
                    raw = list(attrs.get("prices_today") or []) + list(
                        attrs.get("prices_tomorrow") or []
                    )
                if not raw:
                    raw = list(attrs.get("raw_today") or []) + list(
                        attrs.get("raw_tomorrow") or []
                    )
                records = list(raw or [])
        parts: list[str] = []
        for item in records:
            if not isinstance(item, Mapping):
                continue
            raw_time = item.get("time", item.get("start"))
            raw_price = item.get("price", item.get("value"))
            moment = self._moment(raw_time)
            if moment is None or moment.date() != tomorrow:
                continue
            try:
                price = float(raw_price)
            except (TypeError, ValueError):
                continue
            parts.append(f"{moment.isoformat(timespec='minutes')}={price:.6f}")
        parts.sort()
        return "|".join(parts)

    async def async_check_price_update(self) -> Plan | None:
        """Recalculate when genuine tomorrow prices are first published/changed."""
        signature = self._actual_tomorrow_price_signature()
        if not signature or signature == self._published_tomorrow_price_sig:
            return None
        self._published_tomorrow_price_sig = signature
        if self.planner_manual_mode in ("auto", "aggressive"):
            return await self.async_auto_replan()
        # Manual schedules live on the inverter and in the stored plan. A price
        # update (also fired at startup) must never recompute over them.
        return None

    async def _async_refresh_tibber_prices(self) -> None:
        """Fetch selected price sources on demand if their coordinator is empty.

        Tibber/Jeroen can load after us on a cold start; without this the planner
        would silently fall back to a price entity that has no data either.
        """
        for prices in (self.price_coordinator, self.jeroen_price_coordinator):
            if prices is None or (prices.data or {}).get("prices"):
                continue
            await prices.async_refresh()

    def _base_min_soc(self) -> float:
        """Configured base minimum SOC reserve (at least 20% for a 80% DoD)."""
        try:
            value = float(self._option(CONF_MIN_SOC, DEFAULT_MIN_SOC) or DEFAULT_MIN_SOC)
        except (TypeError, ValueError):
            value = float(DEFAULT_MIN_SOC)
        return max(20.0, min(100.0, value))

    def _extra_safety_margin(self) -> float:
        """Persisted extra hard reserve raised after a low-voltage cell alarm."""
        try:
            value = float(self._option(CONF_EXTRA_SAFETY_MARGIN, DEFAULT_EXTRA_SAFETY_MARGIN) or 0)
        except (TypeError, ValueError):
            value = 0.0
        return float(max(0.0, min(100.0, round(value))))

    def _min_soc_with_extra(self, base_min_soc: float, extra: float | None = None) -> float:
        margin = self._extra_safety_margin() if extra is None else float(extra)
        return max(0.0, min(100.0, float(base_min_soc) + max(0.0, margin)))

    def _effective_min_soc(self) -> float:
        """Hard planning floor: configured base reserve + extra safety margin."""
        return self._min_soc_with_extra(self._base_min_soc())

    def _plan_min_soc(self, overrides: Mapping[str, Any] | None = None) -> float:
        """Minimum SOC for a forecast call.

        An explicit ``min_soc`` override is already a final floor (for example
        the planner card passes the plan's effective floor), so the configured
        extra margin is not added a second time.
        """
        if overrides and overrides.get(CONF_MIN_SOC) is not None:
            return max(20.0, min(100.0, float(overrides[CONF_MIN_SOC])))
        return self._effective_min_soc()

    def _safety_margin_label(self, base: float | None = None, extra: float | None = None) -> str:
        """Format the extra safety margin for logs, e.g. ``20+3% extra safety margin``."""
        base_v = self._base_min_soc() if base is None else float(base)
        extra_v = self._extra_safety_margin() if extra is None else float(extra)
        if extra_v <= 0:
            return ""
        return self._t("plan.extra_safety_margin", base=base_v, extra=extra_v)

    def _soc_reserve_adjustment(self) -> float:
        """Extra reserve above GoodWe BMS reserve (danger zone)."""
        danger = float(self._option(CONF_MIN_SOC, DEFAULT_MIN_SOC) or 20)
        bms_reserve = 20.0
        dod = self._float_state("number.goodwe_depth_of_discharge_on_grid", None)
        if dod is not None and 0 < float(dod) <= 100:
            bms_reserve = max(0.0, 100.0 - float(dod))
        return max(0.0, danger - bms_reserve)

    def _configured_soc_entity(self) -> str:
        """The SOC entity the user selected for watching/planning."""
        return str(self._option(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY) or DEFAULT_SOC_ENTITY)

    def _raw_watched_soc(self, default: float = 100.0) -> float:
        configured = self._configured_soc_entity()
        value = self._float_state(configured, None)
        if value is None and configured != DEFAULT_SOC_ENTITY:
            value = self._float_state(DEFAULT_SOC_ENTITY, None)
        return default if value is None else float(value)

    def _bms_discharge_protection(self) -> bool:
        """True when the BMS reports that discharge is blocked (0 A limit)."""
        limit = self._float_state("sensor.battery_discharge_limit", None)
        return limit is not None and float(limit) <= 0.0

    def _cell_soc_cap(self, min_soc: float) -> tuple[float | None, str | None]:
        """Conservative SOC cap for weak-cell signs and BMS protection.

        The BMS SOC can stay optimistic while one weak cell approaches the LFP
        low-voltage knee. When cell voltage/spread signals weakness (or the BMS
        has set the discharge limit to zero), planning must treat the battery as
        nearly empty so it reserves/charges instead of counting phantom kWh.
        """
        if str(self._option(CONF_BATTERY_CHEMISTRY, DEFAULT_BATTERY_CHEMISTRY)) != BATTERY_CHEMISTRY_LFP:
            return None, None
        base = max(0.0, min(100.0, float(min_soc)))
        cell_v = self.data.get("min_cell_voltage")
        spread = self.data.get("cell_spread")
        threshold = self._min_cell_voltage()
        if self._bms_discharge_protection() or getattr(self, "_cell_guard_active", False):
            return base, "protection"
        if cell_v is not None and threshold > 0 and float(cell_v) <= threshold:
            return base, "low_cell"
        if cell_v is not None and float(cell_v) < 3300:
            voltage = float(cell_v)
            spread_v = float(spread) if spread is not None else 0.0
            if voltage <= 3050 or spread_v >= 150:
                return base, "weak_cells"
            if voltage <= 3150 or spread_v >= 120:
                return min(100.0, base + 10.0), "weak_cells"
            if voltage <= 3200 or spread_v >= 100:
                return min(100.0, base + 20.0), "weak_cells"
        return None, None

    def _cell_protection_active(self) -> bool:
        min_soc = self._effective_min_soc()
        cap, reason = self._cell_soc_cap(min_soc)
        return cap is not None or reason is not None

    def _watched_soc(self, min_soc: float, default: float = 100.0) -> tuple[float, float, float | None, str | None]:
        """Return (soc used by planner, raw soc, cell cap, reason)."""
        raw = self._raw_watched_soc(default)
        soc = max(0.0, min(100.0, raw - self._soc_reserve_adjustment()))
        cap, reason = self._cell_soc_cap(min_soc)
        if cap is not None:
            soc = min(soc, cap)
        return soc, raw, cap, reason

    def _planning_soc(self, raw_soc: float | None) -> float | None:
        if raw_soc is None:
            return None
        adj = self._soc_reserve_adjustment()
        return max(0.0, min(100.0, float(raw_soc) - adj))

    def _simulated_peak_dates(
        self, overrides: Mapping[str, Any] | None
    ) -> set[dt.date]:
        """Days touched by a test peak simulation (for future-day peak tests)."""
        raw = (overrides or {}).get("test_peak_simulations")
        if not isinstance(raw, (list, tuple)):
            return set()
        now = dt.datetime.now(dt.UTC).astimezone()
        days: set[dt.date] = set()
        for rule in raw:
            if not isinstance(rule, Mapping):
                continue
            try:
                offset = int(rule.get("day_offset"))
                factor = float(rule.get("factor"))
            except (TypeError, ValueError):
                continue
            if 0 <= offset <= 6 and -10.0 <= factor <= 10.0 and factor != 1.0:
                days.add(now.date() + dt.timedelta(days=offset))
        return days

    def _high_price_event(
        self,
        slots: Sequence[Any],
        now: dt.datetime,
        extra_days: set[dt.date] | None = None,
    ) -> dict[str, Any] | None:
        """Find an upcoming published price above 3x the published average."""
        today = now.date()
        tomorrow = today + dt.timedelta(days=1)
        published_dates = {today}
        try:
            if self.price_availability().get("tomorrow_available"):
                published_dates.add(tomorrow)
        except Exception:
            pass
        published = [
            slot
            for slot in slots
            if getattr(slot, "time", None) is not None
            and slot.time.date() in published_dates
        ]
        if not published:
            return None
        avg = sum(float(slot.price) for slot in published) / len(published)
        if avg <= 0:
            return None
        threshold = avg * 3.0
        scan_dates = set(published_dates) | set(extra_days or ())
        scan = [
            slot
            for slot in slots
            if getattr(slot, "time", None) is not None
            and slot.time.date() in scan_dates
        ]
        upcoming = [
            slot
            for slot in scan
            if slot.time >= now and float(slot.price) > threshold
        ]
        if not upcoming:
            return None
        start = min(slot.time for slot in upcoming)
        peak = max(float(slot.price) for slot in upcoming)
        runs: list[dict[str, Any]] = []
        ordered = sorted(upcoming, key=lambda slot: slot.time)
        for slot in ordered:
            slot_stop = slot.time + dt.timedelta(minutes=15)
            if runs and slot.time <= runs[-1]["stop"]:
                runs[-1]["stop"] = max(runs[-1]["stop"], slot_stop)
            else:
                runs.append({"start": slot.time, "stop": slot_stop})
        return {
            "start": start,
            "average": avg,
            "threshold": threshold,
            "peak": peak,
            "slots": len(upcoming),
            "runs": runs,
        }

    def _schedule_high_price_notice(
        self, event: Mapping[str, Any] | None, *, min_soc: float, target_soc: float
    ) -> str | None:
        """Log, record and notify a forced high-price charge (deduplicated)."""
        if event is None:
            if self._high_price_notice_sig is not None:
                self._high_price_notice_sig = None
                message = self._t("plan.high_price_force_charge_cleared")
                _LOGGER.info("%s", message)
                self._record("high_price_force_charge", result="ok", reason=message)
                try:
                    self.hass.async_create_task(
                        self._async_clear_high_price_notice()
                    )
                except Exception:
                    pass
            return None
        start = event["start"]
        signature = (
            start.isoformat(timespec="minutes"),
            round(float(event["average"]), 4),
            round(float(event["peak"]), 4),
            round(float(min_soc), 1),
        )
        message = self._t(
            "plan.high_price_force_charge",
            start=start.strftime("%H:%M"),
            date=start.strftime("%Y-%m-%d"),
            avg=float(event["average"]),
            threshold=float(event["threshold"]),
            peak=float(event["peak"]),
            reserve=float(min_soc),
            target=float(target_soc),
        )
        if signature != self._high_price_notice_sig:
            self._high_price_notice_sig = signature
            _LOGGER.warning("%s", message)
            self._record("high_price_force_charge", result="ok", reason=message)
            try:
                self.hass.async_create_task(
                    self._async_show_high_price_notice(dict(event), message, min_soc)
                )
            except Exception:  # pragma: no cover - notification best effort
                _LOGGER.debug("Could not schedule high-price notification", exc_info=True)
        return message

    async def _async_clear_high_price_notice(self) -> None:
        if not self._high_price_notification_active:
            return
        if not self.hass.services.has_service("persistent_notification", "dismiss"):
            self._high_price_notification_active = False
            return
        try:
            await self.hass.services.async_call(
                "persistent_notification",
                "dismiss",
                {"notification_id": "goodwe_tou_high_price_force_charge"},
                blocking=False,
            )
        finally:
            self._high_price_notification_active = False

    async def _async_show_high_price_notice(
        self, event: Mapping[str, Any], message: str, min_soc: float
    ) -> None:
        if not self.hass.services.has_service("persistent_notification", "create"):
            return
        try:
            await self.hass.services.async_call(
                "persistent_notification",
                "create",
                {
                    "notification_id": "goodwe_tou_high_price_force_charge",
                    "title": self._t("plan.high_price_force_charge_title"),
                    "message": message,
                },
                blocking=False,
            )
            self._high_price_notification_active = True
        except Exception:  # pragma: no cover - notification best effort
            _LOGGER.debug("Could not create high-price notification", exc_info=True)

    def _cell_balance_charge_percent(self, window_power: int | None = None) -> int:
        """Normal routine charge-power percentage for balancing windows."""
        wp = (
            int(self._option(CONF_WINDOW_POWER, DEFAULT_WINDOW_POWER))
            if window_power is None
            else int(window_power)
        )
        cap = int(
            round(
                float(
                    self._option(
                        CONF_CALIBRATION_CAP_PERCENT,
                        DEFAULT_CALIBRATION_CAP_PERCENT,
                    )
                    or 100
                )
            )
        )
        return max(1, min(100, min(wp, cap)))

    def _cell_balance_plan(
        self,
        *,
        slots: Sequence[Any],
        now: dt.datetime,
        soc_now: float,
        capacity_kwh: float,
        charge_kw: float,
        rte: float,
        target_soc: float,
        base_plan: Plan,
        warning_text: str,
        charge_percent: int | None = None,
        forced_start: dt.datetime | None = None,
    ) -> Plan | None:
        """Standby until the price is below day-average −10%, then charge to 100%.

        Weak-cell imbalance is corrected by an uninterrupted charge to 100%
        followed by a four-hour hold for BMS balancing. Until the price drops
        below 90% of that day's average the battery stays on standby.
        """
        future = [slot for slot in slots if slot.time >= now]
        if not future or capacity_kwh <= 0:
            return None
        need_kwh = max(
            0.0,
            (target_soc - max(0.0, min(100.0, float(soc_now)))) / 100.0 * capacity_kwh,
        )
        percent = (
            self._cell_balance_charge_percent()
            if charge_percent is None
            else max(1, min(100, int(charge_percent)))
        )
        # Real LFP charging tapers well below nominal power: size the charge
        # block conservatively so it actually reaches 100%, then hold for
        # exactly 4 hours for balancing.
        usable_charge_kw = max(
            0.5,
            float(charge_kw)
            * (percent / 100.0)
            * max(0.1, float(rte))
            * 0.5,
        )
        charge_hours = min(14.0, max(1.0, need_kwh / usable_charge_kw))
        slot_minutes = 15
        charge_slots_n = max(4, int(math.ceil(charge_hours * 60.0 / slot_minutes)))

        day_prices: dict[dt.date, list[float]] = {}
        for slot in slots:
            day_prices.setdefault(slot.time.date(), []).append(float(slot.price))
        day_average = {
            day: sum(values) / len(values)
            for day, values in day_prices.items()
            if values
        }
        # Only look ahead a few days; if no slot meets the threshold, fall back
        # to the cheapest block within the first day.
        search_pool = [
            slot
            for slot in future
            if slot.time < now + dt.timedelta(hours=72)
        ]
        chosen_idx: int | None = None
        for idx, slot in enumerate(search_pool):
            if idx + charge_slots_n > len(search_pool):
                break
            day_avg = day_average.get(slot.time.date())
            if day_avg is not None and float(slot.price) < day_avg * 0.9:
                chosen_idx = idx
                break
        if chosen_idx is None:
            limit = min(len(search_pool), 96)
            if limit < charge_slots_n:
                charge_slots_n = max(1, limit)
            candidates = range(0, max(1, limit - charge_slots_n + 1))
            if search_pool:
                chosen_idx = min(
                    candidates,
                    key=lambda i: float(search_pool[i].price),
                )
        if forced_start is not None:
            forced_idx = next(
                (
                    i
                    for i, slot in enumerate(search_pool)
                    if slot.time >= forced_start
                ),
                None,
            )
            if forced_idx is not None:
                if forced_idx + charge_slots_n > len(search_pool):
                    charge_slots_n = max(1, len(search_pool) - forced_idx)
                chosen_idx = forced_idx
        if chosen_idx is None or not search_pool:
            return None
        block = search_pool[chosen_idx : chosen_idx + charge_slots_n]
        if not block:
            return None
        avg_price = sum(float(slot.price) for slot in block) / len(block)
        start_dt = block[0].time
        end_dt = block[-1].time + dt.timedelta(minutes=slot_minutes)
        duration_hours = (end_dt - start_dt).total_seconds() / 3600.0
        start_day_avg = day_average.get(start_dt.date(), avg_price)
        start_threshold = start_day_avg * 0.9
        start_price = float(block[0].price)

        def split_windows(
            begin: dt.datetime, finish: dt.datetime, power: int
        ) -> list[TouWindow]:
            result: list[TouWindow] = []
            cursor = begin
            while cursor < finish:
                next_midnight = dt.datetime.combine(
                    cursor.date() + dt.timedelta(days=1),
                    dt.time(0, 0),
                    tzinfo=cursor.tzinfo,
                )
                boundary = min(finish, next_midnight)
                day_end = dt.datetime.combine(
                    cursor.date(),
                    dt.time(23, 59),
                    tzinfo=cursor.tzinfo,
                )
                stop_dt = min(boundary, day_end)
                if stop_dt <= cursor:
                    cursor = boundary
                    continue
                result.append(
                    TouWindow(
                        start=cursor.time().replace(second=0, microsecond=0),
                        stop=stop_dt.time().replace(second=0, microsecond=0),
                        mode="charge",
                        power=power,
                        days=mask_to_days(day_bit(cursor.date())),
                        forced=True,
                    )
                )
                cursor = boundary
            return result

        wait_text = self._t(
            "plan.cell_balance_wait",
            start=f"{start_dt:%H:%M}",
            avg=start_day_avg,
            threshold=start_threshold,
            price=start_price,
        )
        charge_text = self._t(
            "plan.cell_balance_charge",
            start=f"{start_dt:%H:%M}",
            stop=f"{end_dt:%H:%M}",
            hours=duration_hours,
            avg=avg_price,
            soc=target_soc,
        )
        windows: list[TouWindow] = []
        reasons: list[PlanReason] = []
        if start_dt > now:
            for window in split_windows(now, start_dt, 1):
                windows.append(window)
                reasons.append(PlanReason(len(windows), "standby", wait_text))
        for window in split_windows(start_dt, end_dt, percent):
            windows.append(window)
            reasons.append(PlanReason(len(windows), "charge", charge_text))
        # Hold at 100% for exactly four hours for BMS balancing.
        hold_until = end_dt + dt.timedelta(hours=4)
        hold_text = self._t("plan.cell_balance_hold")
        if end_dt < hold_until:
            for window in split_windows(end_dt, hold_until, 1):
                windows.append(window)
                reasons.append(PlanReason(len(windows), "standby", hold_text))

        schedule: list[dict[str, object]] = []
        for slot in future:
            if slot.time >= hold_until:
                break
            if slot.time < start_dt:
                power = 1
            elif slot.time < end_dt:
                power = percent
            else:
                power = 1
            schedule.append(
                {
                    "time": slot.time.isoformat(),
                    "mode": "charge",
                    "power": power,
                }
            )
        notes = [
            self._t(
                "plan.cell_balance_note",
                start=f"{start_dt:%H:%M}",
                stop=f"{end_dt:%H:%M}",
                hours=duration_hours,
                avg=avg_price,
                threshold=start_threshold,
            )
        ]
        if warning_text:
            notes.insert(0, warning_text)
        return Plan(
            windows=windows,
            reasons=reasons,
            notes=notes,
            lang=base_plan.lang,
            export_min_spread=base_plan.export_min_spread,
            slot_schedule=schedule,
        )

    async def async_set_demo_cell_balance(
        self, enabled: bool, start_time: str | None = None
    ) -> None:
        """Show a display-only cell-balancing demo plan (no inverter write)."""
        if not enabled:
            self._demo_cell_balance_payload = None
            self._publish(self.data)
            return
        now = dt.datetime.now(dt.UTC).astimezone()
        now = now.replace(second=0, microsecond=0)
        now = now - dt.timedelta(minutes=now.minute % 15)
        demo_now = now - dt.timedelta(days=1)
        forced_start = None
        if start_time:
            try:
                parts = str(start_time).split(":")
                hh, mm = int(parts[0]), int(parts[1])
                forced_start = now.replace(
                    hour=max(0, min(23, hh)),
                    minute=max(0, min(59, mm)),
                    second=0,
                    microsecond=0,
                )
            except (TypeError, ValueError):
                forced_start = None
        slots = self._price_slots_for({})
        capacity = float(self._option(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH) or 0)
        if capacity <= 0:
            count = float(self._option(CONF_BATTERY_COUNT, DEFAULT_BATTERY_COUNT))
            each = float(
                self._option(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH)
            )
            capacity = max(0.0, count * each)
        charge_kw, _ = self._power_settings({})
        rte = float(self._option(CONF_RTE, DEFAULT_RTE))
        base_plan = Plan(
            lang=self.language,
            export_min_spread=float(
                self._option(CONF_EXPORT_MIN_SPREAD, DEFAULT_EXPORT_MIN_SPREAD)
            ),
        )
        demo_plan = self._cell_balance_plan(
            slots=slots,
            now=demo_now,
            soc_now=15.0,
            capacity_kwh=capacity,
            charge_kw=charge_kw,
            rte=rte,
            target_soc=100.0,
            base_plan=base_plan,
            warning_text=self._t("plan.demo_cell_balance_note"),
            charge_percent=self._cell_balance_charge_percent(),
            forced_start=forced_start,
        )
        if demo_plan is None:
            self._demo_cell_balance_payload = None
            self._publish(self.data)
            return
        today_bit = day_bit(now)
        tomorrow = now + dt.timedelta(days=1)
        tomorrow_bit = day_bit(tomorrow)
        pairs = list(zip(demo_plan.windows, demo_plan.reasons, strict=False))

        def split_day(selected, notes):
            return {
                "windows": [window_to_dict(window) for window, _ in selected],
                "reasons": [
                    PlanReason(i, r.mode, r.text).as_dict()
                    for i, (_, r) in enumerate(selected, start=1)
                ],
                "summary": " ".join(notes),
                "notes": list(notes),
            }

        today_pairs = [pair for pair in pairs if pair[0].mask & today_bit]
        tomorrow_pairs = [
            pair
            for pair in pairs
            if pair[0].mask & tomorrow_bit and not pair[0].mask & today_bit
        ]
        self._demo_cell_balance_payload = {
            **split_day(today_pairs, list(demo_plan.notes)),
            "tomorrow": split_day(
                tomorrow_pairs,
                list(demo_plan.notes)
                if tomorrow_pairs
                else [self._t("plan.self_consumption_mode")],
            ),
            "rolling_windows": [
                window_to_dict(window)
                for window in self._rolling_windows_for_inverter(
                    demo_plan.windows, now
                )
            ],
            "slot_schedule": demo_plan.slot_schedule,
            "planned_at": now.isoformat(timespec="seconds"),
            "demo_cell_balance": True,
            "cell_balance_active": True,
            "high_price_force_charge": False,
            "min_soc": 20.0,
            "soc_used": 15.0,
            "soc_raw": 15.0,
            "cell_soc_cap": 20.0,
            "cell_soc_reason": "weak_cells",
        }
        self._publish(self.data)

    def _float_state(self, entity_id: str, default: float) -> float:
        state = self._state(entity_id)
        if state is None or state.state in ("unknown", "unavailable"):
            return default
        try:
            return float(state.state)
        except (TypeError, ValueError):
            return default

    def _plan_cheapest_hours(
        self,
        overrides: Mapping[str, Any] | None = None,
        *,
        force_rolling: bool = False,
    ) -> Plan:
        """Work out the cheapest charging / most expensive discharging hours.

        Pure computation: it reads the configured price/SoC/PV entities and
        returns the plan (with the reasoning behind every window), but never
        touches the inverter. Both the ``set_cheapest_hours`` and
        ``calculate_cheapest_hours`` services are built on this.
        """
        overrides = overrides or {}
        effective_mode = "auto" if force_rolling else self.planner_manual_mode

        def setting(key: str, default: Any) -> Any:
            if key in overrides and overrides[key] is not None:
                return overrides[key]
            return self._option(key, default)

        soc_entity = self._configured_soc_entity()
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
        now = dt.datetime.now(dt.UTC).astimezone()
        # Plan from the current 15-min slot onward; past slots cannot be changed.
        now = now.replace(second=0, microsecond=0)
        now = now - dt.timedelta(minutes=now.minute % 15)
        slots = self._price_slots_for(overrides)
        high_price_event = self._high_price_event(
            slots, now, self._simulated_peak_dates(overrides)
        )
        high_price_force = high_price_event is not None
        # Full charge is the target for the planner calculation.
        target_soc = 100.0
        override_min_soc = overrides.get(CONF_MIN_SOC) is not None
        base_min_soc = max(20.0, float(setting(CONF_MIN_SOC, DEFAULT_MIN_SOC)))
        applied_extra_margin = 0.0 if override_min_soc else self._extra_safety_margin()
        min_soc = self._min_soc_with_extra(base_min_soc, applied_extra_margin)
        high_price_message = self._schedule_high_price_notice(
            high_price_event,
            min_soc=min_soc,
            target_soc=100.0,
        )
        # Protect against emptying on expensive hours when near-empty.  Use the
        # configured SOC entity (an effective/voltage-based SOC is less optimistic)
        # and derate it further when cell voltages/spread or the BMS protection
        # state say the pack is actually nearly empty.
        cell_v = self.data.get("min_cell_voltage")
        cell_spread = self.data.get("cell_spread")
        soc_now_raw = self._float_state(soc_entity, target_soc)
        soc_adjust = self._soc_reserve_adjustment()
        soc_now = max(0.0, min(100.0, soc_now_raw - soc_adjust))
        cell_cap, cell_reason = self._cell_soc_cap(min_soc)
        if cell_cap is not None:
            soc_now = min(soc_now, cell_cap)
        threshold_mv = self._min_cell_voltage()
        critical_cell = cell_v is not None and cell_v <= 3000
        low_cell = cell_v is not None and cell_v <= threshold_mv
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

        soc = soc_now
        pv_remaining = self._float_state(pv_entity, 0.0)
        # Conservative solar: only 50% of forecast is assumed to charge/offset load.
        pv_credit_kwh = max(0.0, pv_remaining * 0.5)
        # Hourly solar forecast split into 15-min segments (kWh per slot).
        pv_profile = self._pv_forecast_slots(now, slot_minutes=15)

        # The measured quarter-hour load profile replaces the flat standby when we
        # have one, so the plan follows the real daily rhythm.
        test_today, test_tomorrow = self._test_temp_overrides(overrides)
        load_profile = self._load_profile_sequence(test_today, test_tomorrow)
        tomorrow_start = (now + dt.timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        rolling_limit = (now + dt.timedelta(days=PLANNER_HORIZON_DAYS)).replace(
            hour=23, minute=59, second=59, microsecond=999999
        )
        # The aggressive $$ mode keeps its original two-day horizon; the normal
        # planner optimises the whole rolling 7-day x 96-slot opportunity list.
        limit = (
            horizon_end(now)
            if effective_mode == "aggressive"
            else rolling_limit
        )
        max_windows = max(8, (PLANNER_HORIZON_DAYS + 1) * 8)

        def build(window_slots, moment, current_soc, end):
            return build_plan(
                window_slots,
                moment,
                soc=current_soc,
                capacity_kwh=capacity_kwh,
                charge_power_kw=charge_kw,
                discharge_power_kw=discharge_kw,
                target_soc=target_soc,
                min_soc=min_soc,
                pv_credit_kwh=pv_credit_kwh,
                pv_profile=pv_profile,
                standby_kw=standby_kw,
                load_profile=load_profile,
                export_hours=None if export_hours is None else float(export_hours),
                export_min_spread=export_min_spread,
                rte=rte,
                battery_cost_per_kwh=battery_cost_per_kwh,
                charge_windows=charge_windows,
                discharge_windows=discharge_windows,
                max_windows=max_windows,
                power_percent=window_power,
                lang=self.language,
                end=end,
                peak_runs=(
                    [
                        (run["start"], run["stop"])
                        for run in high_price_event.get("runs", [])
                    ]
                    if high_price_event is not None
                    else None
                ),
            )

        # One optimisation over the rolling published horizon (up to 7 x 96
        # quarter-hour slots). Today and tomorrow are the writable/staged views;
        # the forecast days are slices of this same plan.
        full = build(slots, now, soc, limit)
        if effective_mode == "aggressive":
            aggressive_min_soc = max(30.0, min_soc)
            try:
                aggressive_full = build_aggressive_plan(
                    slots,
                    now,
                    soc=soc,
                    capacity_kwh=capacity_kwh,
                    charge_power_kw=charge_kw,
                    discharge_power_kw=discharge_kw,
                    target_soc=target_soc,
                    min_soc=aggressive_min_soc,
                    pv_credit_kwh=pv_credit_kwh,
                    pv_profile=pv_profile,
                    standby_kw=standby_kw,
                    load_profile=load_profile,
                    export_hours=None if export_hours is None else float(export_hours),
                    rte=rte,
                    battery_cost_per_kwh=battery_cost_per_kwh,
                    export_min_spread=export_min_spread,
                    export_vat_percent=float(self._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT) or 0),
                    export_vat_from=self._pricing_switchover_date(),
                    max_windows=8,
                    charge_windows=charge_windows,
                    discharge_windows=discharge_windows,
                    power_percent=window_power,
                    lang=self.language,
                    end=limit,
                )
                eval_common = dict(
                    prices=slots,
                    now=now,
                    soc=soc,
                    capacity_kwh=capacity_kwh,
                    target_soc=target_soc,
                    charge_power_kw=charge_kw,
                    discharge_power_kw=discharge_kw,
                    standby_kw=standby_kw,
                    load_profile=load_profile,
                    pv_credit_kwh=pv_credit_kwh,
                    pv_profile=pv_profile,
                    export_hours=None if export_hours is None else float(export_hours),
                    rte=rte,
                    battery_cost_per_kwh=battery_cost_per_kwh,
                    export_min_spread=export_min_spread,
                    export_vat_percent=float(self._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT) or 0),
                    export_vat_from=self._pricing_switchover_date(),
                    end=limit,
                )
                normal_cost = evaluate_plan_cost(
                    full.windows, min_soc=min_soc, **eval_common
                )
                aggressive_cost = evaluate_plan_cost(
                    aggressive_full.windows, min_soc=aggressive_min_soc, **eval_common
                )
                if aggressive_cost < normal_cost - 1e-6:
                    full = aggressive_full
                else:
                    full.notes.append(self._t("plan.aggressive_fallback"))
            except Exception:
                _LOGGER.debug("Aggressive planner failed; keeping A plan", exc_info=True)
                full.notes.append(self._t("plan.aggressive_fallback"))
        balance_applied = False
        warning = self.data.get("bms_warning")
        if not isinstance(warning, dict):
            warning = self._evaluate_cell_warning(self.data, now)
        warning_level = str(warning.get("level") or "ok")
        if cell_reason or warning_level != "ok":
            balance_plan = self._cell_balance_plan(
                slots=slots,
                now=now,
                soc_now=soc_now,
                capacity_kwh=capacity_kwh,
                charge_kw=charge_kw,
                rte=rte,
                target_soc=target_soc,
                base_plan=full,
                warning_text=str(warning.get("text") or ""),
                charge_percent=self._cell_balance_charge_percent(window_power),
            )
            if balance_plan is not None:
                full = balance_plan
                balance_applied = True
        if high_price_force and high_price_message:
            full.notes.insert(0, high_price_message)
        pairs = list(zip(full.windows, full.reasons, strict=False))
        today_bit = day_bit(now)
        tomorrow_bit = day_bit(tomorrow_start)
        today_pairs = [pair for pair in pairs if pair[0].mask & today_bit]
        tomorrow_pairs = [
            pair
            for pair in pairs
            if pair[0].mask & tomorrow_bit and not pair[0].mask & today_bit
        ]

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
            else Plan(lang=full.lang, notes=[self._t("plan.self_consumption_mode")])
        )
        plan.outlook = {}
        for offset in range(2, PLANNER_HORIZON_DAYS + 1):
            day_date = now.date() + dt.timedelta(days=offset)
            day_bit_mask = day_bit(
                dt.datetime.combine(day_date, dt.time(0, 0), tzinfo=now.tzinfo)
            )
            day_pairs = [
                pair
                for pair in pairs
                if pair[0].mask & day_bit_mask
                and not pair[0].mask & today_bit
                and not pair[0].mask & tomorrow_bit
            ]
            day_key = day_date.isoformat()
            plan.outlook[day_key] = (
                split(day_pairs, [self._t("plan.tomorrow_predicted_prices")])
                if day_pairs
                else Plan(
                    lang=full.lang,
                    notes=[self._t("plan.self_consumption_mode")],
                )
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
        note += self._profile_temp_note(test_today, test_tomorrow)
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
        if (critical_cell or low_cell) and soc_now < target_soc and not balance_applied:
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

        if cell_reason:
            plan.notes.insert(
                0,
                self._t(
                    "plan.cell_limited_soc",
                    voltage=int(cell_v) if cell_v is not None else 0,
                    spread=int(cell_spread) if cell_spread is not None else 0,
                    bms=self._float_state(DEFAULT_SOC_ENTITY, soc_now_raw),
                    soc=soc_now,
                ),
            )
        for day_plan in [plan, plan.tomorrow, *plan.outlook.values()]:
            if day_plan is not None:
                day_plan.soc_used = soc_now
                day_plan.soc_raw = soc_now_raw
                day_plan.cell_soc_cap = cell_cap
                day_plan.cell_soc_reason = cell_reason
                day_plan.cell_balance_active = balance_applied
                day_plan.min_soc_used = min_soc
                day_plan.extra_safety_margin = applied_extra_margin
                day_plan.high_price_force_charge = high_price_force

        if not plan.windows:
            plan.notes.insert(0, self._t("plan.self_consumption_mode"))
        margin_label = self._safety_margin_label(base_min_soc, applied_extra_margin)
        if margin_label:
            plan.notes.insert(0, margin_label)
            for day_plan in [plan.tomorrow, *plan.outlook.values()]:
                if day_plan is not None and margin_label not in day_plan.notes:
                    day_plan.notes.insert(0, margin_label)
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
            "soc_used": getattr(plan, "soc_used", None),
            "soc_raw": getattr(plan, "soc_raw", None),
            "cell_soc_cap": getattr(plan, "cell_soc_cap", None),
            "cell_soc_reason": getattr(plan, "cell_soc_reason", None),
            "cell_balance_active": bool(getattr(plan, "cell_balance_active", False)),
            "high_price_force_charge": bool(getattr(plan, "high_price_force_charge", False)),
            "extra_safety_margin": self._extra_safety_margin(),
            "safety_margin_label": self._safety_margin_label(),
            "min_cell_voltage_mv": self.data.get("min_cell_voltage"),
            "cell_spread_mv": self.data.get("cell_spread"),
            "bms_discharge_protection": self._bms_discharge_protection(),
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
            "min_soc": float(
                getattr(plan, "min_soc_used", None)
                if getattr(plan, "min_soc_used", None) is not None
                else self._effective_min_soc()
            ),
            "extra_safety_margin": float(getattr(plan, "extra_safety_margin", self._extra_safety_margin()) or 0),
            "safety_margin_label": self._safety_margin_label(),
            "target_soc": 100.0,
            "soc_used": getattr(plan, "soc_used", None),
            "soc_raw": getattr(plan, "soc_raw", None),
            "cell_soc_cap": getattr(plan, "cell_soc_cap", None),
            "cell_soc_reason": getattr(plan, "cell_soc_reason", None),
            "cell_balance_active": bool(getattr(plan, "cell_balance_active", False)),
            "high_price_force_charge": bool(getattr(plan, "high_price_force_charge", False)),
            "pricing": {
                "supplier_name": str(self._option(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME) or ""),
                "gas_entity": self._gas_entity() or "",
                "gas_price_per_m3": self._gas_price_per_m3(),
                "gas_calorific_kwh_per_m3": self._gas_calorific_kwh_per_m3(),
                "heating_base_temp_c": DEFAULT_HEATING_BASE_TEMP_C,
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
                **self._pricing_year_metadata(now),
            },
            "tomorrow": staged,
            "slot_schedule": self._slot_schedule,
            "rolling_windows": [window_to_dict(w) for w in rolling],
            "planner_manual_mode": self.planner_manual_mode,
            "planner_manual_resume_at": self.planner_manual_resume_at,
            "auto_replan_enabled": self.auto_replan_enabled,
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
        windows: list[TouWindow] = []
        for item in staged:
            window = TouWindow.from_signed_power(
                start=_as_time(item["start"]),
                stop=_as_time(item["stop"]),
                signed_power=int(item["power"]),
                days=str(item.get("days") or "all"),
            )
            window.forced = bool(item.get("forced"))
            windows.append(window)
        return windows

    def _apply_planner_manual_mode(self, mode: str) -> str:
        order = ["auto", "aggressive", "permanent", "until_tomorrow", "keep_today", "keep_tomorrow"]
        nxt = mode if mode in order else "auto"
        self.planner_manual_mode = nxt
        now = dt.datetime.now(dt.UTC).astimezone()
        if nxt in ("auto", "aggressive"):
            self.planner_manual_resume_at = None
            self.auto_replan_enabled = True
        elif nxt in ("permanent", "keep_today", "keep_tomorrow"):
            self.planner_manual_resume_at = None
            self.auto_replan_enabled = False
        else:  # until_tomorrow
            tomorrow = (now + dt.timedelta(days=1)).replace(
                hour=0, minute=0, second=0, microsecond=0
            )
            self.planner_manual_resume_at = tomorrow.isoformat(timespec="seconds")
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
        """Cycle planner mode: auto (A) -> aggressive ($$) -> permanent (M) -> until_tomorrow (M1) -> auto."""
        order = ["auto", "aggressive", "permanent", "until_tomorrow"]
        cur = self.planner_manual_mode if self.planner_manual_mode in order else "auto"
        nxt = order[(order.index(cur) + 1) % len(order)]
        return await self.async_set_planner_manual_mode(nxt)

    async def async_set_planner_manual_mode(self, mode: str) -> str:
        """Set planner mode directly and refresh automatic modes immediately."""
        nxt = self._apply_planner_manual_mode(mode)
        try:
            await self._plan_store.async_save(dict(self._plan or {}))
        except Exception:
            _LOGGER.debug("Could not save planner mode immediately", exc_info=True)
        if nxt in ("auto", "aggressive"):
            try:
                if self._cell_protection_active():
                    # Returning to Auto must immediately re-plan the fixed cell
                    # balancing block, even after manual edits.
                    await self.async_auto_replan(force=True)
                else:
                    await self.async_recalculate_costs(force=True)
            except Exception:
                _LOGGER.debug("Immediate recalculation after mode change failed", exc_info=True)
                try:
                    await self.async_recalculate_costs(force=True)
                except Exception:
                    pass
        return nxt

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
        self._slot_schedule = []
        self._plan["slot_schedule"] = []
        await self._plan_store.async_save(dict(self._plan))
        self._publish(self.data)

    async def async_copy_today_to_tomorrow(self) -> None:
        """Copy today's inverter windows to tomorrow's staged plan."""
        current = self._current_windows()
        if not current:
            return
        windows = [window_to_dict(w) for w in current if w.enabled]
        await self.async_stage_tomorrow(windows, reason=self._t("log.copied_from_today"))

    async def async_copy_tomorrow_to_today(self) -> None:
        """Copy tomorrow's staged plan to today's windows (applies to inverter)."""
        staged = (self._plan or {}).get("tomorrow") or {}
        windows = list(staged.get("windows") or [])
        if not windows:
            return
        await self.async_set_windows(windows, reason=self._t("log.copied_from_tomorrow"))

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
                "guard", result="error", reason=self._t("log.tomorrow_swap_blocked")
            )
            self._publish(self.data)
            return
        staged = (self._plan or {}).get("tomorrow") or {}
        windows = list(staged.get("windows") or [])
        reason = staged.get("summary") or self._t("plan.tomorrow_staged_plan")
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
            reason = self._t("plan.self_consumption_mode")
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
                today = dt.datetime.now(dt.UTC).astimezone().date()
                for f in fc:
                    dtv = f.get("datetime")
                    if dtv is None:
                        continue
                    try:
                        fd = dt.datetime.fromisoformat(str(dtv).replace("Z", "+00:00"))
                    except ValueError:
                        continue
                    fd = fd.astimezone().date() if fd.tzinfo else fd.date()
                    if fd == today:
                        temp = f.get("temperature")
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

    def _profile_temp_note(
        self,
        test_today: float | None = None,
        test_tomorrow: float | None = None,
    ) -> str:
        """Human note: which temp/date range was used for consumption estimate."""
        _days, matches = self._matched_day_profiles(test_today, test_tomorrow)
        if matches:
            now = dt.datetime.now(dt.UTC).astimezone().date()
            parts: list[str] = []
            for offset, day_key in ((0, "day.today"), (1, "day.tomorrow")):
                key = (now + dt.timedelta(days=offset)).isoformat()
                info = matches.get(key)
                if not info:
                    continue
                label = self._t(day_key)
                near = ""
                if not info.get("exact"):
                    near = self._t("plan.profile_nearest")
                test_tag = self._t("plan.profile_test_tag") if info.get("test") else ""
                parts.append(
                    self._t(
                        "plan.profile_matched_item",
                        day=f"{label}{test_tag}",
                        target=float(info["target_temp"]),
                        source=info["source_date"],
                        source_temp=float(info["source_temp"]),
                        near=near,
                    )
                )
            if parts:
                return self._t(
                    "plan.profile_matched_summary",
                    head=self._t("plan.load_profile_head"),
                    parts="; ".join(parts),
                )
        info = self._selected_profile_temp_bin()
        if not info:
            return ""
        b = int(info["bin"])
        c = float(info.get("bin_c") or 2.0)
        lo = b - c / 2.0
        hi = b + c / 2.0
        dates = info.get("dates") or []
        n = len(dates)
        shown = ", ".join(dates[-3:]) if dates else self._t("plan.profile_temp_none")
        kwh = info.get("day_kwh")
        kwh_txt = (
            self._t("plan.profile_temp_kwh", kwh=kwh)
            if isinstance(kwh, (int, float))
            else ""
        )
        more = self._t("plan.profile_temp_more", count=n - 3) if n > 3 else ""
        return self._t(
            "plan.profile_temp_summary",
            temp=float(info["temp"]),
            lo=lo,
            hi=hi,
            count=n,
            shown=shown,
            more=more,
            kwh=kwh_txt,
        )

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

        Starts at the battery's current state of charge and walks forward through
        the planner horizon, following the Time-of-Use windows that are configured
        on the inverter right now. The house's standby consumption is drawn from
        the battery too, so the forecast shows the real drain. This is what the
        planner and week card draw after the measured part of the graph: the state
        of charge you get if you leave today's plan as it is.
        """
        overrides = overrides or {}
        test_today, test_tomorrow = self._test_temp_overrides(overrides)

        def setting(key: str, default: Any) -> Any:
            if key in overrides and overrides[key] is not None:
                return overrides[key]
            return self._option(key, default)

        soc_entity = self._configured_soc_entity()
        capacity_kwh = float(setting(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH))
        charge_kw, discharge_kw = self._power_settings(overrides)
        standby_kw = self._standby_setting(overrides)
        target_soc = float(setting(CONF_TARGET_SOC, DEFAULT_TARGET_SOC))
        min_soc = self._plan_min_soc(overrides)
        max_soc = float(overrides.get("max_soc", DEFAULT_TARGET_SOC))
        rte = float(setting(CONF_RTE, DEFAULT_RTE))

        soc_raw = self._float_state(soc_entity, target_soc)
        soc = max(0.0, min(100.0, soc_raw - self._soc_reserve_adjustment()))
        cell_cap, _ = self._cell_soc_cap(min_soc)
        if cell_cap is not None:
            soc = min(soc, cell_cap)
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
        # Planner-only view: show the expected SoC across the full 7-day
        # price horizon. This never programs future windows into the inverter.
        end = (
            now + dt.timedelta(days=PLANNER_HORIZON_DAYS + 1)
        ).replace(hour=0, minute=0, second=0, microsecond=0) + dt.timedelta(
            seconds=1
        )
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
            load_profile=self._load_profile_sequence(test_today, test_tomorrow),
            pv_profile=self._pv_forecast_slots(now, slot_minutes=15),
            min_soc=min_soc,
            max_soc=max_soc,
            rte=rte,
        )

    async def async_planner_outlook(
        self, overrides: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """Per-day views of the single rolling 7-day / 672-slot plan.

        The optimizer runs once over today plus all available forecast days
        (today + 6 = 7 x 96 slots). Days beyond tomorrow are only slices of that
        same plan, never separately recomputed or written to the inverter.
        """
        overrides = overrides or {}
        try:
            plan = self._plan_cheapest_hours(overrides, force_rolling=True)
        except HomeAssistantError:
            return {"windows": [], "days": []}
        now = dt.datetime.now(dt.UTC).astimezone()
        today = now.date()
        outlook = plan.outlook or {}
        if not outlook:
            return {"windows": [], "days": []}

        all_windows = []
        for day_plan in [plan, plan.tomorrow, *outlook.values()]:
            if day_plan is not None:
                all_windows.extend(day_plan.windows)
        sim_overrides = dict(overrides)
        sim_overrides["windows"] = [
            window_to_dict(window) for window in all_windows
        ]
        try:
            actual_points = await self.async_forecast_soc(sim_overrides)
        except Exception:
            actual_points = []

        def soc_at(moment: dt.datetime) -> float:
            value = self._watched_soc(self._effective_min_soc())[0]
            for point_time, point_soc in actual_points:
                if point_time <= moment:
                    value = float(point_soc)
                else:
                    break
            return value

        hint_windows: list[dict[str, Any]] = []
        days: list[dict[str, Any]] = []
        for offset in range(2, PLANNER_HORIZON_DAYS + 1):
            day = today + dt.timedelta(days=offset)
            day_key = day.isoformat()
            day_plan = outlook.get(day_key)
            if day_plan is None:
                continue
            day_start = dt.datetime.combine(
                day, dt.time(0, 0), tzinfo=now.tzinfo
            )
            day_end = day_start + dt.timedelta(days=1)
            windows = [window_to_dict(window) for window in day_plan.windows]
            hint_windows.extend(windows)
            days.append(
                {
                    "date": day_key,
                    "windows": windows,
                    "start_soc": round(soc_at(day_start), 1),
                    "end_soc": round(soc_at(day_end), 1),
                }
            )
        return {"windows": hint_windows, "days": days}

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
        await self._plan_store.async_save(dict(self._plan))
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
            return self._t("log.guard_spread", spread=spread, voltage=voltage)
        # LFP temperature danger zone (5C warning margin).
        t_min = self._float_state("sensor.battery_min_cell_temperature", None)
        t_max = self._float_state("sensor.battery_max_cell_temperature", None)
        if t_min is not None and t_min < 5.0:
            return self._t("log.guard_temp_min_low", temp=t_min)
        if t_min is not None and t_min > 55.0:
            return self._t("log.guard_temp_min_high", temp=t_min)
        if t_max is not None and t_max > 50.0:
            return self._t("log.guard_temp_max_high", temp=t_max)
        if t_max is not None and t_max < 0.0:
            return self._t("log.guard_temp_max_low", temp=t_max)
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
            self._record("guard", result="ok", reason=self._t("log.cell_danger_idle"))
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

    async def async_recalculate_costs(self, *, force: bool = False) -> Plan | None:
        """Recompute plan/costs every 15 min without writing to inverter."""
        try:
            await self._async_refresh_tibber_prices()
            if self.planner_manual_mode not in ("auto", "aggressive"):
                # Manual mode (M/M1): the stored schedule is the user's plan.
                # Never replace it with a freshly computed cheapest-hours plan.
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
        """Keep the configured min SOC fixed; cell weakness is handled by the watched SOC.

        Older builds rewrote ``min_soc`` to the optimistic BMS SOC when a cell
        dipped, which left a huge fixed reserve (for example Safety 46%).  The
        planner now derates its watched SOC instead, so the configured minimum
        reserve stays under user control.
        """
        return None

    async def async_auto_replan(self, *, force: bool = False) -> Plan | None:
        """Re-check the plan and apply it when it is no longer optimal.

        Runs every quarter hour, a minute before the boundary. When the freshly
        planned windows differ from the ones on the inverter, the new plan is
        written and the reason is logged. Returns the applied :class:`Plan`, or
        ``None`` when nothing changed (or auto-replanning is paused).

        Every 15-minute re-check incorporates changed circumstances (prices,
        SOC, forecasts, profiles) even while a window is currently active.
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
        if not force and (
            not self.auto_replan_enabled
            or self.planner_manual_mode not in ("auto", "aggressive")
        ):
            # Manual mode (M/M1) is a hard stop: never recompute over the stored
            # schedule and never write to the inverter, even if an old rolling
            # slot schedule exists.
            return None
        now = dt.datetime.now(dt.UTC).astimezone()
        # The dedicated 23:59 job owns the last write of the day; a quarter-hour
        # re-check must not replace the staged tomorrow plan at that moment.
        if now.hour == 23 and now.minute >= 59:
            return None
        has_schedule = bool(self._slot_schedule)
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

        # ABC 15-min execution: A=prev, B=current, C=next, D=off. Always send.
        if has_schedule:
            abc = self._abc_windows_from_schedule(now)
            if abc is not None:
                plan.windows = abc[:4]

        target = self._rolling_windows_for_inverter(plan.windows, now)
        if not has_schedule and self._same_windows(current, target):
            self._remember_plan(plan)
            return None

        reason = self._replan_reason(current, plan, slots)
        return await self.async_set_cheapest_hours(
            action="auto_replan", reason=reason, plan=plan
        )
