"""Config and options flow for the Goodwe Time-Of-Use optimiser integration."""

from __future__ import annotations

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
    CONF_ADAPTIVE_LOAD,
    CONF_BATTERY_CAPACITY_KWH,
    CONF_BATTERY_CHARGE_KW,
    CONF_BATTERY_CHEMISTRY,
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
    CONF_DEGREE_BASE_C,
    CONF_DEVIATION_SIZE,
    CONF_DISCHARGE_KW,
    CONF_DISCHARGE_WINDOWS,
    CONF_EXPORT_HOURS,
    CONF_EXPORT_LIMIT,
    CONF_EXPORT_MIN_SPREAD,
    CONF_GRID_LIMIT_KW,
    CONF_HOST,
    CONF_INVERTER_CHARGE_KW,
    CONF_INVERTER_COUNT,
    CONF_INVERTER_DISCHARGE_KW,
    CONF_INVERTER_SERIAL,
    CONF_INVERTER_TYPE,
    CONF_KW_PER_PERCENT,
    CONF_LANGUAGE,
    CONF_LOAD_ENTITY,
    CONF_LOG_SIZE,
    CONF_MANUAL_WINDOW,
    CONF_MIN_CELL_VOLTAGE,
    CONF_MIN_SOC,
    CONF_PORT,
    CONF_POWER_KW,
    CONF_PRICE_ENTITY,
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
    CONF_RECHECK_MINUTES,
    CONF_RTE,
    CONF_SCAN_INTERVAL,
    CONF_SOC_ENTITY,
    CONF_STANDBY_KW,
    CONF_TARGET_SOC,
    CONF_TEMP_COEFF,
    CONF_TIBBER_HOME,
    CONF_TIBBER_PRICES,
    CONF_WEATHER_ENTITY,
    CONF_WINDOW_POWER,
    DEFAULT_ADAPTIVE_LOAD,
    DEFAULT_BATTERY_CAPACITY_KWH,
    DEFAULT_BATTERY_CHARGE_KW,
    DEFAULT_BATTERY_CHEMISTRY,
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
    DEFAULT_DEGREE_BASE_C,
    DEFAULT_DEVIATION_SIZE,
    DEFAULT_DISCHARGE_KW,
    DEFAULT_DISCHARGE_WINDOWS,
    DEFAULT_EXPORT_HOURS,
    DEFAULT_EXPORT_LIMIT,
    DEFAULT_EXPORT_MIN_SPREAD,
    DEFAULT_GRID_LIMIT_KW,
    DEFAULT_HOST,
    DEFAULT_INVERTER_CHARGE_KW,
    DEFAULT_INVERTER_COUNT,
    DEFAULT_INVERTER_DISCHARGE_KW,
    DEFAULT_INVERTER_SERIAL,
    DEFAULT_INVERTER_TYPE,
    DEFAULT_KW_PER_PERCENT,
    DEFAULT_LANGUAGE,
    DEFAULT_LOAD_ENTITY,
    DEFAULT_LOG_SIZE,
    DEFAULT_MANUAL_WINDOW,
    DEFAULT_MIN_CELL_VOLTAGE,
    DEFAULT_MIN_SOC,
    DEFAULT_PORT,
    DEFAULT_POWER_KW,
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
    DEFAULT_RECHECK_MINUTES,
    DEFAULT_RTE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_ENTITY,
    DEFAULT_STANDBY_KW,
    DEFAULT_TARGET_SOC,
    DEFAULT_TEMP_COEFF,
    DEFAULT_TIBBER_HOME,
    DEFAULT_TIBBER_PRICES,
    DEFAULT_TIMEOUT,
    DEFAULT_WEATHER_ENTITY,
    DEFAULT_WINDOW_POWER,
    CALIBRATION_MODES,
    DOMAIN,
    LANGUAGE_EN,
    LANGUAGE_NL,
    MAX_PROFILE_DAYS,
    MIN_PROFILE_DAYS,
    PRICE_SOURCE_ENTITY,
    PRICE_SOURCE_TIBBER,
    RECHECK_CHOICES,
    WORK_MODE_REGISTER,
)
from .goodwe_udp import GoodweError, GoodweUdpClient
from .i18n import resolve_language

_LOGGER = logging.getLogger(__name__)


