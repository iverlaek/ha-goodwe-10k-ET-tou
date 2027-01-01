"""Constants for the Goodwe Time-Of-Use optimiser integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "goodwe_tou"
MANUFACTURER: Final = "GoodWe"
MODEL: Final = "Time-Of-Use optimiser"
#: The device name every entity hangs under, and its slug. The slug is part of
#: every entity id, so it must stay stable even though the entity names are
#: translated.
DEVICE_NAME: Final = "Goodwe Time-Of-Use optimiser"
DEVICE_SLUG: Final = "goodwe_time_of_use"

# Config entry keys / defaults.
CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_COMM_ADDR: Final = "comm_addr"
CONF_SCAN_INTERVAL: Final = "scan_interval"

DEFAULT_HOST: Final = "192.168.20.13"
DEFAULT_PORT: Final = 8899
DEFAULT_COMM_ADDR: Final = 0xF7
DEFAULT_SCAN_INTERVAL: Final = 60
DEFAULT_TIMEOUT: Final = 1.0
DEFAULT_RETRIES: Final = 3

# Options / service tuning for the cheapest-hours planner.
CONF_PRICE_SOURCE: Final = "price_source"
CONF_PRICE_ENTITY: Final = "price_entity"
CONF_EXPORT_PRICE_ENTITY: Final = "export_price_entity"
CONF_SOC_ENTITY: Final = "soc_entity"
CONF_PV_ENTITY: Final = "pv_entity"
CONF_CAPACITY_KWH: Final = "capacity_kwh"
CONF_POWER_KW: Final = "power_kw"
CONF_CHARGE_KW: Final = "charge_kw"
CONF_DISCHARGE_KW: Final = "discharge_kw"
CONF_STANDBY_KW: Final = "standby_kw"
CONF_EXPORT_HOURS: Final = "export_hours"
CONF_EXPORT_MIN_SPREAD: Final = "export_min_spread"
CONF_HIGH_PRICE_THRESHOLD: Final = "high_price_threshold"
CONF_EXPORT_LIMIT: Final = "export_limit"
CONF_TARGET_SOC: Final = "target_soc"
CONF_MIN_SOC: Final = "min_soc"
#: Extra hard reserve added on top of min_soc after a low-voltage cell alarm.
#: Stored in the config entry options so it survives Home Assistant restarts.
CONF_EXTRA_SAFETY_MARGIN: Final = "extra_safety_margin"
CONF_EXTRA_SAFETY_MARGIN_AT: Final = "extra_safety_margin_at"
CONF_EXTRA_SAFETY_MARGIN_SOC: Final = "extra_safety_margin_soc"
CONF_EXTRA_SAFETY_MARGIN_VOLTAGE: Final = "extra_safety_margin_voltage_mv"
CONF_PV_FACTOR: Final = "pv_factor"
CONF_RTE: Final = "rte"
CONF_BATTERY_COST_PER_KWH: Final = "battery_cost"
#: Cap for dynamic charging, in kW. The planner estimates cost with this value.
CONF_MAX_CHARGE_POWER: Final = "max_charge_power"
#: System configuration shown on the settings menu.
CONF_INVERTER_COUNT: Final = "inverter_count"
CONF_INVERTER_CHARGE_KW: Final = "inverter_charge_kw"
CONF_INVERTER_DISCHARGE_KW: Final = "inverter_discharge_kw"
CONF_INVERTER_RATED_KW: Final = "inverter_rated_kw"
CONF_BATTERY_COUNT: Final = "battery_count"
CONF_BATTERY_CAPACITY_KWH: Final = "battery_capacity_kwh"
CONF_BATTERY_CHARGE_KW: Final = "battery_charge_kw"
CONF_BATTERY_DISCHARGE_KW: Final = "battery_discharge_kw"
CONF_BATTERY_CHEMISTRY: Final = "battery_chemistry"
CONF_BATTERY_COUPLED: Final = "battery_coupled"
CONF_BATTERY_PHASES: Final = "battery_phases"
CONF_AUTO_REPLAN: Final = "auto_replan"
CONF_AUTO_WRITE: Final = "auto_write"
CONF_CHARGE_WINDOWS: Final = "charge_windows"
CONF_DISCHARGE_WINDOWS: Final = "discharge_windows"
CONF_WINDOW_POWER: Final = "window_power"
CONF_RECHECK_MINUTES: Final = "recheck_minutes"
CONF_LOG_SIZE: Final = "log_size"
CONF_MIN_CELL_VOLTAGE: Final = "min_cell_voltage"
#: The window the manual charge/discharge buttons drive (start/stop/days are the
#: user's; the buttons only flip its direction and power).
CONF_MANUAL_WINDOW: Final = "manual_window"
CONF_TIBBER_PRICES: Final = "tibber_prices"
CONF_TIBBER_HOME: Final = "tibber_home"
CONF_JEROEN_API_KEY_FILE: Final = "jeroen_api_key_file"
CONF_SUPPLIER_NAME: Final = "supplier_name"
CONF_TARIFF_PROFILE_FILE: Final = "tariff_profile_file"

#: Deviation tracking / adaptive house load. The planner's standby load is
#: adjusted for the weather (cold makes the air conditioner work harder) and
#: learned from a log of the deviations between plan and reality.
CONF_WEATHER_ENTITY: Final = "weather_entity"
CONF_LOAD_ENTITY: Final = "load_entity"
CONF_PV_POWER_ENTITY: Final = "pv_power_entity"
CONF_SOLCAST_ENTITY: Final = "solcast_entity"
#: The language the integration speaks: the planner's reasoning, the activity
#: log and the entity names. Chosen at installation, changeable in the options.
CONF_LANGUAGE: Final = "language"
#: Tariff adjustments (NL dynamic contracts). Added on top of the configured
#: price source so missing supplier/government components can be modeled.
#: Import: slot_price + import_fee_per_kwh. Export: (export source) - sell_fee_per_kwh
#: + export_fee_per_kwh. After saldering ends, export also gets
#: post_saldering_export_adjustment_per_kwh when no export price entity is set.
CONF_IMPORT_FEE_PER_KWH: Final = "import_fee_per_kwh"
CONF_EXPORT_FEE_PER_KWH: Final = "export_fee_per_kwh"
CONF_SELL_FEE_PER_KWH: Final = "sell_fee_per_kwh"
CONF_SALDERING_END_DATE: Final = "saldering_end_date"
CONF_PRICING_SWITCHOVER_DATE: Final = "pricing_switchover_date"
CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH: Final = "post_saldering_export_adjustment_per_kwh"
CONF_ENERGY_TAX_THIS_YEAR_PER_KWH: Final = "energy_tax_this_year_per_kwh"
CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH: Final = "energy_tax_next_year_per_kwh"
CONF_VAT_PERCENT: Final = "vat_percent"
CONF_NET_EXPORTER: Final = "net_exporter"
CONF_ZONNEPLAN_METHOD: Final = "zonneplan_method"
CONF_NETWORK_MONTHLY_EUR: Final = "network_monthly_eur"
CONF_SUPPLIER_MONTHLY_EUR: Final = "supplier_monthly_eur"
CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH: Final = "import_fee_next_year_per_kwh"
CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH: Final = "export_fee_next_year_per_kwh"
CONF_SELL_FEE_NEXT_YEAR_PER_KWH: Final = "sell_fee_next_year_per_kwh"
CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR: Final = "network_monthly_next_year_eur"
CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR: Final = "supplier_monthly_next_year_eur"
CONF_SYSTEMBEHEER_PER_DAY_EUR: Final = "systembeheer_per_day_eur"
CONF_VASTE_LEVERING_PER_MONTH_EUR: Final = "vaste_levering_per_month_eur"
CONF_VERMINDERING_EB_PER_DAY_EUR: Final = "vermindering_eb_per_day_eur"
#: Quarter-hour consumption profile. Instead of one flat house load the planner
#: uses the average power per quarter hour measured over the last days: the house
#: load (which the battery covers) plus the grid import and export, so the card
#: can draw the real daily "duck curve".
CONF_PROFILE_ENABLED: Final = "profile_enabled"
CONF_PROFILE_DAYS: Final = "profile_days"
CONF_PROFILE_LOAD_ENTITY: Final = "profile_load_entity"
CONF_PROFILE_GRID_ENTITY: Final = "profile_grid_entity"
CONF_PROFILE_GRID_INVERT: Final = "profile_grid_invert"
CONF_P1_POWER_ENTITY: Final = "p1_power_entity"
#: Outdoor temperature used to bin the consumption profile. When the primary
#: sensor is unavailable (e.g. Netatmo battery empty), the fallback is used.
CONF_PROFILE_TEMP_ENTITY: Final = "profile_temp_entity"
CONF_PROFILE_TEMP_FALLBACK: Final = "profile_temp_fallback"
#: Charge control: the kW behind a window's power percentage. A measured sweep
#: (stored per inverter type + serial) replaces the 100 W per percent assumption.
CONF_INVERTER_TYPE: Final = "inverter_type"
CONF_INVERTER_SERIAL: Final = "inverter_serial"
CONF_CALIBRATION_MODE: Final = "charge_calibration_mode"
CONF_CALIBRATION_WINDOW: Final = "charge_calibration_window"
CONF_CALIBRATION_POWER_ENTITY: Final = "charge_calibration_power_entity"
CONF_KW_PER_PERCENT: Final = "charge_control_kw_per_percent"
CONF_CALIBRATION_CAP_PERCENT: Final = "charge_control_cap_percent"
CONF_GRID_LIMIT_KW: Final = "grid_limit_kw"
CALIBRATION_MODE_ASSUMED: Final = "assumed"
CALIBRATION_MODE_NOW: Final = "test_now"
CALIBRATION_MODE_WINDOW: Final = "test_window"
CALIBRATION_MODES: Final = (
    CALIBRATION_MODE_ASSUMED,
    CALIBRATION_MODE_NOW,
    CALIBRATION_MODE_WINDOW,
)
DEFAULT_INVERTER_TYPE: Final = ""
DEFAULT_INVERTER_SERIAL: Final = ""
DEFAULT_CALIBRATION_MODE: Final = CALIBRATION_MODE_ASSUMED
DEFAULT_CALIBRATION_WINDOW: Final = "02:00-05:00"
DEFAULT_CALIBRATION_POWER_ENTITY: Final = "sensor.battery_power"
DEFAULT_KW_PER_PERCENT: Final = 0.1
DEFAULT_CALIBRATION_CAP_PERCENT: Final = 70
#: 3 x 25 A at 230 V. The planner never asks the inverter for more than this.
DEFAULT_GRID_LIMIT_KW: Final = 17.25

DEFAULT_PRICE_ENTITY: Final = "sensor.average_electricity_price"
DEFAULT_EXPORT_PRICE_ENTITY: Final = ""
#: Where the planner reads its forecast: an existing price entity ("entity",
#: ENTSO-e/Nordpool style), the Tibber prices the integration fetches itself,
#: or the Jeroen.nl dynamic-price API.
DEFAULT_PRICE_SOURCE: Final = "entsoe"
PRICE_SOURCE_ENTITY: Final = "entity"  # legacy alias
PRICE_SOURCE_ENTSOE: Final = "entsoe"
PRICE_SOURCE_TIBBER: Final = "tibber"
PRICE_SOURCE_ENERPRICE: Final = "enerprice"
PRICE_SOURCE_JEROEN: Final = "jeroen"
#: Options allowed for the price source.
PRICE_SOURCES: Final = (
    PRICE_SOURCE_ENTSOE,
    PRICE_SOURCE_TIBBER,
    PRICE_SOURCE_ENERPRICE,
    PRICE_SOURCE_JEROEN,
)
#: Jeroen.nl API token option (legacy file path still accepted) and endpoints.
DEFAULT_JEROEN_API_KEY_FILE: Final = "/config/.jeroen_token"
JEROEN_API_URL: Final = "https://jeroen.nl/api/dynamische-energieprijzen/v2/"
JEROEN_FORECAST_URL: Final = (
    "https://jeroen.nl/dynamische-energie/stroom/prijzen/voorspelling"
)
#: Planner horizon: today plus this many days ahead.
PLANNER_HORIZON_DAYS: Final = 6
DEFAULT_SOC_ENTITY: Final = "sensor.battery_state_of_charge"
DEFAULT_PV_ENTITY: Final = "sensor.energy_production_today_remaining"
#: Nominal battery capacity. The optimizer subtracts min_soc itself, so a
#: 3x10 kWh pack with a 20% floor is 30 kWh here and 24 kWh usable.
DEFAULT_CAPACITY_KWH: Final = 30.0
#: Legacy combined charge/discharge power, kept as the fallback for both.
DEFAULT_POWER_KW: Final = 7.0
#: The GoodWe can put at most ~6 kW into the battery (AC + DC together).
DEFAULT_CHARGE_KW: Final = 6.0
#: The GoodWe can take at most ~6 kW out of the battery over AC.
DEFAULT_DISCHARGE_KW: Final = 6.0
#: Standby consumption of the house, drawn from the battery in ECO mode.
DEFAULT_STANDBY_KW: Final = 1.2
#: How long the battery may export to the grid at full power in a bad solar
#: period before it must be kept for the house.
DEFAULT_EXPORT_HOURS: Final = 1.0
#: Extra cost per purchased kWh, covering battery wear. The planner adds it to
#: the buy price before it decides whether charging (and later exporting) pays
#: off.
DEFAULT_BATTERY_COST_PER_KWH: Final = 0.05
#: Minimum spread between the export price and the battery-cost-adjusted
#: purchase price before the battery is allowed to export in the expensive
#: hours.
DEFAULT_EXPORT_MIN_SPREAD: Final = 0.20
DEFAULT_HIGH_PRICE_THRESHOLD: Final = 0.30

#: Fixed (vast) electricity contract price (€/kWh) used for chart coloring.
CONF_FIXED_PRICE: Final = "fixed_price_kwh"
DEFAULT_FIXED_PRICE: Final = 0.50
DEFAULT_SUPPLIER_NAME: Final = "Tibber"
DEFAULT_TARIFF_PROFILE_FILE: Final = ""

DEFAULT_IMPORT_FEE_PER_KWH: Final = 0.0
DEFAULT_EXPORT_FEE_PER_KWH: Final = 0.0
DEFAULT_SELL_FEE_PER_KWH: Final = 0.0
DEFAULT_SALDERING_END_DATE: Final = "2027-01-01"
DEFAULT_PRICING_SWITCHOVER_DATE: Final = "2027-01-01"
DEFAULT_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH: Final = 0.0
DEFAULT_ENERGY_TAX_THIS_YEAR_PER_KWH: Final = 0.0
DEFAULT_ENERGY_TAX_NEXT_YEAR_PER_KWH: Final = 0.0
DEFAULT_VAT_PERCENT: Final = 21.0
DEFAULT_NET_EXPORTER: Final = False
DEFAULT_ZONNEPLAN_METHOD: Final = False
DEFAULT_NETWORK_MONTHLY_EUR: Final = 0.0
DEFAULT_SUPPLIER_MONTHLY_EUR: Final = 0.0
DEFAULT_IMPORT_FEE_NEXT_YEAR_PER_KWH: Final = 0.0
DEFAULT_EXPORT_FEE_NEXT_YEAR_PER_KWH: Final = 0.0
DEFAULT_SELL_FEE_NEXT_YEAR_PER_KWH: Final = 0.0
DEFAULT_NETWORK_MONTHLY_NEXT_YEAR_EUR: Final = 0.0
DEFAULT_SUPPLIER_MONTHLY_NEXT_YEAR_EUR: Final = 0.0
DEFAULT_SYSTEMBEHEER_PER_DAY_EUR: Final = 0.0
DEFAULT_VASTE_LEVERING_PER_MONTH_EUR: Final = 0.0
DEFAULT_VERMINDERING_EB_PER_DAY_EUR: Final = 0.0
#: When the planner decides to hold the battery back for an expensive hour it
#: does so with a tiny charge window: the inverter is in general mode and would
#: otherwise cover the house from the battery, draining it before the peak. 1%
#: of the charge power just offsets that self-consumption, so the energy is still
#: there when the price peaks.
DEFAULT_HOLD_WINDOW_PERCENT: Final = 1
#: Maximum power (W) the inverter may feed back to the grid. The GoodWe blocks
#: *all* export when this is 0, which also stops the discharge windows: the
#: battery then only covers the house load. Default to the inverter's AC rating.
DEFAULT_EXPORT_LIMIT: Final = 10000
DEFAULT_TARGET_SOC: Final = 100
DEFAULT_MIN_SOC: Final = 20
DEFAULT_EXTRA_SAFETY_MARGIN: Final = 0
DEFAULT_PV_FACTOR: Final = 0.5
#: Round-trip efficiency of the battery (energy in vs energy out).
DEFAULT_RTE: Final = 0.95
#: Dynamic charging cap used by the planner's cost estimate.
DEFAULT_MAX_CHARGE_KW: Final = 7.0
#: Inverter rated AC power (kW) at 100%. Actual usable power is capped by
#: DEFAULT_CALIBRATION_CAP_PERCENT (GoodWe caps ~70% on 10kW = 7kW).
DEFAULT_INVERTER_COUNT: Final = 1
DEFAULT_INVERTER_CHARGE_KW: Final = 7.0
DEFAULT_INVERTER_DISCHARGE_KW: Final = 7.0
DEFAULT_INVERTER_RATED_KW: Final = 10.0
DEFAULT_BATTERY_COUNT: Final = 3
DEFAULT_BATTERY_CAPACITY_KWH: Final = 10.0
DEFAULT_BATTERY_CHARGE_KW: Final = 7.0
DEFAULT_BATTERY_DISCHARGE_KW: Final = 7.0
BATTERY_CHEMISTRY_LFP: Final = "lfp"
BATTERY_CHEMISTRY_NMC: Final = "nmc"
BATTERY_CHEMISTRY_NCA: Final = "nca"
BATTERY_CHEMISTRY_LTO: Final = "lto"
BATTERY_CHEMISTRIES: Final = (
    BATTERY_CHEMISTRY_LFP,
    BATTERY_CHEMISTRY_NMC,
    BATTERY_CHEMISTRY_NCA,
    BATTERY_CHEMISTRY_LTO,
)
DEFAULT_BATTERY_CHEMISTRY: Final = BATTERY_CHEMISTRY_LFP
BATTERY_COUPLED_SHARED: Final = "shared"
BATTERY_COUPLED_SEPARATE: Final = "separate"
BATTERY_COUPLINGS: Final = (BATTERY_COUPLED_SHARED, BATTERY_COUPLED_SEPARATE)
DEFAULT_BATTERY_COUPLED: Final = BATTERY_COUPLED_SHARED
DEFAULT_BATTERY_PHASES: Final = 3
#: Re-check the plan every quarter hour and apply it automatically.
DEFAULT_AUTO_REPLAN: Final = True
#: How many of the four windows the planner may use for charging and discharging.
DEFAULT_CHARGE_WINDOWS: Final = 2
DEFAULT_DISCHARGE_WINDOWS: Final = 2
#: Power percentage written into the planned windows.
DEFAULT_WINDOW_POWER: Final = 100
#: Which window the manual charge/discharge buttons flip.
DEFAULT_MANUAL_WINDOW: Final = 4
#: How often the plan is re-checked, in minutes (has to divide an hour).
DEFAULT_RECHECK_MINUTES: Final = 15
#: Options allowed for the re-check interval, in minutes.
RECHECK_CHOICES: Final = (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60)
#: How many entries the activity log keeps (newest first).
DEFAULT_LOG_SIZE: Final = 1000
#: Hard upper bound for the activity log size.
MAX_LOG_SIZE: Final = 10000
#: Minimum cell voltage (mV) that stops the automation. The state of charge is
#: often unreliable, so a cell near empty is the real "battery is flat" signal.
DEFAULT_MIN_CELL_VOLTAGE: Final = 3000
#: LFP cells drop steeply near empty; a large max-min spread is also a warning.
DEFAULT_MAX_CELL_SPREAD: Final = 200
#: LFP safe temp (conservative): charge 0-45C, discharge -20-55C. 5C warning zone.
DEFAULT_MIN_CELL_TEMP_C: Final = 5.0
DEFAULT_MAX_CELL_TEMP_C: Final = 50.0
DEFAULT_MIN_CELL_TEMP_HARD_C: Final = 0.0
DEFAULT_MAX_CELL_TEMP_HARD_C: Final = 55.0
#: GoodWe TOU end time runs through the end minute (:59). Adjust by -1 min on write.
CONF_END_TIME_INCLUSIVE_FIX: Final = "end_time_inclusive_fix"
DEFAULT_END_TIME_INCLUSIVE_FIX: Final = True
#: Expose the Tibber day-ahead prices as a sensor (for the price card). Enabled by
#: default; the sensor simply stays empty when the Tibber integration is absent.
DEFAULT_TIBBER_PRICES: Final = True
#: Which Tibber home to read when the account has more than one; empty = the first.
DEFAULT_TIBBER_HOME: Final = ""
#: Weather entity for the outdoor temperature, humidity and wind. Home Assistant
#: computes the feels-like (apparent) temperature from those, so no separate
#: sensor is needed.
DEFAULT_WEATHER_ENTITY: Final = "weather.forecast_home"
#: The sensor with the house's real consumption, compared with the plan.
DEFAULT_LOAD_ENTITY: Final = "sensor.house_consumption"
#: The PV power sensor, for the forecast-error part of the deviation log.
DEFAULT_PV_POWER_ENTITY: Final = "sensor.pv_power"
#: Optional second solar forecast. It is scored alongside ``pv_entity`` when the
#: Solcast integration is installed; a missing entity simply yields no score.
DEFAULT_SOLCAST_ENTITY: Final = "sensor.solcast_pv_forecast_forecast_today"
#: The quarter-hour re-check recalculates a preview. Writing it is opt-in and
#: deliberately off: the user applies plans by hand until they say otherwise.
DEFAULT_AUTO_WRITE: Final = False
#: Adjust the planner's house load for the weather and learn it from the log.
#: Extra house load (kW) per degree the feels-like temperature is below the
#: degree-day base. The deviation log refines this automatically.
#: Heating degree days are counted below this outdoor (feels-like) temperature.
#: How many hourly deviation samples to keep (newest first). The raw sensor
#: history stays in Home Assistant's recorder; only these derived samples are
#: retained, and they may be kept much longer.
#: Hard upper bound for the deviation log size.
#: The default language: Dutch, because the integration grew up in a Dutch home.
#: The install step pre-selects the Home Assistant language when we support it.
DEFAULT_LANGUAGE: Final = "nl"
LANGUAGE_NL: Final = "nl"
LANGUAGE_EN: Final = "en"
LANGUAGE_DE: Final = "de"
#: The languages the integration speaks.
LANGUAGES: Final = (LANGUAGE_NL, LANGUAGE_EN, LANGUAGE_DE)

#: Use the measured quarter-hour profile as the planner's house load. On by
#: default; without enough history the planner falls back to the flat standby.
DEFAULT_PROFILE_ENABLED: Final = True
#: How many days of history the profile averages over. The recorder only keeps
#: ``purge_keep_days`` (10 by default), so the card reports what it really got.
DEFAULT_PROFILE_DAYS: Final = 0
#: The house-consumption sensor the load profile is built from.
DEFAULT_PROFILE_LOAD_ENTITY: Final = "sensor.house_consumption"
#: Gas meter and tariff used for the whole-house energy-cost overview. Gas is
#: converted to kWh with the caloric value (~9.8 kWh/m3) and included in the
#: costs when the meter shows actual consumption.
CONF_GAS_ENTITY: Final = "gas_entity"
CONF_GAS_PRICE_PER_M3: Final = "gas_price_per_m3"
CONF_GAS_CALORIFIC_KWH_PER_M3: Final = "gas_calorific_kwh_per_m3"
CONF_WATER_ENTITY: Final = "water_entity"
CONF_COMFORT_TEMP_C: Final = "comfort_temp_c"
CONF_HEATING_TEMP_OFFSET_C: Final = "heating_temp_offset_c"
CONF_HEATING_MIN_DAYS: Final = "heating_min_days"
DEFAULT_GAS_ENTITY: Final = "sensor.gas_meter_gas"
DEFAULT_GAS_PRICE_PER_M3: Final = 0.65
DEFAULT_GAS_CALORIFIC_KWH_PER_M3: Final = 9.8
DEFAULT_WATER_ENTITY: Final = "sensor.watermeter_totaal_water_verbruik"
DEFAULT_COMFORT_TEMP_C: Final = 20.5
DEFAULT_HEATING_TEMP_OFFSET_C: Final = 5.0
DEFAULT_HEATING_MIN_DAYS: Final = 5
DEFAULT_HEATING_BASE_TEMP_C: Final = 18.0
#: The signed grid-power sensor the import/export profiles are built from. The
#: GoodWe meter reports a negative value while drawing from the grid.
DEFAULT_PROFILE_GRID_ENTITY: Final = "sensor.meter_active_power_total"
#: Flip the grid sign for a meter that reports positive while importing.
DEFAULT_PROFILE_GRID_INVERT: Final = False
#: P1 meter power entity (W). Positive = importing from grid, negative = exporting.
DEFAULT_P1_POWER_ENTITY: Final = "sensor.p1_meter_power"
#: Outdoor temperature for profile binning. Empty = use weather entity.
DEFAULT_PROFILE_TEMP_ENTITY: Final = ""
DEFAULT_PROFILE_TEMP_FALLBACK: Final = ""
#: Hard bounds for the profile window (days).
MIN_PROFILE_DAYS: Final = 0
MAX_PROFILE_DAYS: Final = 3650

# Price slots are 15 minutes in the ENTSO-e attribute.
SLOT_MINUTES: Final = 15

# Modbus registers.
WORK_MODE_REGISTER: Final = 47000
ECO_WORK_MODE: Final = 3
GENERAL_WORK_MODE: Final = 0

#: Battery cell voltages in mV (37022/37023). The low-cell guard reads both and
#: takes the lowest, because the firmware order is not guaranteed.
CELL_VOLTAGE_REGISTERS: Final = (37022, 37023)

# "Feed Power" enable + limit (official GoodWe EMS protocol). The limit has to be
# greater than 0, otherwise the inverter refuses to export and the discharge
# windows only cover the house load instead of feeding the grid.
EXPORT_ENABLE_REGISTER: Final = 47509
EXPORT_LIMIT_REGISTER: Final = 47510
EXPORT_ENABLED: Final = 1

# The four "Eco Mode" / Time-of-Use windows (ARM firmware < 19, 8-byte layout).
WINDOW_BASES: Final = {1: 47515, 2: 47519, 3: 47523, 4: 47527}
WINDOWS: Final = tuple(WINDOW_BASES)

#: Day names in the inverter's bit order. The GoodWe "Work Week" register
#: (e.g. 47518) documents its low byte as "0~6bit means Sunday~Saturday", so
#: bit 0 is Sunday and bit 6 is Saturday. OpenEMS and the ``goodwe`` library
#: use the same order.
DAY_NAMES: Final = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]
ALL_DAYS_MASK: Final = 0x7F
#: Monday..Friday = bits 1..5.
WEEKDAY_MASK: Final = 0x3E
#: Saturday (bit 6) plus Sunday (bit 0).
WEEKEND_MASK: Final = 0x41
