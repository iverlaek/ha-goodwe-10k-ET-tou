"""Number entities: window power and the planner's condition settings."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_BATTERY_CAPACITY_KWH,
    CONF_CALIBRATION_CAP_PERCENT,
    CONF_BATTERY_CHARGE_KW,
    CONF_BATTERY_COUNT,
    CONF_BATTERY_DISCHARGE_KW,
    CONF_BATTERY_COST_PER_KWH,
    CONF_BATTERY_PHASES,
    CONF_EXPORT_HOURS,
    CONF_EXPORT_MIN_SPREAD,
    CONF_FIXED_PRICE,
    CONF_TARGET_SOC,
    CONF_EXPORT_FEE_PER_KWH,
    CONF_IMPORT_FEE_PER_KWH,
    CONF_EXPORT_FEE_PER_KWH,
    CONF_SELL_FEE_PER_KWH,
    CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH,
    CONF_ENERGY_TAX_THIS_YEAR_PER_KWH,
    CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH,
    CONF_VAT_PERCENT,
    CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH,
    CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH,
    CONF_SELL_FEE_NEXT_YEAR_PER_KWH,
    CONF_NETWORK_MONTHLY_EUR,
    CONF_SUPPLIER_MONTHLY_EUR,
    CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR,
    CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR,
    CONF_SYSTEMBEHEER_PER_DAY_EUR,
    CONF_VASTE_LEVERING_PER_MONTH_EUR,
    CONF_VERMINDERING_EB_PER_DAY_EUR,
    CONF_GRID_LIMIT_KW,
    CONF_INVERTER_CHARGE_KW,
    CONF_INVERTER_COUNT,
    CONF_INVERTER_DISCHARGE_KW,
    CONF_INVERTER_RATED_KW,
    CONF_KW_PER_PERCENT,
    CONF_PROFILE_DAYS,
    CONF_RTE,
    DOMAIN,
    WINDOWS,
)
from .coordinator import GoodweTouCoordinator
from .entity import GoodweTouEntity

#: key, entity-id suffix, name, icon, unit, min, max, step. The suffix and key
#: are pinned: older installs left these entity ids in the registry, and the
#: planner card still reads them by id.
SETTINGS = (
    (
        CONF_EXPORT_MIN_SPREAD,
        "export_min_spread",
        "Minimum export spread",
        "mdi:swap-horizontal",
        "ct/kWh",
        0,
        100,
        1,
    ),
    (
        CONF_EXPORT_HOURS,
        "export_hours",
        "Max export duration at full power (h/day)",
        "mdi:timer-outline",
        "h",
        0,
        24,
        0.25,
    ),
    (
        CONF_FIXED_PRICE,
        "fixed_price_kwh",
        "Fixed comparison price (graph threshold)",
        "mdi:palette",
        "€/kWh",
        -1,
        2,
        0.01,
    ),
    (
        CONF_TARGET_SOC,
        "target_soc",
        "Target SOC",
        "mdi:battery-charging-high",
        "%",
        0,
        100,
        1,
    ),
    (
        CONF_BATTERY_COST_PER_KWH,
        "battery_cost",
        "Battery cost",
        "mdi:cash-minus",
        "ct/kWh",
        0,
        100,
        0.5,
    ),
    (
        CONF_IMPORT_FEE_PER_KWH,
        "import_fee_per_kwh",
        "Inkoopopslag import",
        "mdi:cash-plus",
        "€/kWh",
        -1,
        1,
        0.001,
    ),
    (
        CONF_EXPORT_FEE_PER_KWH,
        "export_fee_per_kwh",
        "Exportopslag",
        "mdi:cash-plus",
        "€/kWh",
        -1,
        1,
        0.001,
    ),
    (
        CONF_SELL_FEE_PER_KWH,
        "sell_fee_per_kwh",
        "Terugleverfee",
        "mdi:cash-minus",
        "€/kWh",
        -1,
        1,
        0.001,
    ),
    (
        CONF_POST_SALDERING_EXPORT_ADJUSTMENT_PER_KWH,
        "post_saldering_export_adjustment_per_kwh",
        "Exportcorrectie na saldering",
        "mdi:swap-horizontal",
        "€/kWh",
        -2,
        2,
        0.001,
    ),
    (
        CONF_ENERGY_TAX_THIS_YEAR_PER_KWH,
        "energy_tax_this_year_per_kwh",
        "Energiebelasting huidig",
        "mdi:bank",
        "€/kWh",
        0,
        2,
        0.001,
    ),
    (
        CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH,
        "energy_tax_next_year_per_kwh",
        "Energiebelasting nieuw",
        "mdi:bank-outline",
        "€/kWh",
        0,
        2,
        0.001,
    ),
    (
        CONF_VAT_PERCENT,
        "vat_percent",
        "BTW op energiebelasting (%)",
        "mdi:percent",
        "%",
        0,
        50,
        0.1,
    ),
    (
        CONF_NETWORK_MONTHLY_EUR,
        "network_monthly_eur",
        "Netwerkkosten per maand",
        "mdi:transmission-tower",
        "€/mo",
        0,
        500,
        0.01,
    ),
    (
        CONF_SUPPLIER_MONTHLY_EUR,
        "supplier_monthly_eur",
        "Leverancierskosten per maand",
        "mdi:factory",
        "€/mo",
        0,
        500,
        0.01,
    ),
    (
        CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH,
        "import_fee_next_year_per_kwh",
        "Inkoopopslag import (nieuw)",
        "mdi:cash-plus",
        "€/kWh",
        -1,
        1,
        0.001,
    ),
    (
        CONF_EXPORT_FEE_NEXT_YEAR_PER_KWH,
        "export_fee_next_year_per_kwh",
        "Exportopslag (nieuw)",
        "mdi:cash-plus",
        "€/kWh",
        -1,
        1,
        0.001,
    ),
    (
        CONF_SELL_FEE_NEXT_YEAR_PER_KWH,
        "sell_fee_next_year_per_kwh",
        "Terugleverfee (nieuw)",
        "mdi:cash-minus",
        "€/kWh",
        -1,
        1,
        0.001,
    ),
    (
        CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR,
        "network_monthly_next_year_eur",
        "Netwerkkosten per maand (nieuw)",
        "mdi:transmission-tower",
        "€/mo",
        0,
        500,
        0.01,
    ),
    (
        CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR,
        "supplier_monthly_next_year_eur",
        "Leverancierskosten per maand (nieuw)",
        "mdi:factory",
        "€/mo",
        0,
        500,
        0.01,
    ),
    (
        CONF_SYSTEMBEHEER_PER_DAY_EUR,
        "systembeheer_per_day_eur",
        "Systeembeheerkosten per dag",
        "mdi:transmission-tower",
        "€/dag",
        -10,
        20,
        0.001,
    ),
    (
        CONF_VASTE_LEVERING_PER_MONTH_EUR,
        "vaste_levering_per_month_eur",
        "Vaste leveringskosten per maand",
        "mdi:cash",
        "€/maand",
        -50,
        200,
        0.01,
    ),
    (
        CONF_VERMINDERING_EB_PER_DAY_EUR,
        "vermindering_eb_per_day_eur",
        "Vermindering energiebelasting per dag",
        "mdi:bank-minus",
        "€/dag",
        -20,
        20,
        0.001,
    ),
    (
        CONF_RTE,
        "rte",
        "Batterijrendement (RTE)",
        "mdi:percent",
        PERCENTAGE,
        10,
        100,
        1,
    ),
    (
        CONF_KW_PER_PERCENT,
        "charge_control_kw_per_percent",
        "kW per 1% venstervermogen",
        "mdi:flash",
        UnitOfPower.KILO_WATT,
        0.01,
        1,
        0.01,
    ),

    (
        CONF_GRID_LIMIT_KW,
        "grid_limit_kw",
        "Aansluitlimiet net (kW)",
        "mdi:transmission-tower",
        UnitOfPower.KILO_WATT,
        1,
        100,
        0.25,
    ),
    (
        CONF_INVERTER_COUNT,
        "inverter_count",
        "Aantal omvormers",
        "mdi:solar-power",
        None,
        1,
        8,
        1,
    ),
    (
        CONF_INVERTER_RATED_KW,
        "inverter_rated_kw",
        "Omvormer vermogen (kW, 100%)",
        "mdi:solar-power",
        UnitOfPower.KILO_WATT,
        1,
        50,
        0.1,
    ),
    (
        CONF_CALIBRATION_CAP_PERCENT,
        "charge_control_cap_percent",
        "Bruikbaar omvormervermogen laden/ontladen (%)",
        "mdi:battery-arrow-up-down",
        PERCENTAGE,
        1,
        100,
        1,
    ),
    (
        CONF_INVERTER_CHARGE_KW,
        "inverter_charge_kw",
        "Max. laadvermogen omvormer",
        "mdi:battery-arrow-down",
        UnitOfPower.KILO_WATT,
        0.1,
        50,
        0.1,
    ),
    (
        CONF_INVERTER_DISCHARGE_KW,
        "inverter_discharge_kw",
        "Max. ontlaadvermogen omvormer",
        "mdi:battery-arrow-up",
        UnitOfPower.KILO_WATT,
        0.1,
        50,
        0.1,
    ),
    (
        CONF_BATTERY_COUNT,
        "battery_count",
        "Aantal batterijen",
        "mdi:battery-multiple",
        None,
        1,
        16,
        1,
    ),
    (
        CONF_BATTERY_CAPACITY_KWH,
        "battery_capacity_kwh",
        "Capaciteit per batterij",
        "mdi:battery-high",
        "kWh",
        0.5,
        100,
        0.5,
    ),
    (
        CONF_BATTERY_CHARGE_KW,
        "battery_charge_kw",
        "Max. laadvermogen per batterij",
        "mdi:battery-plus",
        UnitOfPower.KILO_WATT,
        0.1,
        50,
        0.1,
    ),
    (
        CONF_BATTERY_DISCHARGE_KW,
        "battery_discharge_kw",
        "Max. ontlaadvermogen per batterij",
        "mdi:battery-minus",
        UnitOfPower.KILO_WATT,
        0.1,
        50,
        0.1,
    ),
    (
        CONF_BATTERY_PHASES,
        "battery_phases",
        "Aantal fasen",
        "mdi:transmission-tower",
        None,
        1,
        3,
        1,
    ),
    (
        CONF_PROFILE_DAYS,
        "profile_days",
        "Dagen historie profielen (0=onbeperkt)",
        "mdi:calendar-range",
        "dagen",
        0,
        3650,
        1,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: GoodweTouCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(TouPowerEntity(coordinator, number) for number in WINDOWS)
    async_add_entities(SettingNumberEntity(coordinator, *setting) for setting in SETTINGS)


class TouPowerEntity(GoodweTouEntity, NumberEntity):
    """Signed charge/discharge power of one Time-of-Use window.

    The value is a signed percentage: ``-100`` charges at full power, ``0``
    disables the window and ``+100`` discharges at full power.
    """

    _attr_native_min_value = -100
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: GoodweTouCoordinator, window: int) -> None:
        super().__init__(
            coordinator,
            f"w{window}_power",
            None,
            "mdi:battery-charging",
            domain="number",
            object_id=f"window_{window}_power",
            translation_key="window_power",
        )
        self._window = window
        self._attr_translation_placeholders = {"n": str(window)}

    @property
    def native_value(self) -> float | None:
        window = self.coordinator.data["windows"].get(self._window)
        return float(window.signed_power) if window else None

    @property
    def icon(self) -> str:
        value = self.native_value or 0
        if value < 0:
            return "mdi:battery-arrow-down"
        if value > 0:
            return "mdi:battery-arrow-up"
        return "mdi:battery-off-outline"

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_set_window_power(self._window, int(value))


class SettingNumberEntity(GoodweTouEntity, NumberEntity):
    """A planner condition. Changing it stages a value until Apply is pressed."""

    _attr_mode = NumberMode.BOX

    def __init__(
        self,
        coordinator: GoodweTouCoordinator,
        key: str,
        object_id: str,
        name: str,
        icon: str,
        unit: str,
        minimum: float,
        maximum: float,
        step: float,
    ) -> None:
        super().__init__(
            coordinator,
            key,
            None,
            icon,
            domain="number",
            object_id=object_id,
            translation_key=object_id,
        )
        self._key = key
        self._attr_native_unit_of_measurement = unit
        self._attr_native_min_value = minimum
        self._attr_native_max_value = maximum
        self._attr_native_step = step

    @property
    def native_value(self) -> float:
        value = self.coordinator.setting_value(self._key)
        return float(value)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_stage_setting(self._key, float(value))