def _language_selector() -> selector.SelectSelector:
    """A dropdown with the languages the integration speaks (endonyms)."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=[
                selector.SelectOptionDict(value=LANGUAGE_NL, label="Nederlands"),
                selector.SelectOptionDict(value=LANGUAGE_EN, label="English"),
            ],
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _calibration_mode_selector() -> selector.SelectSelector:
    """When to measure the inverter's charge/discharge power curve."""
    options = {
        "assumed": "Use assumed values (100 W per % up to 70%)",
        "test_now": "Run the test now",
        "test_window": "Run the test in an appropriate time window",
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
            vol.Optional(CONF_INVERTER_TYPE, default=DEFAULT_INVERTER_TYPE): str,
            vol.Optional(CONF_INVERTER_SERIAL, default=DEFAULT_INVERTER_SERIAL): str,
            vol.Optional(
                CONF_CALIBRATION_MODE, default=DEFAULT_CALIBRATION_MODE
            ): _calibration_mode_selector(),
            vol.Optional(
                CONF_CALIBRATION_WINDOW, default=DEFAULT_CALIBRATION_WINDOW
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

    async def async_step_init(self, user_input: dict | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        data = self.config_entry.data

        def default(key: str, fallback: object) -> object:
            return options.get(key, data.get(key, fallback))

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_LANGUAGE,
                    default=resolve_language(
                        default(CONF_LANGUAGE, DEFAULT_LANGUAGE)
                    ),
                ): _language_selector(),
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=default(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): vol.All(int, vol.Range(min=0, max=3600)),
                vol.Optional(
                    CONF_PRICE_SOURCE,
                    default=default(CONF_PRICE_SOURCE, DEFAULT_PRICE_SOURCE),
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(
                                value=PRICE_SOURCE_ENTITY,
                                label="ENTSO-e / price entity",
                            ),
                            selector.SelectOptionDict(
                                value=PRICE_SOURCE_TIBBER,
                                label="Tibber",
                            ),
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(
                    CONF_PRICE_ENTITY,
                    default=default(CONF_PRICE_ENTITY, DEFAULT_PRICE_ENTITY),
                ): str,
                vol.Optional(
                    CONF_SOC_ENTITY,
                    default=default(CONF_SOC_ENTITY, DEFAULT_SOC_ENTITY),
                ): str,
                vol.Optional(
                    CONF_PV_ENTITY,
                    default=default(CONF_PV_ENTITY, DEFAULT_PV_ENTITY),
                ): str,
                vol.Optional(
                    CONF_INVERTER_COUNT,
                    default=default(CONF_INVERTER_COUNT, DEFAULT_INVERTER_COUNT),
                ): vol.All(int, vol.Range(min=1, max=8)),
                vol.Optional(
                    CONF_INVERTER_CHARGE_KW,
                    default=default(CONF_INVERTER_CHARGE_KW, DEFAULT_INVERTER_CHARGE_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
                vol.Optional(
                    CONF_INVERTER_DISCHARGE_KW,
                    default=default(
                        CONF_INVERTER_DISCHARGE_KW, DEFAULT_INVERTER_DISCHARGE_KW
                    ),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
                vol.Optional(
                    CONF_BATTERY_COUNT,
                    default=default(CONF_BATTERY_COUNT, DEFAULT_BATTERY_COUNT),
                ): vol.All(int, vol.Range(min=1, max=16)),
                vol.Optional(
                    CONF_BATTERY_CAPACITY_KWH,
                    default=default(
                        CONF_BATTERY_CAPACITY_KWH, DEFAULT_BATTERY_CAPACITY_KWH
                    ),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.5, max=200)),
                vol.Optional(
                    CONF_BATTERY_CHARGE_KW,
                    default=default(CONF_BATTERY_CHARGE_KW, DEFAULT_BATTERY_CHARGE_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
                vol.Optional(
                    CONF_BATTERY_DISCHARGE_KW,
                    default=default(
                        CONF_BATTERY_DISCHARGE_KW, DEFAULT_BATTERY_DISCHARGE_KW
                    ),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
                vol.Optional(
                    CONF_BATTERY_CHEMISTRY,
                    default=default(CONF_BATTERY_CHEMISTRY, DEFAULT_BATTERY_CHEMISTRY),
                ): vol.In(BATTERY_CHEMISTRIES),
                vol.Optional(
                    CONF_BATTERY_COUPLED,
                    default=default(CONF_BATTERY_COUPLED, DEFAULT_BATTERY_COUPLED),
                ): vol.In(BATTERY_COUPLINGS),
                vol.Optional(
                    CONF_BATTERY_PHASES,
                    default=default(CONF_BATTERY_PHASES, DEFAULT_BATTERY_PHASES),
                ): vol.All(int, vol.Range(min=1, max=3)),
                vol.Optional(
                    CONF_INVERTER_TYPE,
                    default=default(CONF_INVERTER_TYPE, DEFAULT_INVERTER_TYPE),
                ): str,
                vol.Optional(
                    CONF_INVERTER_SERIAL,
                    default=default(CONF_INVERTER_SERIAL, DEFAULT_INVERTER_SERIAL),
                ): str,
                vol.Optional(
                    CONF_CALIBRATION_MODE,
                    default=default(CONF_CALIBRATION_MODE, DEFAULT_CALIBRATION_MODE),
                ): _calibration_mode_selector(),
                vol.Optional(
                    CONF_CALIBRATION_WINDOW,
                    default=default(CONF_CALIBRATION_WINDOW, DEFAULT_CALIBRATION_WINDOW),
                ): str,
                vol.Optional(
                    CONF_CALIBRATION_POWER_ENTITY,
                    default=default(
                        CONF_CALIBRATION_POWER_ENTITY, DEFAULT_CALIBRATION_POWER_ENTITY
                    ),
                ): str,
                vol.Optional(
                    CONF_KW_PER_PERCENT,
                    default=default(CONF_KW_PER_PERCENT, DEFAULT_KW_PER_PERCENT),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.01, max=1)),
                vol.Optional(
                    CONF_CALIBRATION_CAP_PERCENT,
                    default=default(
                        CONF_CALIBRATION_CAP_PERCENT, DEFAULT_CALIBRATION_CAP_PERCENT
                    ),
                ): vol.All(int, vol.Range(min=1, max=100)),
                vol.Optional(
                    CONF_GRID_LIMIT_KW,
                    default=default(CONF_GRID_LIMIT_KW, DEFAULT_GRID_LIMIT_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=1, max=100)),
                vol.Optional(
                    CONF_CAPACITY_KWH,
                    default=default(CONF_CAPACITY_KWH, DEFAULT_CAPACITY_KWH),
                ): vol.All(vol.Coerce(float), vol.Range(min=1, max=200)),
                vol.Optional(
                    CONF_POWER_KW,
                    default=default(CONF_POWER_KW, DEFAULT_POWER_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=100)),
                vol.Optional(
                    CONF_CHARGE_KW,
                    default=default(CONF_CHARGE_KW, DEFAULT_CHARGE_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                vol.Optional(
                    CONF_DISCHARGE_KW,
                    default=default(CONF_DISCHARGE_KW, DEFAULT_DISCHARGE_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                vol.Optional(
                    CONF_STANDBY_KW,
                    default=default(CONF_STANDBY_KW, DEFAULT_STANDBY_KW),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                vol.Optional(
                    CONF_ADAPTIVE_LOAD,
                    default=default(CONF_ADAPTIVE_LOAD, DEFAULT_ADAPTIVE_LOAD),
                ): bool,
                vol.Optional(
                    CONF_WEATHER_ENTITY,
                    default=default(CONF_WEATHER_ENTITY, DEFAULT_WEATHER_ENTITY),
                ): str,
                vol.Optional(
                    CONF_LOAD_ENTITY,
                    default=default(CONF_LOAD_ENTITY, DEFAULT_LOAD_ENTITY),
                ): str,
                vol.Optional(
                    CONF_PV_POWER_ENTITY,
                    default=default(CONF_PV_POWER_ENTITY, DEFAULT_PV_POWER_ENTITY),
                ): str,
                vol.Optional(
                    CONF_TEMP_COEFF,
                    default=default(CONF_TEMP_COEFF, DEFAULT_TEMP_COEFF),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
                vol.Optional(
                    CONF_DEGREE_BASE_C,
                    default=default(CONF_DEGREE_BASE_C, DEFAULT_DEGREE_BASE_C),
                ): vol.All(vol.Coerce(float), vol.Range(min=-20, max=30)),
                vol.Optional(
                    CONF_EXPORT_HOURS,
                    default=default(CONF_EXPORT_HOURS, DEFAULT_EXPORT_HOURS),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=24)),
                vol.Optional(
                    CONF_EXPORT_MIN_SPREAD,
                    default=default(
                        CONF_EXPORT_MIN_SPREAD, DEFAULT_EXPORT_MIN_SPREAD
                    ),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
                vol.Optional(
                    CONF_EXPORT_LIMIT,
                    default=default(CONF_EXPORT_LIMIT, DEFAULT_EXPORT_LIMIT),
                ): vol.All(vol.Coerce(int), vol.Range(min=0, max=65535)),
                vol.Optional(
                    CONF_TARGET_SOC,
                    default=default(CONF_TARGET_SOC, DEFAULT_TARGET_SOC),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                vol.Optional(
                    CONF_MIN_SOC,
                    default=default(CONF_MIN_SOC, DEFAULT_MIN_SOC),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=100)),
                vol.Optional(
                    CONF_PV_FACTOR,
                    default=default(CONF_PV_FACTOR, DEFAULT_PV_FACTOR),
                ): vol.All(vol.Coerce(float), vol.Range(min=0, max=1)),
                vol.Optional(
                    CONF_RTE,
                    default=default(CONF_RTE, DEFAULT_RTE),
                ): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=1)),
                vol.Optional(
                    CONF_CHARGE_WINDOWS,
                    default=default(CONF_CHARGE_WINDOWS, DEFAULT_CHARGE_WINDOWS),
                ): vol.All(int, vol.Range(min=0, max=4)),
                vol.Optional(
                    CONF_DISCHARGE_WINDOWS,
                    default=default(CONF_DISCHARGE_WINDOWS, DEFAULT_DISCHARGE_WINDOWS),
                ): vol.All(int, vol.Range(min=0, max=4)),
                vol.Optional(
                    CONF_WINDOW_POWER,
                    default=default(CONF_WINDOW_POWER, DEFAULT_WINDOW_POWER),
                ): vol.All(int, vol.Range(min=1, max=100)),
                vol.Optional(
                    CONF_MANUAL_WINDOW,
                    default=default(CONF_MANUAL_WINDOW, DEFAULT_MANUAL_WINDOW),
                ): vol.All(int, vol.Range(min=1, max=4)),
                vol.Optional(
                    CONF_RECHECK_MINUTES,
                    default=default(CONF_RECHECK_MINUTES, DEFAULT_RECHECK_MINUTES),
                ): vol.In(RECHECK_CHOICES),
                vol.Optional(
                    CONF_LOG_SIZE,
                    default=default(CONF_LOG_SIZE, DEFAULT_LOG_SIZE),
                ): vol.All(int, vol.Range(min=10, max=10000)),
                vol.Optional(
                    CONF_DEVIATION_SIZE,
                    default=default(CONF_DEVIATION_SIZE, DEFAULT_DEVIATION_SIZE),
                ): vol.All(int, vol.Range(min=24, max=10000)),
                vol.Optional(
                    CONF_MIN_CELL_VOLTAGE,
                    default=default(CONF_MIN_CELL_VOLTAGE, DEFAULT_MIN_CELL_VOLTAGE),
                ): vol.All(int, vol.Range(min=0, max=4000)),
                vol.Optional(
                    CONF_TIBBER_PRICES,
                    default=default(CONF_TIBBER_PRICES, DEFAULT_TIBBER_PRICES),
                ): bool,
                vol.Optional(
                    CONF_TIBBER_HOME,
                    default=default(CONF_TIBBER_HOME, DEFAULT_TIBBER_HOME),
                ): str,
                vol.Optional(
                    CONF_PROFILE_ENABLED,
                    default=default(CONF_PROFILE_ENABLED, DEFAULT_PROFILE_ENABLED),
                ): bool,
                vol.Optional(
                    CONF_PROFILE_DAYS,
                    default=default(CONF_PROFILE_DAYS, DEFAULT_PROFILE_DAYS),
                ): vol.All(int, vol.Range(min=MIN_PROFILE_DAYS, max=MAX_PROFILE_DAYS)),
                vol.Optional(
                    CONF_PROFILE_LOAD_ENTITY,
                    default=default(
                        CONF_PROFILE_LOAD_ENTITY, DEFAULT_PROFILE_LOAD_ENTITY
                    ),
                ): str,
                vol.Optional(
                    CONF_PROFILE_GRID_ENTITY,
                    default=default(
                        CONF_PROFILE_GRID_ENTITY, DEFAULT_PROFILE_GRID_ENTITY
                    ),
                ): str,
                vol.Optional(
                    CONF_PROFILE_GRID_INVERT,
                    default=default(
                        CONF_PROFILE_GRID_INVERT, DEFAULT_PROFILE_GRID_INVERT
                    ),
                ): bool,
                vol.Optional(
                    CONF_PROFILE_TEMP_ENTITY,
                    default=default(
                        CONF_PROFILE_TEMP_ENTITY, DEFAULT_PROFILE_TEMP_ENTITY
                    ),
                ): str,
                vol.Optional(
                    CONF_PROFILE_TEMP_FALLBACK,
                    default=default(
                        CONF_PROFILE_TEMP_FALLBACK, DEFAULT_PROFILE_TEMP_FALLBACK
                    ),
                ): str,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
