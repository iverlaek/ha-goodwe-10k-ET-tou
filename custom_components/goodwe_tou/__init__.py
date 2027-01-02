"""The Goodwe Time-Of-Use optimiser integration."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EVENT_HOMEASSISTANT_STARTED, Platform
from homeassistant.core import CoreState, HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)

from .activity import MAX_ENTRIES
from .calibration import parse_window
from .const import (
    CALIBRATION_MODE_NOW,
    CALIBRATION_MODE_WINDOW,
    CONF_CALIBRATION_MODE,
    CONF_CALIBRATION_WINDOW,
    CONF_BATTERY_COST_PER_KWH,
    CONF_CAPACITY_KWH,
    CONF_CHARGE_KW,
    CONF_CHARGE_WINDOWS,
    CONF_COMM_ADDR,
    CONF_DISCHARGE_KW,
    CONF_DISCHARGE_WINDOWS,
    CONF_EXPORT_HOURS,
    CONF_EXPORT_MIN_SPREAD,
    CONF_EXPORT_LIMIT,
    CONF_EXTRA_SAFETY_MARGIN,
    CONF_HOST,
    CONF_MIN_CELL_VOLTAGE,
    CONF_MIN_SOC,
    CONF_PORT,
    CONF_POWER_KW,
    CONF_PRICE_ENTITY,
    CONF_PRICE_SOURCE,
    CONF_PV_ENTITY,
    CONF_PV_FACTOR,
    CONF_RECHECK_MINUTES,
    CONF_RTE,
    CONF_SOC_ENTITY,
    CONF_STANDBY_KW,
    CONF_TARGET_SOC,
    CONF_TIBBER_HOME,
    CONF_TIBBER_PRICES,
    CONF_JEROEN_API_KEY_FILE,
    CONF_ENERGY_TAX_THIS_YEAR_PER_KWH,
    CONF_VAT_PERCENT,
    CONF_WINDOW_POWER,
    DEFAULT_CALIBRATION_MODE,
    DEFAULT_CALIBRATION_WINDOW,
    DEFAULT_COMM_ADDR,
    DEFAULT_LANGUAGE,
    DEFAULT_PORT,
    DEFAULT_PRICE_ENTITY,
    DEFAULT_PRICE_SOURCE,
    DEFAULT_RECHECK_MINUTES,
    DEFAULT_RETRIES,
    DEFAULT_TIBBER_HOME,
    DEFAULT_TIBBER_PRICES,
    DEFAULT_JEROEN_API_KEY_FILE,
    DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH,
    DEFAULT_VAT_PERCENT,
    DEFAULT_TIMEOUT,
    DOMAIN,
    PRICE_SOURCES,
    PRICE_SOURCE_JEROEN,
    PRICE_SOURCE_TIBBER,
)
from .coordinator import (
    GoodweTouCoordinator,
    JeroenPriceCoordinator,
    TibberPriceCoordinator,
    window_to_dict,
)
from .goodwe_udp import GoodweUdpClient
from .i18n import resolve_language, translate

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.TIME,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.TEXT,
    Platform.BUTTON,
    Platform.SWITCH,
    Platform.SENSOR,
]

SERVICE_SET_CHEAPEST_HOURS = "set_cheapest_hours"
SERVICE_CALCULATE_CHEAPEST_HOURS = "calculate_cheapest_hours"
SERVICE_SET_WINDOWS = "set_windows"
SERVICE_STAGE_TOMORROW = "stage_tomorrow"
SERVICE_FORECAST_SOC = "forecast_soc"
SERVICE_PLANNER_OUTLOOK = "planner_outlook"
SERVICE_GET_ACTIVITY = "get_activity"
SERVICE_GET_INVOICE = "get_invoice"
SERVICE_GET_COST_SERIES = "get_cost_series"
SERVICE_GET_GAS_SERIES = "get_gas_series"
SERVICE_GET_PLAN_HISTORY = "get_plan_history"
SERVICE_GET_PREREQUISITES = "get_prerequisites"
SERVICE_SET_MIN_SOC = "set_min_soc"
SERVICE_LOAD_SUPPLIER_PROFILE = "load_supplier_profile"
SERVICE_LOAD_TAX_PROFILE = "load_tax_profile"
SERVICE_GET_PROFILE = "get_profile"
SERVICE_LOG_REASON = "log_reason"
SERVICE_GET_DECISIONS = "get_decisions"
SERVICE_GET_LOG_FILES = "get_log_files"
SERVICE_CLEANUP_LOG_FILES = "cleanup_log_files"
SERVICE_GET_TRAINING_DATA = "get_training_data"
SERVICE_RUN_CALIBRATION = "run_charge_calibration"
SERVICE_SET_SLOT_SCHEDULE = "set_slot_schedule"
SERVICE_REFRESH_PROFILE = "refresh_profile"
SERVICE_APPLY_SETTINGS = "apply_settings"
SERVICE_REVERT_SETTINGS = "revert_settings"
SERVICE_CYCLE_PLANNER_MANUAL_MODE = "cycle_planner_manual_mode"
SERVICE_SET_PLANNER_MANUAL_MODE = "set_planner_manual_mode"
SERVICE_CLEAR_PLAN_SCHEMES = "clear_plan_schemes"
SERVICE_SET_CELL_DEMO = "set_cell_balance_demo"

_URL_PATH = "/goodwe_tou"
_CARD_FILES = [
    "goodwe-tou-card.js",
    "goodwe-tou-planner-card.js",
    "goodwe-tou-log-card.js",
    "goodwe-tou-power-card.js",
    "goodwe-tou-profile-card.js",
    "goodwe-tou-cost-card.js",
    "goodwe-tou-soc-card.js",
    "goodwe-tou-savings-card.js",
    "goodwe-tou-deviation-card.js",
    "goodwe-tou-mode-card.js",
    "goodwe-tou-config-link-card.js",
]
_FRONTEND_KEY = "__frontend__"

_INTEGRATION_VERSION_CACHE: str | None = None


def _integration_version() -> str:
    global _INTEGRATION_VERSION_CACHE
    if _INTEGRATION_VERSION_CACHE is not None:
        return _INTEGRATION_VERSION_CACHE
    try:
        import json as _json
        manifest = _json.loads((Path(__file__).parent / "manifest.json").read_text(encoding="utf-8"))
        _INTEGRATION_VERSION_CACHE = str(manifest.get("version") or "0")
    except Exception:
        _INTEGRATION_VERSION_CACHE = "0"
    return _INTEGRATION_VERSION_CACHE

SERVICE_SET_CHEAPEST_HOURS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_PRICE_ENTITY): cv.entity_id,
        vol.Optional(CONF_PRICE_SOURCE): vol.In(PRICE_SOURCES),
        vol.Optional(CONF_JEROEN_API_KEY_FILE, default=DEFAULT_JEROEN_API_KEY_FILE): str,
        vol.Optional(CONF_SOC_ENTITY): cv.entity_id,
        vol.Optional(CONF_PV_ENTITY): cv.entity_id,
        vol.Optional(CONF_CAPACITY_KWH): vol.All(
            vol.Coerce(float), vol.Range(min=1, max=200)
        ),
        vol.Optional(CONF_POWER_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=100)
        ),
        vol.Optional(CONF_CHARGE_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_DISCHARGE_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_STANDBY_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_EXPORT_HOURS): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=24)
        ),
        vol.Optional(CONF_EXPORT_MIN_SPREAD): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=1)
        ),
        vol.Optional(CONF_EXPORT_LIMIT): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=65535)
        ),
        vol.Optional(CONF_TARGET_SOC): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_MIN_SOC): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_PV_FACTOR): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=1)
        ),
        vol.Optional(CONF_RTE): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=1)
        ),
        vol.Optional(CONF_BATTERY_COST_PER_KWH): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=10)
        ),
        vol.Optional(CONF_CHARGE_WINDOWS): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=4)
        ),
        vol.Optional(CONF_DISCHARGE_WINDOWS): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=4)
        ),
        vol.Optional(CONF_WINDOW_POWER): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=100)
        ),
        vol.Optional(CONF_MIN_CELL_VOLTAGE): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=4000)
        ),
        vol.Optional("test_today_temp"): vol.All(
            vol.Coerce(float), vol.Range(min=-60, max=60)
        ),
        vol.Optional("test_tomorrow_temp"): vol.All(
            vol.Coerce(float), vol.Range(min=-60, max=60)
        ),
        vol.Optional("test_peak_simulations"): vol.All(
            cv.ensure_list,
            [
                vol.Schema(
                    {
                        vol.Required("day_offset"): vol.All(
                            vol.Coerce(int), vol.Range(min=0, max=6)
                        ),
                        vol.Required("start"): cv.string,
                        vol.Required("end"): cv.string,
                        vol.Required("factor"): vol.All(
                            vol.Coerce(float), vol.Range(min=-10, max=10)
                        ),
                    }
                )
            ],
        ),
    }
)

SERVICE_FORECAST_SOC_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_SOC_ENTITY): cv.entity_id,
        vol.Optional(CONF_CAPACITY_KWH): vol.All(
            vol.Coerce(float), vol.Range(min=1, max=200)
        ),
        vol.Optional(CONF_POWER_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=100)
        ),
        vol.Optional(CONF_CHARGE_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_DISCHARGE_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_STANDBY_KW): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_MIN_SOC): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional("max_soc"): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=100)
        ),
        vol.Optional(CONF_RTE): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=1)
        ),
        vol.Optional("windows"): list,
        vol.Optional("test_today_temp"): vol.All(
            vol.Coerce(float), vol.Range(min=-60, max=60)
        ),
        vol.Optional("test_tomorrow_temp"): vol.All(
            vol.Coerce(float), vol.Range(min=-60, max=60)
        ),
        vol.Optional("test_peak_simulations"): vol.All(
            cv.ensure_list,
            [
                vol.Schema(
                    {
                        vol.Required("day_offset"): vol.All(
                            vol.Coerce(int), vol.Range(min=0, max=6)
                        ),
                        vol.Required("start"): cv.string,
                        vol.Required("end"): cv.string,
                        vol.Required("factor"): vol.All(
                            vol.Coerce(float), vol.Range(min=-10, max=10)
                        ),
                    }
                )
            ],
        ),
    }
)

SERVICE_SETTINGS_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_CAPACITY_KWH): vol.All(
            vol.Coerce(float), vol.Range(min=1, max=200)
        ),
        vol.Optional(CONF_EXPORT_MIN_SPREAD): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=1)
        ),
        vol.Optional(CONF_BATTERY_COST_PER_KWH): vol.All(
            vol.Coerce(float), vol.Range(min=0, max=1)
        ),
        vol.Optional(CONF_RTE): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=1)),
    }
)

SERVICE_SET_SLOT_SCHEDULE_SCHEMA = vol.Schema(
    {
        vol.Required("slots"): [dict],
    }
)

SERVICE_SET_WINDOWS_SCHEMA = vol.Schema(
    {
        vol.Required("windows"): vol.All(
            cv.ensure_list,
            [
                vol.Schema(
                    {
                        vol.Required("start"): cv.time,
                        vol.Required("stop"): cv.time,
                        vol.Required("power"): vol.All(
                            vol.Coerce(int), vol.Range(min=-100, max=100)
                        ),
                        vol.Optional("days"): cv.string,
                        # calculate_cheapest_hours returns mode/enabled; accept
                        # and ignore them so optimized windows can be applied.
                        vol.Optional("mode"): cv.string,
                        vol.Optional("enabled"): cv.boolean,
                        vol.Optional("forced"): cv.boolean,
                    }
                )
            ],
        ),
        # Optional explanation of why these windows were chosen (the planner
        # card passes the plan summary). It is stored in the activity log.
        vol.Optional("reason"): cv.string,
        vol.Optional("update_plan", default=True): cv.boolean,
    }
)

SERVICE_GET_ACTIVITY_SCHEMA = vol.Schema(
    {
        vol.Optional("limit"): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=MAX_ENTRIES)
        ),
        vol.Optional("window"): vol.All(vol.Coerce(int), vol.Range(min=1, max=4)),
        vol.Optional("result"): vol.In(["ok", "error"]),
        vol.Optional("day"): cv.string,
        vol.Optional("start"): cv.string,
        vol.Optional("end"): cv.string,
    }
)

SERVICE_GET_PROFILE_SCHEMA = vol.Schema({})

SERVICE_GET_INVOICE_SCHEMA = vol.Schema(
    {
        vol.Optional("month"): cv.string,
    }
)

SERVICE_GET_PLAN_HISTORY_SCHEMA = vol.Schema(
    {
        vol.Optional("month"): cv.string,
    }
)
SERVICE_GET_LOG_FILES_SCHEMA = vol.Schema({})
SERVICE_CLEANUP_LOG_FILES_SCHEMA = vol.Schema(
    {
        vol.Optional("keep", default="last_month"): vol.In(["last_week", "last_month", "last_quarter", "last_year"]),
    }
)

SERVICE_GET_COST_SERIES_SCHEMA = vol.Schema(
    {
        vol.Optional("start"): cv.string,
        vol.Optional("end"): cv.string,
    }
)

SERVICE_GET_GAS_SERIES_SCHEMA = vol.Schema(
    {
        vol.Optional("start"): cv.string,
        vol.Optional("end"): cv.string,
    }
)

SERVICE_GET_PREREQUISITES_SCHEMA = vol.Schema({})

SERVICE_SET_MIN_SOC_SCHEMA = vol.Schema({
    vol.Required("min_soc"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    vol.Optional("extra_safety_margin"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
})

SERVICE_LOAD_SUPPLIER_PROFILE_SCHEMA = vol.Schema({vol.Required("profile"): cv.string})
SERVICE_LOAD_TAX_PROFILE_SCHEMA = vol.Schema({vol.Required("profile"): cv.string, vol.Optional("slot"): cv.string, vol.Optional("switchover_date"): cv.string})
SERVICE_LOG_REASON_SCHEMA = vol.Schema(
    {
        vol.Required("reason"): cv.string,
        vol.Optional("action", default="user_override"): cv.string,
        vol.Optional("result", default="ok"): cv.string,
    }
)
SERVICE_GET_DECISIONS_SCHEMA = vol.Schema(
    {
        vol.Optional("index"): vol.All(
            vol.Coerce(int), vol.Range(min=0)
        )
    }
)
SERVICE_GET_TRAINING_DATA_SCHEMA = vol.Schema(
    {
        vol.Optional("days", default=4): vol.All(vol.Coerce(int), vol.Range(min=1, max=14)),
    }
)
SERVICE_RUN_CALIBRATION_SCHEMA = vol.Schema({})


def _coordinators(hass: HomeAssistant) -> list[GoodweTouCoordinator]:
    return [
        value
        for value in hass.data.get(DOMAIN, {}).values()
        if isinstance(value, GoodweTouCoordinator)
    ]


async def _async_register_frontend(hass: HomeAssistant) -> None:
    """Serve and auto-load the bundled Lovelace cards (once)."""
    store = hass.data.setdefault(DOMAIN, {})
    if store.get(_FRONTEND_KEY):
        return
    store[_FRONTEND_KEY] = True

    http = getattr(hass, "http", None)
    if http is None:
        _LOGGER.debug("HTTP component not available, skipping card registration")
        return

    try:
        version = _integration_version()
        www_dir = Path(__file__).parent / "www"
        await http.async_register_static_paths(
            [StaticPathConfig(_URL_PATH, str(www_dir), cache_headers=False)]
        )
        try:
            from homeassistant.components.http import HomeAssistantView
            class _InstellingenRedirect(HomeAssistantView):
                url = "/goodwe-tou/instellingen"
                name = "goodwe_tou:instellingen"
                requires_auth = False
                async def get(self, request):
                    from aiohttp import web
                    raise web.HTTPFound("/goodwe_tou/instellingen/configuration-settings.html")
            http.register_view(_InstellingenRedirect)
        except Exception:
            _LOGGER.debug("Could not register instellingen redirect")

        for name in ("goodwe-tou-texts.js", "goodwe-tou-i18n.js"):
            add_extra_js_url(hass, f"{_URL_PATH}/{name}?v={version}")
        for name in _CARD_FILES:
            add_extra_js_url(hass, f"{_URL_PATH}/{name}?v={version}")
    except Exception:
        _LOGGER.warning(
            "Could not register the GoodWe TOU Lovelace card", exc_info=True
        )


def _dashboard_texts(lang: str) -> dict[str, str]:
    nl = {
        "dashboard_title": "GoodWe TOU: optimaliseer kosten van je huisverbruik en je dynamisch stroomcontract",
        "tab_planning": "TOU-planning",
        "tab_diagnostics": "GoodWe TOU-diagnostiek",
        "tab_status": "TOU-status",
        "tab_settings": "Instellingen",
        "tab_weather": "Weer & radar",
        "heading_planning": "Laadplanning met day-ahead stroomprijzen",
        "savings": "Besparing met batterij",
        "costs": "Elektriciteitskosten",
        "planner": "Laadplanning",
        "log": "Logboek",
        "profile": "Verbruiksprofiel",
        "power": "GoodWe vermogen",
        "soc": "Batterij-SOC",
        "main_card": "GoodWe TOU: optimaliseer kosten van je huisverbruik en je dynamisch stroomcontract",
    }
    en = {
        "dashboard_title": "GoodWe TOU: optimise the cost of your home usage and your dynamic electricity contract",
        "tab_planning": "TOU planning",
        "tab_diagnostics": "GoodWe TOU diagnostics",
        "tab_status": "TOU status",
        "tab_settings": "Settings",
        "tab_weather": "Weather & radar",
        "heading_planning": "Charge planning using day-ahead electricity prices",
        "savings": "Battery savings",
        "costs": "Electricity costs",
        "planner": "Charge planning",
        "log": "Log",
        "profile": "Consumption profile",
        "power": "GoodWe power",
        "soc": "Battery SOC",
        "main_card": "GoodWe TOU: optimise the cost of your home usage and your dynamic electricity contract",
    }
    de = {
        "dashboard_title": "GoodWe TOU: Kosten für Hausverbrauch und dynamischen Stromvertrag optimieren",
        "tab_planning": "TOU-Planung",
        "tab_diagnostics": "GoodWe TOU-Diagnose",
        "tab_status": "TOU-Status",
        "tab_settings": "Einstellungen",
        "tab_weather": "Wetter & Radar",
        "heading_planning": "Ladeplanung mit Day-Ahead-Strompreisen",
        "savings": "Batterie-Ersparnis",
        "costs": "Stromkosten",
        "planner": "Ladeplanung",
        "log": "Protokoll",
        "profile": "Verbrauchsprofil",
        "power": "GoodWe Leistung",
        "soc": "Batterie-SOC",
        "main_card": "GoodWe TOU: Kosten für Hausverbrauch und dynamischen Stromvertrag optimieren",
    }
    code = str(lang or "").lower()
    if code.startswith("de"):
        return de
    if code.startswith("nl"):
        return nl
    return en


def _localize_dashboard_config(config: dict[str, Any], lang: str) -> dict[str, Any]:
    t = _dashboard_texts(lang)
    config = dict(config)
    # dashboard title
    config["title"] = t["dashboard_title"]
    views = config.get("views") or []
    # Map known view paths/titles.
    for v in views:
        if not isinstance(v, dict):
            continue
        path = str(v.get("path") or "")
        title = str(v.get("title") or "")
        if path == "tou" or title.lower() in {"tou planning:", "tou planning", "tou-planning"}:
            v["title"] = t["tab_planning"]
        elif path == "goodwe-tou-diagnostics" or "diagnostics" in title.lower():
            v["title"] = t["tab_diagnostics"]
        elif title.lower() in {"tou status", "tou-status"} or path == "status":
            v["title"] = t["tab_status"]
        elif path == "instellingen" or title.lower() == "instellingen":
            v["title"] = t["tab_settings"]
        elif path == "weer-radar":
            v["title"] = t["tab_weather"]

        def walk(x: Any) -> None:
            if isinstance(x, dict):
                # heading card
                if x.get("type") == "heading" and isinstance(x.get("heading"), str):
                    h = x["heading"]
                    if "planning" in h.lower() and ("day ahead" in h.lower() or "day-ahead" in h.lower() or "stroomprijzen" in h.lower()):
                        x["heading"] = t["heading_planning"]
                # card titles
                if isinstance(x.get("title"), str):
                    title = x["title"]
                    tt = str(x.get("type") or "")
                    if tt == "custom:goodwe-tou-savings-card":
                        x["title"] = t["savings"]
                    elif tt == "custom:goodwe-tou-cost-card":
                        x["title"] = t["costs"]
                    elif tt == "custom:goodwe-tou-planner-card":
                        x["title"] = t["planner"]
                    elif tt == "custom:goodwe-tou-log-card":
                        x["title"] = t["log"]
                    elif tt == "custom:goodwe-tou-profile-card":
                        x["title"] = t["profile"]
                    elif tt == "custom:goodwe-tou-power-card":
                        x["title"] = t["power"]
                    elif tt == "custom:goodwe-tou-card":
                        x["title"] = t["main_card"]
                    elif tt == "history-graph" and ("soc" in title.lower() or "batterij" in title.lower()):
                        x["title"] = t["soc"]
                    elif "planning using day ahead" in title.lower():
                        x["title"] = t["heading_planning"]
                for v2 in x.values():
                    walk(v2)
            elif isinstance(x, list):
                for v2 in x:
                    walk(v2)

        walk(v.get("sections", []))
        walk(v.get("cards", []))
    return config


async def _async_sync_dashboard(hass: HomeAssistant, coordinator: GoodweTouCoordinator) -> None:
    """Create/update the bundled GoodWe TOU dashboard from the packaged YAML."""
    dash_path = Path(__file__).parent.parent.parent / "dashboards" / "goodwe_tou.yaml"
    if not dash_path.exists():
        # fallback: common HA config location
        dash_path = Path(hass.config.path("dashboards/goodwe_tou.yaml"))
    if not dash_path.exists():
        return
    def _read_dashboard() -> Any:
        import yaml
        return yaml.safe_load(dash_path.read_text(encoding="utf-8")) or {}

    config = await hass.async_add_executor_job(_read_dashboard)
    config = json.loads(json.dumps(config))
    if "views" not in config:
        return
    config = _localize_dashboard_config(config, coordinator.language)
    lovelace = hass.data.get("lovelace")
    if lovelace is None:
        return
    dashboards = lovelace.get("dashboards")
    if dashboards is None:
        return
    if not getattr(dashboards, "loaded", True):
        await dashboards.async_load()
    existing = next((it for it in dashboards.async_items() if it.get("url_path") == "goodwe-tou"), None)
    title = str(config.get("title") or "GoodWe TOU")
    if not existing:
        await dashboards.async_create_item({
            "title": title,
            "url_path": "goodwe-tou",
            "icon": "mdi:battery-clock",
            "require_admin": False,
            "show_in_sidebar": True,
            "mode": "storage",
        })
        # Save dashboard config only on first creation (do not overwrite user customizations).
        for key, val in (hass.data.get("lovelace") or {}).items():
            if not isinstance(key, str):
                continue
            if getattr(val, "url_path", None) == "goodwe-tou" and hasattr(val, "async_save"):
                await val.async_save(config)
                return
        dash_store = Store(hass, 1, "lovelace.goodwe-tou")
        data = await dash_store.async_load() or {}
        data["config"] = config
        await dash_store.async_save(data)


def _recheck_minutes(entry: ConfigEntry) -> list[int]:
    """The minutes past the hour on which to re-check the plan.

    The interval is configurable but has to divide an hour so the schedule stays
    aligned with the quarter-hourly prices.

    The re-check fires one minute *before* every quarter-hour boundary. The
    GoodWe only switches a Time-of-Use window on about a minute after its
    configured start, and a plan computed exactly on the boundary drops the slot
    that has just begun; that made the discharge window slide a quarter hour
    later on every re-check until it disappeared. Planning at, say, ``07:59``
    keeps the ``08:00`` slot in the future, so the window starts where it should.
    """
    interval = int(entry.options.get(CONF_RECHECK_MINUTES, DEFAULT_RECHECK_MINUTES))
    if interval <= 0 or 60 % interval:
        interval = DEFAULT_RECHECK_MINUTES
    return sorted((minute - 1) % 60 for minute in range(0, 60, interval))


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Goodwe Time-Of-Use optimiser from a config entry."""
    client = GoodweUdpClient(
        host=entry.data[CONF_HOST],
        port=entry.data.get(CONF_PORT, DEFAULT_PORT),
        comm_addr=entry.data.get(CONF_COMM_ADDR, DEFAULT_COMM_ADDR),
        timeout=DEFAULT_TIMEOUT,
        retries=DEFAULT_RETRIES,
    )
    coordinator = GoodweTouCoordinator(hass, entry, client)
    coordinator.integration_version = await hass.async_add_executor_job(
        _integration_version
    )
    await coordinator.async_load_tax_profiles()

    await coordinator.async_load_activity()
    await coordinator.async_load_plan()
    await coordinator.async_load_retries()
    await coordinator.async_load_profile()
    await coordinator.async_load_trust()
    await coordinator.async_load_training()
    try:
        coordinator._record_training_snapshot("startup")
    except Exception:  # pragma: no cover
        _LOGGER.debug("Initial training snapshot failed", exc_info=True)
    await coordinator.async_load_calibration()
    await coordinator.async_config_entry_first_refresh()
    coordinator.seed_plan_from_inverter()

    # The Tibber price sensor has its own 15-minute coordinator so the price card
    # keeps working when the inverter is unreachable, and so the cloud is not hit
    # on every poll. It is created when the user asked for the price sensor *or*
    # chose Tibber as the planner's price source; the first fetch never fails
    # setup (a missing Tibber just leaves it empty).
    price_source = entry.options.get(
        CONF_PRICE_SOURCE,
        entry.data.get(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE),
    )
    if (
        entry.options.get(CONF_TIBBER_PRICES, DEFAULT_TIBBER_PRICES)
        and price_source != PRICE_SOURCE_JEROEN
    ) or price_source == PRICE_SOURCE_TIBBER:
        coordinator.price_coordinator = TibberPriceCoordinator(
            hass,
            home=str(entry.options.get(CONF_TIBBER_HOME, DEFAULT_TIBBER_HOME) or ""),
        )
    if price_source == PRICE_SOURCE_JEROEN:
        coordinator.jeroen_price_coordinator = JeroenPriceCoordinator(
            hass,
            api_key_file=str(
                coordinator._option(
                    CONF_JEROEN_API_KEY_FILE, DEFAULT_JEROEN_API_KEY_FILE
                )
                or DEFAULT_JEROEN_API_KEY_FILE
            ),
            fallback_tax=float(
                coordinator._option(
                    CONF_ENERGY_TAX_THIS_YEAR_PER_KWH,
                    DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH,
                )
                or 0.0
            ),
            fallback_vat=float(
                coordinator._option(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT)
                or DEFAULT_VAT_PERCENT
            )
            / 100.0,
        )
        await coordinator.jeroen_price_coordinator.async_load_cache()
        try:
            await coordinator.jeroen_price_coordinator.async_refresh()
        except Exception:  # pragma: no cover - never let prices block setup
            _LOGGER.warning("Could not fetch the Jeroen.nl prices", exc_info=True)

    # The GoodWe blocks all export when its Feed Power limit is 0, which silently
    # stops the discharge windows. Push the configured limit on every start and
    # options change, but never let a failure keep the integration from loading.
    try:
        await coordinator.async_apply_export_limit()
    except Exception:
        _LOGGER.warning("Could not set the grid export limit", exc_info=True)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    async def _run_price_update() -> None:
        try:
            coordinator._record_training_snapshot("price_update")
        except Exception:  # pragma: no cover
            _LOGGER.debug("Training snapshot on price update failed", exc_info=True)
        try:
            await coordinator.async_check_price_update()
        except Exception as err:  # pragma: no cover - never let a price update break setup
            coordinator.record_auto_replan_error(err)
            _LOGGER.warning("Price-update recalculation failed", exc_info=True)
        else:
            coordinator.clear_auto_replan_error()

    if coordinator.price_coordinator is not None:
        try:
            await coordinator.price_coordinator.async_refresh()
        except Exception:  # pragma: no cover - never let prices block setup
            _LOGGER.warning("Could not fetch the Tibber prices", exc_info=True)

        def _on_price_update() -> None:
            hass.async_create_task(_run_price_update())

        entry.async_on_unload(coordinator.price_coordinator.async_add_listener(_on_price_update))

    if coordinator.jeroen_price_coordinator is not None:
        def _on_jeroen_price_update() -> None:
            hass.async_create_task(_run_price_update())

        entry.async_on_unload(
            coordinator.jeroen_price_coordinator.async_add_listener(
                _on_jeroen_price_update
            )
        )

    price_entity = str(
        entry.options.get(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY) or ""
    )
    if price_entity:
        def _on_price_entity_change(_event: Any) -> None:
            # Price entities often become available during HA startup; do not
            # make the startup wrapper wait for the full replan. The state
            # change callback can arrive from a worker thread, so hop back to
            # the event loop before creating the task.
            hass.loop.call_soon_threadsafe(
                lambda: hass.async_create_task(_run_price_update())
            )

        entry.async_on_unload(
            async_track_state_change_event(
                hass, [price_entity], _on_price_entity_change
            )
        )

    await _async_register_frontend(hass)
    try:
        await _async_sync_dashboard(hass, coordinator)
    except Exception:
        _LOGGER.warning("Could not sync GoodWe TOU dashboard", exc_info=True)
    _async_register_services(hass)

    async def _startup_background_refresh() -> None:
        """Refresh heavy recorder-derived data after startup, off the UI path."""
        try:
            await coordinator.async_refresh_profile()
        except Exception:  # pragma: no cover - profile refresh is best effort
            _LOGGER.debug("Startup profile refresh failed", exc_info=True)
        try:
            await coordinator.async_refresh_trust()
        except Exception:  # pragma: no cover - forecasts are best effort
            _LOGGER.debug("Startup forecast trust refresh failed", exc_info=True)

    async def _startup_replan() -> None:
        """Recalculate after HA has started and the needed inputs are loaded."""
        try:
            try:
                await coordinator._capture_weather_forecast(
                    dt.datetime.now(dt.UTC).astimezone()
                )
            except Exception:  # pragma: no cover - weather is best effort
                _LOGGER.debug("Startup weather forecast refresh failed", exc_info=True)
            def _price_ready() -> bool:
                try:
                    return bool(coordinator._price_slots_for({}))
                except Exception:
                    return False

            price_ready = _price_ready()
            if not price_ready:
                # Short bounded check only; the stored plan is already usable and
                # price updates trigger a background replan once they arrive.
                for attempt in range(3):
                    try:
                        await coordinator._async_refresh_tibber_prices()
                        if _price_ready():
                            price_ready = True
                            break
                    except Exception:
                        pass
                    if attempt < 2:
                        await asyncio.sleep(1)
            if price_ready or not coordinator._plan:
                try:
                    await coordinator.async_auto_replan()
                except Exception as err:  # pragma: no cover - never let startup planning block setup
                    coordinator.record_auto_replan_error(err)
                    _LOGGER.warning("Automatic re-planning on startup failed", exc_info=True)
                else:
                    coordinator.clear_auto_replan_error()
            else:
                _LOGGER.debug(
                    "Startup plan kept until price data is available"
                )
        finally:
            coordinator.set_startup_initializing(False)

    if getattr(hass, "state", None) == CoreState.running:
        hass.async_create_task(_startup_replan())
    else:
        def _on_homeassistant_started(_event: object) -> None:
            hass.loop.call_soon_threadsafe(
                lambda: hass.async_create_task(_startup_replan())
            )

        entry.async_on_unload(
            hass.bus.async_listen_once(
                EVENT_HOMEASSISTANT_STARTED, _on_homeassistant_started
            )
        )

    async def _auto_replan(_now: object) -> None:
        """Quarter-hour re-check: keep the plan on the minimum-cost line."""
        try:
            await coordinator.async_auto_replan()
        except Exception as err:  # pragma: no cover - never let the scheduler die
            coordinator.record_auto_replan_error(err)
            _LOGGER.warning("Automatic re-planning failed", exc_info=True)
        else:
            coordinator.clear_auto_replan_error()

    entry.async_on_unload(
        async_track_time_change(
            hass, _auto_replan, minute=_recheck_minutes(entry), second=0
        )
    )

    async def _swap_to_tomorrow(_now: object) -> None:
        """Write tomorrow's plan one minute before the day changes."""
        try:
            await coordinator.async_swap_to_tomorrow()
        except Exception:  # pragma: no cover - never let the scheduler die
            _LOGGER.warning("The 23:59 plan swap failed", exc_info=True)

    entry.async_on_unload(
        async_track_time_change(
            hass, _swap_to_tomorrow, hour=23, minute=59, second=0
        )
    )

    async def _rotate_plans(_now: object) -> None:
        """Refresh the profile, select matching days and rotate the plan at midnight."""
        try:
            await coordinator.async_refresh_profile()
        except Exception:  # pragma: no cover - never let the scheduler die
            _LOGGER.warning("The midnight profile refresh failed", exc_info=True)
        try:
            await coordinator._capture_weather_forecast(
                dt.datetime.now(dt.UTC).astimezone()
            )
        except Exception:  # pragma: no cover - weather is best effort
            _LOGGER.debug("The midnight weather forecast refresh failed", exc_info=True)
        try:
            await coordinator.async_rotate_plans()
            await coordinator.async_auto_replan()
        except Exception as err:  # pragma: no cover - never let the scheduler die
            coordinator.record_auto_replan_error(err)
            _LOGGER.warning("The midnight plan rotation failed", exc_info=True)
        else:
            coordinator.clear_auto_replan_error()

    entry.async_on_unload(
        async_track_time_change(hass, _rotate_plans, hour=0, minute=0, second=10)
    )

    async def _refresh_trust(_now: object) -> None:
        """Score yesterday's forecasts once a day."""
        try:
            await coordinator.async_refresh_trust()
        except Exception:  # pragma: no cover - never let the scheduler die
            _LOGGER.warning("Could not refresh the forecast trust", exc_info=True)

    entry.async_on_unload(
        async_track_time_change(hass, _refresh_trust, hour=1, minute=5, second=0)
    )

    async def _run_calibration(_now: object) -> None:
        """One-time charge/discharge power test, only when it was asked for."""
        if coordinator.calibration_source == "measured" or coordinator.write_blocked:
            return
        try:
            await coordinator.async_run_charge_calibration()
        except Exception:  # pragma: no cover - a failed test must not break HA
            _LOGGER.warning("The charge control test failed", exc_info=True)

    if coordinator.calibration_mode == CALIBRATION_MODE_NOW:
        hass.async_create_task(_run_calibration(None))
    elif coordinator.calibration_mode == CALIBRATION_MODE_WINDOW:
        window = parse_window(
            str(coordinator._option(CONF_CALIBRATION_WINDOW, DEFAULT_CALIBRATION_WINDOW))
        )
        if window is not None:
            start, end = window

            async def _run_in_window(now: dt.datetime) -> None:
                moment = now.astimezone().time()
                if start <= moment <= end:
                    await _run_calibration(now)

            entry.async_on_unload(
                async_track_time_change(
                    hass,
                    _run_in_window,
                    hour=start.hour,
                    minute=start.minute,
                    second=0,
                )
            )

    if coordinator._plan:
        # The stored plan is already available to the card; do not keep the
        # "Initialiseren..." toast while background refreshes finish.
        coordinator.set_startup_initializing(False)

    # Heavy recorders (profile + forecast trust) refresh in the background once
    # per setup; the stored profile/trust data is used by the planner meanwhile.
    hass.async_create_task(_startup_background_refresh())

    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    coordinator = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if coordinator is not None:
        coordinator.async_cancel_pending_writes()
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        for prices in (
            getattr(coordinator, "price_coordinator", None),
            getattr(coordinator, "jeroen_price_coordinator", None),
        ):
            if prices is not None:
                await prices.async_shutdown()
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the entry when its options change."""
    await hass.config_entries.async_reload(entry.entry_id)


def _async_register_services(hass: HomeAssistant) -> None:
    if not hass.services.has_service(DOMAIN, SERVICE_SET_CHEAPEST_HOURS):

        async def _handle_set_cheapest_hours(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            for coordinator in coordinators:
                await coordinator.async_set_cheapest_hours(call.data)

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_CHEAPEST_HOURS,
            _handle_set_cheapest_hours,
            schema=SERVICE_SET_CHEAPEST_HOURS_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_CALCULATE_CHEAPEST_HOURS):

        async def _handle_calculate_cheapest_hours(
            call: ServiceCall,
        ) -> dict[str, object]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            coordinator = coordinators[0]
            plan = await coordinator.async_calculate_cheapest_hours(call.data)
            tomorrow = plan.tomorrow
            return {
                "windows": [window_to_dict(window) for window in plan.windows],
                "reasons": plan.reason_texts(),
                "summary": plan.summary,
                "notes": list(plan.notes),
                "tomorrow": {
                    "windows": [
                        window_to_dict(window)
                        for window in (tomorrow.windows if tomorrow else [])
                    ],
                    "reasons": tomorrow.reason_texts() if tomorrow else [],
                    "summary": tomorrow.summary if tomorrow else "",
                    "notes": list(tomorrow.notes) if tomorrow else [],
                },
                "soc_used": plan.soc_used,
                "soc_raw": plan.soc_raw,
                "cell_soc_cap": plan.cell_soc_cap,
                "cell_soc_reason": plan.cell_soc_reason,
                "cell_balance_active": bool(plan.cell_balance_active),
                "high_price_force_charge": bool(plan.high_price_force_charge),
                "min_soc": float(plan.min_soc_used if plan.min_soc_used is not None else 20.0),
                "profile": coordinator.planner_profile_payload(call.data),
            }

        hass.services.async_register(
            DOMAIN,
            SERVICE_CALCULATE_CHEAPEST_HOURS,
            _handle_calculate_cheapest_hours,
            schema=SERVICE_SET_CHEAPEST_HOURS_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_WINDOWS):

        async def _handle_set_windows(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            for coordinator in coordinators:
                await coordinator.async_set_windows(
                    call.data["windows"],
                    reason=call.data.get("reason"),
                    update_plan=bool(call.data.get("update_plan", True)),
                )

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_WINDOWS,
            _handle_set_windows,
            schema=SERVICE_SET_WINDOWS_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_SLOT_SCHEDULE):

        async def _handle_set_slot_schedule(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            for coordinator in coordinators:
                await coordinator.async_set_slot_schedule(list(call.data.get("slots", [])))

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_SLOT_SCHEDULE,
            _handle_set_slot_schedule,
            schema=SERVICE_SET_SLOT_SCHEDULE_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_STAGE_TOMORROW):

        async def _handle_stage_tomorrow(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            for coordinator in coordinators:
                await coordinator.async_stage_tomorrow(
                    call.data["windows"], reason=call.data.get("reason")
                )

        hass.services.async_register(
            DOMAIN,
            SERVICE_STAGE_TOMORROW,
            _handle_stage_tomorrow,
            schema=SERVICE_SET_WINDOWS_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_FORECAST_SOC):

        async def _handle_forecast_soc(
            call: ServiceCall,
        ) -> dict[str, list[dict]]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            coordinator = coordinators[0]
            points = await coordinator.async_forecast_soc(call.data)
            return {
                "points": [
                    {"time": moment.isoformat(), "soc": round(value, 1)}
                    for moment, value in points
                ],
                "profile": coordinator.planner_profile_payload(call.data),
            }

        hass.services.async_register(
            DOMAIN,
            SERVICE_FORECAST_SOC,
            _handle_forecast_soc,
            schema=SERVICE_FORECAST_SOC_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_PLANNER_OUTLOOK):

        async def _handle_planner_outlook(
            call: ServiceCall,
        ) -> dict[str, object]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_planner_outlook(call.data)

        hass.services.async_register(
            DOMAIN,
            SERVICE_PLANNER_OUTLOOK,
            _handle_planner_outlook,
            schema=SERVICE_FORECAST_SOC_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_RUN_CALIBRATION):

        async def _handle_run_calibration(call: ServiceCall) -> dict[str, object]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_run_charge_calibration()

        hass.services.async_register(
            DOMAIN,
            SERVICE_RUN_CALIBRATION,
            _handle_run_calibration,
            schema=SERVICE_RUN_CALIBRATION_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_ACTIVITY):

        async def _handle_get_activity(
            call: ServiceCall,
        ) -> dict[str, list[dict]]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            entries = coordinators[0].activity(
                window=call.data.get("window"),
                result=call.data.get("result"),
                limit=call.data.get("limit"),
                day=call.data.get("day"),
                start=call.data.get("start"),
                end=call.data.get("end"),
            )
            return {"entries": entries, "count": len(entries)}

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_ACTIVITY,
            _handle_get_activity,
            schema=SERVICE_GET_ACTIVITY_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )


    if not hass.services.has_service(DOMAIN, SERVICE_GET_PROFILE):

        async def _handle_get_profile(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return coordinators[0].profile_summary()

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_PROFILE,
            _handle_get_profile,
            schema=SERVICE_GET_PROFILE_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_INVOICE):

        async def _handle_get_invoice(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_get_invoice(call.data.get("month"))

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_INVOICE,
            _handle_get_invoice,
            schema=SERVICE_GET_INVOICE_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_COST_SERIES):

        async def _handle_get_cost_series(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_get_cost_series(call.data.get("start"), call.data.get("end"))

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_COST_SERIES,
            _handle_get_cost_series,
            schema=SERVICE_GET_COST_SERIES_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_GAS_SERIES):

        async def _handle_get_gas_series(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_get_gas_series(call.data.get("start"), call.data.get("end"))

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_GAS_SERIES,
            _handle_get_gas_series,
            schema=SERVICE_GET_GAS_SERIES_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_PLAN_HISTORY):

        async def _handle_get_plan_history(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_get_plan_history(call.data.get("month"))

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_PLAN_HISTORY,
            _handle_get_plan_history,
            schema=SERVICE_GET_PLAN_HISTORY_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_PREREQUISITES):

        async def _handle_get_prerequisites(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await coordinators[0].async_get_prerequisites()

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_PREREQUISITES,
            _handle_get_prerequisites,
            schema=SERVICE_GET_PREREQUISITES_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_MIN_SOC):

        async def _handle_set_min_soc(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            coord = coordinators[0]
            min_soc = int(call.data["min_soc"])
            new_options = {**coord.config_entry.options, CONF_MIN_SOC: min_soc}
            if "extra_safety_margin" in call.data:
                base = max(20, min_soc)
                extra = max(0, min(int(call.data["extra_safety_margin"]), max(0, 100 - base)))
                new_options[CONF_EXTRA_SAFETY_MARGIN] = extra
            hass.config_entries.async_update_entry(coord.config_entry, options=new_options)
            coord._publish(coord.data)

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_MIN_SOC,
            _handle_set_min_soc,
            schema=SERVICE_SET_MIN_SOC_SCHEMA,
        )

    async def _load_profile(kind: str, profile: str, slot: str = '') -> dict[str, Any]:
        import yaml
        from pathlib import Path
        name = Path(profile).name
        if not name.endswith(('.yaml', '.yml')):
            name += '.yaml'
        # search locations
        candidates = []
        for base in [Path(hass.config.path('goodwe_tou_tariffs')), Path(hass.config.path('www/goodwe_tou_tariffs'))]:
            candidates.append(base / kind / name)
            candidates.append(base / name)
        path = next((p for p in candidates if p.is_file()), None)
        error_lang = resolve_language(hass.config.language)
        if path is None:
            raise HomeAssistantError(
                translate(error_lang, "error.profile_not_found", name=name, kind=kind)
            )
        data = yaml.safe_load(path.read_text(encoding='utf-8')) or {}
        if not isinstance(data, dict):
            raise HomeAssistantError(
                translate(error_lang, "error.profile_not_mapping")
            )
        # allow nested 'values'
        if isinstance(data.get('values'), dict):
            data = {**data['values']}
        tax_keys = {'energy_tax_this_year_per_kwh','energy_tax_next_year_per_kwh','vat_percent','net_exporter','zonneplan_method','saldering_end_date','pricing_switchover_date','post_saldering_export_adjustment_per_kwh','vermindering_eb_per_day_eur','tax_profile_this_year','tax_profile_next_year'}
        supplier_keys = {'supplier_name','import_fee_per_kwh','export_fee_per_kwh','sell_fee_per_kwh','network_monthly_eur','supplier_monthly_eur','import_fee_next_year_per_kwh','export_fee_next_year_per_kwh','sell_fee_next_year_per_kwh','network_monthly_next_year_eur','supplier_monthly_next_year_eur','systembeheer_per_day_eur','vaste_levering_per_month_eur'}
        allowed = tax_keys if kind == 'taxes' else supplier_keys
        updates = {k:v for k,v in data.items() if k in allowed}
        # Map a generic tax profile to this/next year slots.
        slot = str(slot or data.get('slot') or '').lower().strip()
        if kind == 'taxes' and slot in ('next', 'next_year', 'volgend'):
            mapped = {}
            for k,v in updates.items():
                if k == 'energy_tax_this_year_per_kwh':
                    mapped['energy_tax_next_year_per_kwh'] = v
                elif k == 'tax_profile_this_year':
                    mapped['tax_profile_next_year'] = v
                else:
                    mapped[k] = v
            # also support plain energy_tax_per_kwh
            if 'energy_tax_per_kwh' in data and 'energy_tax_next_year_per_kwh' not in mapped:
                mapped['energy_tax_next_year_per_kwh'] = data['energy_tax_per_kwh']
            updates = mapped
        if kind == 'taxes':
            if slot in ('next','next_year','volgend'):
                updates.setdefault('tax_profile_next_year', Path(name).stem)
            else:
                updates.setdefault('tax_profile_this_year', Path(name).stem)
            # allow profile to carry switchover date
            if 'pricing_switchover_date' in data:
                updates['pricing_switchover_date'] = data['pricing_switchover_date']
        if not updates:
            raise HomeAssistantError(
                translate(error_lang, "error.profile_no_keys", name=path.name)
            )
        coordinators = _coordinators(hass)
        if not coordinators:
            raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
        for coordinator in coordinators:
            options = dict(coordinator.config_entry.options)
            options.update(updates)
            hass.config_entries.async_update_entry(coordinator.config_entry, options=options)
            try:
                coordinator.async_update_listeners()
            except Exception:
                pass
        return {"loaded": str(path.name), "kind": kind, "slot": slot or "current", "keys": sorted(updates.keys()), "updates": updates}

    if not hass.services.has_service(DOMAIN, SERVICE_LOAD_SUPPLIER_PROFILE):
        async def _handle_load_supplier(call: ServiceCall) -> dict[str, Any]:
            return await _load_profile('supplier', call.data['profile'], '')
        hass.services.async_register(DOMAIN, SERVICE_LOAD_SUPPLIER_PROFILE, _handle_load_supplier, schema=SERVICE_LOAD_SUPPLIER_PROFILE_SCHEMA, supports_response=SupportsResponse.ONLY)

    if not hass.services.has_service(DOMAIN, SERVICE_LOAD_TAX_PROFILE):
        async def _handle_load_tax(call: ServiceCall) -> dict[str, Any]:
            data = dict(call.data)
            result = await _load_profile('taxes', data['profile'])
            # if slot/switchover passed explicitly, apply
            from pathlib import Path as _Path
            coordinators = _coordinators(hass)
            if coordinators:
                coord = coordinators[0]
                options = dict(coord.config_entry.options)
                changed = False
                if data.get('slot') in ('next','next_year','volgend'):
                    options['tax_profile_next_year'] = _Path(data['profile']).stem
                    changed = True
                elif data.get('slot') in ('current','this_year','dit', None, ''):
                    options['tax_profile_this_year'] = _Path(data['profile']).stem
                    changed = True
                if data.get('switchover_date'):
                    options['pricing_switchover_date'] = str(data['switchover_date'])
                    changed = True
                coord.invalidate_tax_profile_cache()
                await coord.async_load_tax_profiles()
                if changed:
                    hass.config_entries.async_update_entry(coord.entry, options=options)
                    try: coord.async_update_listeners()
                    except Exception: pass
                    result['options_saved'] = True
            return result
        hass.services.async_register(DOMAIN, SERVICE_LOAD_TAX_PROFILE, _handle_load_tax, schema=SERVICE_LOAD_TAX_PROFILE_SCHEMA, supports_response=SupportsResponse.ONLY)


    if not hass.services.has_service(DOMAIN, SERVICE_LOG_REASON):

        async def _handle_log_reason(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            for coordinator in coordinators:
                coordinator.log_user_reason(
                    call.data["reason"],
                    action=call.data.get("action", "user_override"),
                    result=call.data.get("result", "ok"),
                )

        hass.services.async_register(
            DOMAIN,
            SERVICE_LOG_REASON,
            _handle_log_reason,
            schema=SERVICE_LOG_REASON_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_DECISIONS):

        async def _handle_get_decisions(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            snapshots = coordinators[0].decisions(call.data.get("index"))
            return {"entries": snapshots}

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_DECISIONS,
            _handle_get_decisions,
            schema=SERVICE_GET_DECISIONS_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_LOG_FILES):

        async def _handle_get_log_files(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await hass.async_add_executor_job(coordinators[0].log_files_summary)

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_LOG_FILES,
            _handle_get_log_files,
            schema=SERVICE_GET_LOG_FILES_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_CLEANUP_LOG_FILES):

        async def _handle_cleanup_log_files(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            return await hass.async_add_executor_job(coordinators[0].cleanup_activity_logs, call.data.get("keep", "last_month"))

        hass.services.async_register(
            DOMAIN,
            SERVICE_CLEANUP_LOG_FILES,
            _handle_cleanup_log_files,
            schema=SERVICE_CLEANUP_LOG_FILES_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_GET_TRAINING_DATA):

        async def _handle_get_training_data(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            days = int(call.data.get("days", 4))
            return {"entries": coordinators[0].training_data(days=days)}

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_TRAINING_DATA,
            _handle_get_training_data,
            schema=SERVICE_GET_TRAINING_DATA_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_REFRESH_PROFILE):

        async def _handle_refresh_profile(call: ServiceCall) -> dict[str, Any]:
            coordinators = _coordinators(hass)
            if not coordinators:
                raise HomeAssistantError(translate(resolve_language(hass.config.language), "error.no_entry"))
            profile = await coordinators[0].async_refresh_profile()
            return profile or {}

        hass.services.async_register(
            DOMAIN,
            SERVICE_REFRESH_PROFILE,
            _handle_refresh_profile,
            schema=SERVICE_GET_PROFILE_SCHEMA,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_APPLY_SETTINGS):

        async def _handle_apply_settings(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            await coordinators[0].async_apply_settings(call.data)

        hass.services.async_register(
            DOMAIN,
            SERVICE_APPLY_SETTINGS,
            _handle_apply_settings,
            schema=SERVICE_SETTINGS_SCHEMA,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_REVERT_SETTINGS):

        async def _handle_revert_settings(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            await coordinators[0].async_revert_settings()

        hass.services.async_register(
            DOMAIN,
            SERVICE_REVERT_SETTINGS,
            _handle_revert_settings,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_CYCLE_PLANNER_MANUAL_MODE):

        async def _handle_cycle_planner_manual_mode(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            await coordinators[0].async_cycle_planner_manual_mode()

        hass.services.async_register(
            DOMAIN,
            SERVICE_CYCLE_PLANNER_MANUAL_MODE,
            _handle_cycle_planner_manual_mode,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_PLANNER_MANUAL_MODE):

        async def _handle_set_planner_manual_mode(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            await coordinators[0].async_set_planner_manual_mode(
                str(call.data.get("mode") or "auto")
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_PLANNER_MANUAL_MODE,
            _handle_set_planner_manual_mode,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_CLEAR_PLAN_SCHEMES):

        async def _handle_clear_plan_schemes(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            await coordinators[0].async_clear_plan_schemes(
                today=bool(call.data.get("today")),
                tomorrow=bool(call.data.get("tomorrow")),
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_CLEAR_PLAN_SCHEMES,
            _handle_clear_plan_schemes,
            schema=vol.Schema(
                {vol.Optional("today", default=False): cv.boolean, vol.Optional("tomorrow", default=False): cv.boolean}
            ),
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SET_CELL_DEMO):
        async def _handle_set_cell_demo(call: ServiceCall) -> None:
            coordinators = _coordinators(hass)
            if not coordinators:
                _LOGGER.warning("No Goodwe Time-Of-Use optimiser entry is loaded")
                return
            await coordinators[0].async_set_demo_cell_balance(
                bool(call.data.get("enabled", True)),
                start_time=str(call.data.get("start_time") or "") or None,
            )

        hass.services.async_register(
            DOMAIN,
            SERVICE_SET_CELL_DEMO,
            _handle_set_cell_demo,
            schema=vol.Schema(
                {
                    vol.Optional("enabled", default=True): cv.boolean,
                    vol.Optional("start_time"): cv.string,
                }
            ),
        )
