"""Config and options flow for the Goodwe Time-Of-Use optimiser integration."""

from __future__ import annotations

from typing import Any

import logging

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    BATTERY_CHEMISTRIES,
    BATTERY_COUPLED_SHARED,
    BATTERY_COUPLINGS,
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_CHARGE_KW,
    CONF_BATTERY_CHEMISTRY,
    CONF_BATTERY_COST_PER_KWH,
    CONF_BATTERY_COUNT,
    CONF_BATTERY_COUPLED,
    CONF_BATTERY_DISCHARGE_KW,
    CONF_BATTERY_PHASES,
    CONF_CALIBRATION_CAP_PERCENT,
    CONF_CALIBRATION_MODE,
    CONF_CALIBRATION_POWER_ENTITY,
    CONF_CALIBRATION_WINDOW,
    CONF_CAPACITY_KWH,
    CONF_CHARGE_KW,
    CONF_CHARGE_WINDOWS,
    CONF_COMM_ADDR,
    CONF_DISCHARGE_KW,
    CONF_DISCHARGE_WINDOWS,
    CONF_EXPORT_HOURS,
    CONF_EXPORT_LIMIT,
    CONF_EXPORT_MIN_SPREAD,
    CONF_FIXED_PRICE,
    CONF_HIGH_PRICE_THRESHOLD,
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
    CONF_MIN_CELL_VOLTAGE,
    CONF_END_TIME_INCLUSIVE_FIX,
    CONF_EXTRA_SAFETY_MARGIN,
    CONF_MIN_SOC,
    CONF_PORT,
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
    CONF_P1_POWER_ENTITY,
    CONF_PROFILE_LOAD_ENTITY,
    CONF_PROFILE_TEMP_ENTITY,
    CONF_PROFILE_TEMP_FALLBACK,
    CONF_RECHECK_MINUTES,
    CONF_RTE,
    CONF_SCAN_INTERVAL,
    CONF_SOC_ENTITY,
    CONF_STANDBY_KW,
    CONF_TARGET_SOC,
    CONF_TIBBER_HOME,
    CONF_TIBBER_PRICES,
    CONF_JEROEN_API_KEY_FILE,
    CONF_SUPPLIER_NAME,
    CONF_TARIFF_PROFILE_FILE,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_POWER,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DEFAULT_BATTERY_CHARGE_KW,
    DEFAULT_BATTERY_CHEMISTRY,
    DEFAULT_BATTERY_COST_PER_KWH,
    DEFAULT_BATTERY_COUNT,
    DEFAULT_BATTERY_COUPLED,
    DEFAULT_BATTERY_DISCHARGE_KW,
    DEFAULT_BATTERY_PHASES,
    DEFAULT_CALIBRATION_CAP_PERCENT,
    DEFAULT_CALIBRATION_MODE,
    DEFAULT_CALIBRATION_POWER_ENTITY,
    DEFAULT_CALIBRATION_WINDOW,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_CHARGE_KW,
    DEFAULT_CHARGE_WINDOWS,
    DEFAULT_COMM_ADDR,
    DEFAULT_DISCHARGE_KW,
    DEFAULT_DISCHARGE_WINDOWS,
    DEFAULT_EXPORT_HOURS,
    DEFAULT_EXPORT_LIMIT,
    DEFAULT_EXPORT_MIN_SPREAD,
    CONF_GAS_ENTITY,
    CONF_GAS_PRICE_PER_M3,
    CONF_GAS_CALORIFIC_KWH_PER_M3,
    CONF_WATER_ENTITY,
    CONF_COMFORT_TEMP_C,
    CONF_HEATING_TEMP_OFFSET_C,
    CONF_HEATING_MIN_DAYS,
    DEFAULT_GAS_ENTITY,
    DEFAULT_GAS_PRICE_PER_M3,
    DEFAULT_GAS_CALORIFIC_KWH_PER_M3,
    DEFAULT_WATER_ENTITY,
    DEFAULT_COMFORT_TEMP_C,
    DEFAULT_HEATING_TEMP_OFFSET_C,
    DEFAULT_HEATING_MIN_DAYS,
    DEFAULT_FIXED_PRICE,
    DEFAULT_HIGH_PRICE_THRESHOLD,
    DEFAULT_GRID_LIMIT_KW,
    DEFAULT_HOST,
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
    DEFAULT_MIN_CELL_VOLTAGE,
    DEFAULT_END_TIME_INCLUSIVE_FIX,
    DEFAULT_EXTRA_SAFETY_MARGIN,
    DEFAULT_MIN_SOC,
    DEFAULT_PORT,
    DEFAULT_POWER_KW,
    DEFAULT_PRICE_ENTITY,
    DEFAULT_EXPORT_PRICE_ENTITY,
    DEFAULT_IMPORT_FEE_PER_KWH,
    DEFAULT_EXPORT_FEE_PER_KWH,
    DEFAULT_SELL_FEE_PER_KWH,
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
    DEFAULT_PRICE_SOURCE,
    DEFAULT_PV_ENTITY,
    DEFAULT_PV_FACTOR,
    DEFAULT_PV_POWER_ENTITY,
    DEFAULT_PROFILE_DAYS,
    DEFAULT_PROFILE_ENABLED,
    DEFAULT_PROFILE_GRID_ENTITY,
    DEFAULT_PROFILE_GRID_INVERT,
    DEFAULT_P1_POWER_ENTITY,
    DEFAULT_PROFILE_LOAD_ENTITY,
    DEFAULT_PROFILE_TEMP_ENTITY,
    DEFAULT_PROFILE_TEMP_FALLBACK,
    DEFAULT_RECHECK_MINUTES,
    DEFAULT_RTE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_ENTITY,
    DEFAULT_STANDBY_KW,
    DEFAULT_TARGET_SOC,
    DEFAULT_TIBBER_HOME,
    DEFAULT_SUPPLIER_NAME,
    DEFAULT_TARIFF_PROFILE_FILE,
    DEFAULT_TIBBER_PRICES,
    DEFAULT_JEROEN_API_KEY_FILE,
    DEFAULT_TIMEOUT,
    DEFAULT_WEATHER_ENTITY,
    DEFAULT_WINDOW_POWER,
    CALIBRATION_MODES,
    DOMAIN,
    LANGUAGE_DE,
    LANGUAGE_EN,
    LANGUAGE_NL,
    MAX_PROFILE_DAYS,
    MIN_PROFILE_DAYS,
    PRICE_SOURCE_ENTITY,
    PRICE_SOURCE_ENTSOE,
    PRICE_SOURCE_TIBBER,
    PRICE_SOURCE_ENERPRICE,
    PRICE_SOURCE_JEROEN,
    RECHECK_CHOICES,
    WORK_MODE_REGISTER,
)
from .goodwe_udp import GoodweError, GoodweUdpClient
from .i18n import resolve_language, translate

_LOGGER = logging.getLogger(__name__)


def _language_selector() -> selector.SelectSelector:
    """A dropdown with the languages the integration speaks (endonyms)."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=LANGUAGE_NL, label="Nederlands"),
                selector.SelectOptionDict(value=LANGUAGE_EN, label="English"),
                selector.SelectOptionDict(value=LANGUAGE_DE, label="Deutsch"),
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _calibration_mode_selector(language: str = "nl") -> selector.SelectSelector:
    """When to measure the inverter's charge/discharge power curve."""
    options = {
        value: translate(language, f"config.calibration_mode.{value}")
        for value in CALIBRATION_MODES
    }
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=value, label=options[value])
                for value in CALIBRATION_MODES
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _jeroen_token_selector() -> selector.TextSelector:
    """Masked input for the Jeroen.nl API token entered directly."""
    return selector.TextSelector(
        selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
    )


def _price_source_selector(language: str = "nl") -> selector.SelectSelector:
    """Dropdown with the available day-ahead price sources."""
    sources = (
        PRICE_SOURCE_ENTSOE,
        PRICE_SOURCE_TIBBER,
        PRICE_SOURCE_JEROEN,
        PRICE_SOURCE_ENERPRICE,
    )
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(
                    value=value,
                    label=translate(language, f"config.price_source.{value}"),
                )
                for value in sources
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _user_schema(language: str) -> vol.Schema:
    """The install form: connection, language and charge-control calibration."""
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=DEFAULT_HOST): str,
            vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                int, vol.Range(min=1, max=65535)
            ),
            vol.Required(CONF_COMM_ADDR, default=DEFAULT_COMM_ADDR): vol.All(
                int, vol.Range(min=1, max=255)
            ),
            vol.Required(CONF_LANGUAGE, default=language): _language_selector(),
            vol.Optional(
                CONF_PRICE_SOURCE, default=DEFAULT_PRICE_SOURCE
            ): _price_source_selector(language),
            vol.Optional(
                CONF_JEROEN_API_KEY_FILE, default=DEFAULT_JEROEN_API_KEY_FILE
            ): _jeroen_token_selector(),
            vol.Optional(CONF_INVERTER_TYPE, default=DEFAULT_INVERTER_TYPE): str,
            vol.Optional(CONF_INVERTER_SERIAL, default=DEFAULT_INVERTER_SERIAL): str,
            vol.Optional(
                CONF_CALIBRATION_MODE, default=DEFAULT_CALIBRATION_MODE
            ): _calibration_mode_selector(language),
            vol.Optional(
                CONF_CALIBRATION_WINDOW, default=DEFAULT_CALIBRATION_WINDOW
            ): str,
            vol.Optional(
                CONF_P1_POWER_ENTITY, default=DEFAULT_P1_POWER_ENTITY
            ): str,
        }
    )


class GoodweTouConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        # Pre-select the Home Assistant language when we speak it.
        default_language = resolve_language(self.hass.config.language)
        if user_input is not None:
            host = user_input[CONF_HOST]
            await self.async_set_unique_id(host.lower())
            self._abort_if_unique_id_configured()

            client = GoodweUdpClient(
                host=host,
                port=user_input[CONF_PORT],
                comm_addr=user_input[CONF_COMM_ADDR],
                timeout=DEFAULT_TIMEOUT,
            )
            try:
                await self.hass.async_add_executor_job(
                    client.read_registers, WORK_MODE_REGISTER, 1
                )
            except GoodweError:
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error while probing the inverter")
                errors["base"] = "unknown"
            else:
                user_input[CONF_LANGUAGE] = resolve_language(
                    user_input.get(CONF_LANGUAGE, default_language)
                )
                return self.async_create_entry(
                    title=f"Goodwe Time-Of-Use optimiser ({host})", data=user_input
                )

        return self.async_show_form(
            step_id="user",
            data_schema=_user_schema(default_language),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GoodweTouOptionsFlow()



class GoodweTouOptionsFlow(OptionsFlow):
    """Handle the options flow."""

    def __init__(self) -> None:
        self._options: dict[str, Any] = {}

    def _d(self, key: str, fallback: object) -> object:
        options = self.config_entry.options
        data = self.config_entry.data
        if key in self._options:
            return self._options[key]
        return options.get(key, data.get(key, fallback))

    def _first_existing(self, *candidates: str) -> str | None:
        for eid in candidates:
            if eid and self.hass.states.get(eid) is not None:
                return eid
        return None

    def _save(self, user_input: dict[str, Any]) -> ConfigFlowResult:
        self._options.update(user_input)
        merged = dict(self.config_entry.options)
        merged.update(self._options)
        return self.async_create_entry(title="", data=merged)

    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        self._options = dict(self.config_entry.options)
        return self.async_show_menu(step_id="init", menu_options=["planning", "battery", "pv_profile", "prices", "taxes", "supplier"])

    async def async_step_planning(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        d = self._d
        schema = vol.Schema({
            vol.Optional(CONF_TARGET_SOC, default=d(CONF_TARGET_SOC, DEFAULT_TARGET_SOC)): vol.All(int, vol.Range(min=0, max=100)),
            vol.Optional(CONF_MIN_SOC, default=d(CONF_MIN_SOC, DEFAULT_MIN_SOC)): vol.All(int, vol.Range(min=0, max=100)),
            vol.Optional(CONF_EXTRA_SAFETY_MARGIN, default=d(CONF_EXTRA_SAFETY_MARGIN, DEFAULT_EXTRA_SAFETY_MARGIN)): vol.All(int, vol.Range(min=0, max=80)),
            vol.Optional(CONF_RECHECK_MINUTES, default=d(CONF_RECHECK_MINUTES, DEFAULT_RECHECK_MINUTES)): vol.In(RECHECK_CHOICES),
            vol.Optional(CONF_CHARGE_WINDOWS, default=d(CONF_CHARGE_WINDOWS, DEFAULT_CHARGE_WINDOWS)): vol.All(int, vol.Range(min=0, max=8)),
            vol.Optional(CONF_DISCHARGE_WINDOWS, default=d(CONF_DISCHARGE_WINDOWS, DEFAULT_DISCHARGE_WINDOWS)): vol.All(int, vol.Range(min=0, max=8)),
            vol.Optional(CONF_WINDOW_POWER, default=d(CONF_WINDOW_POWER, DEFAULT_WINDOW_POWER)): vol.All(int, vol.Range(min=1, max=100)),
            vol.Optional(CONF_MANUAL_WINDOW, default=d(CONF_MANUAL_WINDOW, DEFAULT_MANUAL_WINDOW)): vol.All(int, vol.Range(min=1, max=8)),
            vol.Optional(CONF_END_TIME_INCLUSIVE_FIX, default=d(CONF_END_TIME_INCLUSIVE_FIX, DEFAULT_END_TIME_INCLUSIVE_FIX)): bool,
        })
        return self.async_show_form(step_id="planning", data_schema=schema)

    async def async_step_battery(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        d = self._d
        schema = vol.Schema({
            vol.Optional(CONF_INVERTER_COUNT, default=d(CONF_INVERTER_COUNT, DEFAULT_INVERTER_COUNT)): vol.All(int, vol.Range(min=1, max=8)),
            vol.Optional(CONF_INVERTER_RATED_KW, default=d(CONF_INVERTER_RATED_KW, DEFAULT_INVERTER_RATED_KW)): vol.All(vol.Coerce(float), vol.Range(min=1, max=100)),
            vol.Optional(CONF_CALIBRATION_CAP_PERCENT, default=d(CONF_CALIBRATION_CAP_PERCENT, DEFAULT_CALIBRATION_CAP_PERCENT)): vol.All(int, vol.Range(min=1, max=100)),
            vol.Optional(CONF_INVERTER_CHARGE_KW, default=d(CONF_INVERTER_CHARGE_KW, DEFAULT_INVERTER_CHARGE_KW)): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
            vol.Optional(CONF_INVERTER_DISCHARGE_KW, default=d(CONF_INVERTER_DISCHARGE_KW, DEFAULT_INVERTER_DISCHARGE_KW)): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
            vol.Optional(CONF_BATTERY_COUNT, default=d(CONF_BATTERY_COUNT, DEFAULT_BATTERY_COUNT)): vol.All(int, vol.Range(min=1, max=16)),
            vol.Optional(CONF_BATTERY_CAPACITY_KWH, default=d(CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH)): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=200)),
            vol.Optional(CONF_BATTERY_CHARGE_KW, default=d(CONF_BATTERY_CHARGE_KW, DEFAULT_BATTERY_CHARGE_KW)): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
            vol.Optional(CONF_BATTERY_DISCHARGE_KW, default=d(CONF_BATTERY_DISCHARGE_KW, DEFAULT_BATTERY_DISCHARGE_KW)): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
            vol.Optional(CONF_BATTERY_CHEMISTRY, default=d(CONF_BATTERY_CHEMISTRY, DEFAULT_BATTERY_CHEMISTRY)): vol.In(BATTERY_CHEMISTRIES),
            vol.Optional(CONF_BATTERY_COUPLED, default=d(CONF_BATTERY_COUPLED, DEFAULT_BATTERY_COUPLED)): vol.In(BATTERY_COUPLINGS),
            vol.Optional(CONF_BATTERY_PHASES, default=d(CONF_BATTERY_PHASES, DEFAULT_BATTERY_PHASES)): vol.All(int, vol.Range(min=1, max=3)),
            vol.Optional(CONF_CAPACITY_KWH, default=d(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH)): vol.All(vol.Coerce(float), vol.Range(min=1, max=500)),
            vol.Optional(CONF_POWER_KW, default=d(CONF_POWER_KW, DEFAULT_POWER_KW)): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
            vol.Optional(CONF_CHARGE_KW, default=d(CONF_CHARGE_KW, DEFAULT_CHARGE_KW)): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
            vol.Optional(CONF_DISCHARGE_KW, default=d(CONF_DISCHARGE_KW, DEFAULT_DISCHARGE_KW)): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
            vol.Optional(CONF_STANDBY_KW, default=d(CONF_STANDBY_KW, DEFAULT_STANDBY_KW)): vol.All(vol.Coerce(float), vol.Range(min=0, max=50)),
            vol.Optional(CONF_RTE, default=d(CONF_RTE, DEFAULT_RTE)): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=1)),
            vol.Optional(CONF_MIN_CELL_VOLTAGE, default=round((d(CONF_MIN_CELL_VOLTAGE, 3.0) if float(d(CONF_MIN_CELL_VOLTAGE, 3.0)) <= 10 else float(d(CONF_MIN_CELL_VOLTAGE, 3000))/1000), 3)): vol.All(vol.Coerce(float), vol.Range(min=2.5, max=3.6)),
        })
        return self.async_show_form(step_id="battery", data_schema=schema)

    async def async_step_pv_profile(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        d = self._d
        weather_default = d(CONF_WEATHER_ENTITY, "weather.home")
        if self.hass.states.get(str(weather_default)) is None:
            weather_default = self._first_existing(str(weather_default), "weather.home", "weather.openweathermap", "weather.forecast_home") or weather_default
        schema = vol.Schema({
            vol.Optional(CONF_LANGUAGE, default=resolve_language(d(CONF_LANGUAGE, DEFAULT_LANGUAGE))): _language_selector(),
            vol.Optional(CONF_SCAN_INTERVAL, default=d(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)): vol.All(int, vol.Range(min=0, max=3600)),
            vol.Optional(CONF_SOC_ENTITY, default=d(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY)): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_PV_ENTITY, default=d(CONF_PV_ENTITY, DEFAULT_PV_ENTITY)): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_PV_POWER_ENTITY, default=d(CONF_PV_POWER_ENTITY, "sensor.goodwe_pv_power")): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_LOAD_ENTITY, default=d(CONF_LOAD_ENTITY, "sensor.p1_meter_active_power")): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_P1_POWER_ENTITY, default=d(CONF_P1_POWER_ENTITY, DEFAULT_P1_POWER_ENTITY)): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_WEATHER_ENTITY, default=weather_default): selector.EntitySelector(selector.EntitySelectorConfig(domain="weather")),
            vol.Optional(CONF_PV_FACTOR, default=d(CONF_PV_FACTOR, DEFAULT_PV_FACTOR)): vol.All(vol.Coerce(float), vol.Range(min=0, max=2)),
            vol.Optional(CONF_LOG_SIZE, default=d(CONF_LOG_SIZE, DEFAULT_LOG_SIZE)): vol.All(int, vol.Range(min=10, max=10000)),
            vol.Optional(CONF_PROFILE_ENABLED, default=d(CONF_PROFILE_ENABLED, DEFAULT_PROFILE_ENABLED)): bool,
            vol.Optional(CONF_PROFILE_DAYS, default=d(CONF_PROFILE_DAYS, DEFAULT_PROFILE_DAYS)): vol.All(int, vol.Range(min=0, max=3650)),
            vol.Optional(CONF_PROFILE_LOAD_ENTITY, default=d(CONF_PROFILE_LOAD_ENTITY, DEFAULT_PROFILE_LOAD_ENTITY)): str,
            vol.Optional(CONF_PROFILE_GRID_ENTITY, default=d(CONF_PROFILE_GRID_ENTITY, DEFAULT_PROFILE_GRID_ENTITY)): str,
            vol.Optional(CONF_PROFILE_GRID_INVERT, default=d(CONF_PROFILE_GRID_INVERT, DEFAULT_PROFILE_GRID_INVERT)): bool,
            vol.Optional(CONF_PROFILE_TEMP_ENTITY, default=d(CONF_PROFILE_TEMP_ENTITY, DEFAULT_PROFILE_TEMP_ENTITY)): str,
            vol.Optional(CONF_PROFILE_TEMP_FALLBACK, default=d(CONF_PROFILE_TEMP_FALLBACK, DEFAULT_PROFILE_TEMP_FALLBACK)): str,
        })
        return self.async_show_form(step_id="pv_profile", data_schema=schema)

    async def async_step_prices(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        d = self._d
        schema = vol.Schema({
            vol.Optional(CONF_FIXED_PRICE, default=d(CONF_FIXED_PRICE, DEFAULT_FIXED_PRICE)): vol.All(vol.Coerce(float), vol.Range(min=0, max=10)),
            vol.Optional(CONF_HIGH_PRICE_THRESHOLD, default=d(CONF_HIGH_PRICE_THRESHOLD, DEFAULT_HIGH_PRICE_THRESHOLD)): vol.All(vol.Coerce(float), vol.Range(min=0, max=10)),
            vol.Optional(CONF_BATTERY_COST_PER_KWH, default=d(CONF_BATTERY_COST_PER_KWH, DEFAULT_BATTERY_COST_PER_KWH)): vol.All(vol.Coerce(float), vol.Range(min=0, max=10)),
            vol.Optional(CONF_EXPORT_HOURS, default=d(CONF_EXPORT_HOURS, DEFAULT_EXPORT_HOURS)): vol.All(vol.Coerce(float), vol.Range(min=0, max=24)),
            vol.Optional(CONF_EXPORT_MIN_SPREAD, default=d(CONF_EXPORT_MIN_SPREAD, DEFAULT_EXPORT_MIN_SPREAD)): vol.All(vol.Coerce(float), vol.Range(min=0, max=10)),
            vol.Optional(CONF_EXPORT_LIMIT, default=d(CONF_EXPORT_LIMIT, DEFAULT_EXPORT_LIMIT)): vol.All(int, vol.Range(min=0, max=50000)),
            vol.Optional(CONF_GAS_ENTITY, default=d(CONF_GAS_ENTITY, DEFAULT_GAS_ENTITY)): str,
            vol.Optional(CONF_GAS_PRICE_PER_M3, default=d(CONF_GAS_PRICE_PER_M3, DEFAULT_GAS_PRICE_PER_M3)): vol.All(vol.Coerce(float), vol.Range(min=0, max=5)),
            vol.Optional(CONF_GAS_CALORIFIC_KWH_PER_M3, default=d(CONF_GAS_CALORIFIC_KWH_PER_M3, DEFAULT_GAS_CALORIFIC_KWH_PER_M3)): vol.All(vol.Coerce(float), vol.Range(min=1, max=15)),
            vol.Optional(CONF_WATER_ENTITY, default=d(CONF_WATER_ENTITY, DEFAULT_WATER_ENTITY)): str,
            vol.Optional(CONF_COMFORT_TEMP_C, default=d(CONF_COMFORT_TEMP_C, DEFAULT_COMFORT_TEMP_C)): vol.All(vol.Coerce(float), vol.Range(min=10, max=30)),
            vol.Optional(CONF_HEATING_TEMP_OFFSET_C, default=d(CONF_HEATING_TEMP_OFFSET_C, DEFAULT_HEATING_TEMP_OFFSET_C)): vol.All(vol.Coerce(float), vol.Range(min=1, max=15)),
            vol.Optional(CONF_HEATING_MIN_DAYS, default=d(CONF_HEATING_MIN_DAYS, DEFAULT_HEATING_MIN_DAYS)): vol.All(int, vol.Range(min=1, max=30)),
        })
        return self.async_show_form(step_id="prices", data_schema=schema)

    async def async_step_taxes(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        d = self._d
        schema = vol.Schema({
            vol.Optional(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, default=d(CONF_ENERGY_TAX_THIS_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, default=d(CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH, DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_VAT_PERCENT, default=d(CONF_VAT_PERCENT, DEFAULT_VAT_PERCENT)): vol.Coerce(float),
            vol.Optional(CONF_NET_EXPORTER, default=d(CONF_NET_EXPORTER, DEFAULT_NET_EXPORTER)): bool,
            vol.Optional(CONF_ZONNEPLAN_METHOD, default=d(CONF_ZONNEPLAN_METHOD, DEFAULT_ZONNEPLAN_METHOD)): bool,
            vol.Optional(CONF_SALDERING_END_DATE, default=d(CONF_SALDERING_END_DATE, DEFAULT_SALDERING_END_DATE)): str,
            vol.Optional(CONF_PRICING_SWITCHOVER_DATE, default=d(CONF_PRICING_SWITCHOVER_DATE, DEFAULT_PRICING_SWITCHOVER_DATE)): str,
            vol.Optional(CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH, default=d(CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH, DEFAULT_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_VERMINDERING_EB_PER_DAY_EUR, default=d(CONF_VERMINDERING_EB_PER_DAY_EUR, DEFAULT_VERMINDERING_EB_PER_DAY_EUR)): vol.Coerce(float),
        })
        return self.async_show_form(step_id="taxes", data_schema=schema)

    async def async_step_supplier(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._save(user_input)
        d = self._d
        price_default = str(d(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY))
        if self.hass.states.get(price_default) is None:
            price_default = self._first_existing(price_default, "sensor.average_electricity_price", "sensor.akkerv5_electricity_price") or price_default
        export_price_default = str(d(CONF_EXPORT_PRICE_ENTITY, DEFAULT_EXPORT_PRICE_ENTITY))
        fields: dict[Any, Any] = {
            vol.Optional(CONF_SUPPLIER_NAME, default=d(CONF_SUPPLIER_NAME, DEFAULT_SUPPLIER_NAME)): str,
            vol.Optional(CONF_PRICE_SOURCE, default=(PRICE_SOURCE_ENTSOE if d(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE) in (PRICE_SOURCE_ENTITY, PRICE_SOURCE_ENTSOE) else d(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE))): _price_source_selector(resolve_language(d(CONF_LANGUAGE, DEFAULT_LANGUAGE))),
            vol.Optional(CONF_JEROEN_API_KEY_FILE, default=d(CONF_JEROEN_API_KEY_FILE, DEFAULT_JEROEN_API_KEY_FILE)): _jeroen_token_selector(),
            vol.Optional(CONF_PRICE_ENTITY, default=price_default): selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")),
            vol.Optional(CONF_IMPORT_FEE_PER_KWH, default=d(CONF_IMPORT_FEE_PER_KWH, DEFAULT_IMPORT_FEE_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_EXPORT_FEE_PER_KWH, default=d(CONF_EXPORT_FEE_PER_KWH, DEFAULT_EXPORT_FEE_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_SELL_FEE_PER_KWH, default=d(CONF_SELL_FEE_PER_KWH, DEFAULT_SELL_FEE_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_NETWORK_MONTHLY_EUR, default=d(CONF_NETWORK_MONTHLY_EUR, DEFAULT_NETWORK_MONTHLY_EUR)): vol.Coerce(float),
            vol.Optional(CONF_SUPPLIER_MONTHLY_EUR, default=d(CONF_SUPPLIER_MONTHLY_EUR, DEFAULT_SUPPLIER_MONTHLY_EUR)): vol.Coerce(float),
            vol.Optional(CONF_SYSTEMBEHEER_PER_DAY_EUR, default=d(CONF_SYSTEMBEHEER_PER_DAY_EUR, DEFAULT_SYSTEMBEHEER_PER_DAY_EUR)): vol.Coerce(float),
            vol.Optional(CONF_VASTE_LEVERING_PER_MONTH_EUR, default=d(CONF_VASTE_LEVERING_PER_MONTH_EUR, DEFAULT_VASTE_LEVERING_PER_MONTH_EUR)): vol.Coerce(float),
            vol.Optional(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, default=d(CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH, default=d(CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH, DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, default=d(CONF_SELL_FEE_NEXT_YEAR_PER_KWH, DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH)): vol.Coerce(float),
            vol.Optional(CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR, default=d(CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR, DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR)): vol.Coerce(float),
            vol.Optional(CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR, default=d(CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR, DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR)): vol.Coerce(float),
            vol.Optional(CONF_TARIFF_PROFILE_FILE, default=d(CONF_TARIFF_PROFILE_FILE, DEFAULT_TARIFF_PROFILE_FILE)): str,
        }
        export_selector = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))
        if export_price_default:
            fields[vol.Optional(CONF_EXPORT_PRICE_ENTITY, default=export_price_default)] = export_selector
        else:
            fields[vol.Optional(CONF_EXPORT_PRICE_ENTITY)] = export_selector
        return self.async_show_form(step_id="supplier", data_schema=vol.Schema(fields))
