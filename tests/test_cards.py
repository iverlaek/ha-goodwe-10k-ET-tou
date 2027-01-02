"""Consistency checks for the bundled Lovelace cards.

These are plain file checks (no Home Assistant needed): every card's
``CARD_VERSION`` must match the integration version, and the power card must
keep the defaults the README documents.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1]
_WWW = _ROOT / "custom_components" / "goodwe_tou" / "www"
_MANIFEST = _ROOT / "custom_components" / "goodwe_tou" / "manifest.json"

_CARDS = {
    "goodwe-tou-card.js": "goodwe-tou-card",
    "goodwe-tou-planner-card.js": "goodwe-tou-planner-card",
    "goodwe-tou-log-card.js": "goodwe-tou-log-card",
    "goodwe-tou-power-card.js": "goodwe-tou-power-card",
    "goodwe-tou-profile-card.js": "goodwe-tou-profile-card",
    "goodwe-tou-cost-card.js": "goodwe-tou-cost-card",
    "goodwe-tou-soc-card.js": "goodwe-tou-soc-card",
}


def test_soc_card_uses_reported_soc_and_full_gradient() -> None:
    text = (_WWW / "goodwe-tou-soc-card.js").read_text(encoding="utf-8")
    assert 'SOC_DEFAULT = "sensor.battery_state_of_charge"' in text
    assert "linear-gradient(90deg" in text
    assert "mdi:battery" in text


def test_planner_shows_soc_bars_on_both_columns() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'soc-${key}' in text
    assert 'expected soc for the battery at midnight (start of tomorrow)' in text
    assert 'SOC Now' in text
    assert 'expected SOC at midnight' in text
    assert '"forecast_soc"' in text
    assert 'soc_entity: this._socEntity, min_soc: Number(this._minSoc) || 0' in text
    assert 'return_response: true' in text
    assert 'this._config.soc_entity' in text


def test_planner_has_log_navigation_button() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert '<button id="more_info" type="button"><ha-icon icon="mdi:information"></ha-icon>more info about your planning decissions</button>' in text
    assert 'goodwe-tou-diagnostics' in text
    assert 'location-changed' in text


def test_auto_recalc_is_coloured_check_cross_toggle() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'class="modebtn toggle"' in text
    assert 'icon="mdi:check"' in text
    assert 'icon="mdi:close"' in text
    assert '.modebtn.toggle.on' in text
    assert '.modebtn.toggle.off' in text
    assert 'automatic recalculation of optimal prices is stopped, click again to start recalculations every 15 minutes' in text
    assert 'autoRecalcOffTitle' in text


def _version() -> str:
    return json.loads(_MANIFEST.read_text(encoding="utf-8"))["version"]


@pytest.mark.parametrize("filename", sorted(_CARDS))
def test_card_version_matches_manifest(filename: str) -> None:
    text = (_WWW / filename).read_text(encoding="utf-8")
    match = re.search(r'CARD_VERSION\s*=\s*"([^"]+)"', text)
    assert match, f"{filename} does not declare CARD_VERSION"
    assert match.group(1) == _version(), (
        f"{filename} is at {match.group(1)} but the manifest says {_version()}"
    )


@pytest.mark.parametrize("filename,element", sorted(_CARDS.items()))
def test_card_registers_its_element(filename: str, element: str) -> None:
    text = (_WWW / filename).read_text(encoding="utf-8")
    assert f'customElements.define("{element}"' in text


def test_overview_card_has_4h_gridlines_and_hover() -> None:
    text = (_WWW / "goodwe-tou-card.js").read_text(encoding="utf-8")
    # A vertical gridline every four hours on the SoC graph.
    assert "GRID_HOURS = 4" in text
    assert "_gridMoments" in text
    # Hovering shows the time and value of the nearest point.
    assert "mousemove" in text
    assert "mouseleave" in text
    assert "_updateHover" in text
    assert "tooltip" in text


def test_power_card_defaults() -> None:
    text = (_WWW / "goodwe-tou-power-card.js").read_text(encoding="utf-8")
    # The GoodWe meter reports a negative value while drawing from the grid.
    assert 'GRID_DEFAULT = "sensor.meter_active_power_total"' in text
    assert "invert_grid" in text
    # SOC ring, and the two smaller circles for temperature and voltage.
    assert "sensor.battery_state_of_charge" in text
    assert "sensor.battery_min_cell_temperature" in text
    assert "sensor.battery_max_cell_voltage" in text
    # The big circle is 50% larger than the small ones.
    small = re.search(r"const SMALL = (\d+);", text)
    big = re.search(r"const BIG = (\d+);", text)
    assert small and big
    assert int(big.group(1)) == int(small.group(1)) * 3 // 2


def test_profile_card_reads_the_profile_service() -> None:
    text = (_WWW / "goodwe-tou-profile-card.js").read_text(encoding="utf-8")
    # The profile is fetched through the integration's own service.
    assert '"get_profile"' in text
    # The refresh trigger is the profile sensor (`<prefix>_verbruiksprofiel`).
    assert "_verbruiksprofiel" in text
    # All three curves are drawn (the duck curve).
    assert "loadline" in text
    assert "importline" in text
    assert "exportline" in text
    # Hovering shows the three values at the nearest quarter hour.
    assert "mousemove" in text
    assert "_updateHover" in text
    assert "tooltip" in text


def test_planner_card_has_price_graph_hover() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    # The price graph is drawn per quarter hour.
    assert "pbar" in text
    assert "_renderPrices" in text
    # Hovering shows the price at the nearest quarter hour, with a crosshair.
    assert "mousemove" in text
    assert "mouseleave" in text
    assert "_updatePriceHover" in text
    assert "crosshair" in text
    assert "tooltip" in text


def test_planner_card_names_calculation_and_confirms_apply() -> None:
    """The calculator is not labelled as a writer; Apply shows three checks."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'calc: "Calculate cheapest hours"' in text
    assert 'calc: "Set cheapest hours"' not in text
    assert 'id="applyChecks"' in text
    assert '"✓ ✓ ✓"' in text


def test_planner_legend_toggles_all_planning_panels() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'class="graph-legend"' in text
    for series in ("price", "house", "pv", "gas", "soc"):
        assert f'data-series="${{key}}"' in text
        assert series in text
    assert "_setSeriesVisible" in text
    assert "_refreshLegendPlots" in text
    assert "goodwe-tou-planner-legend" in text
    assert "_seriesVisible(" in text


def test_language_examples_and_titles() -> None:
    examples = _ROOT / "examples"
    expected = {
        "nl": ["Laadplanning met day-ahead stroomprijzen", "Energiekosten", "Elektriciteitskosten", "GoodWe Time-of-Use-optimalisatie"],
        "en": ["Charge planning using day-ahead electricity prices", "Energy costs", "Electricity costs", "GoodWe Time-of-Use optimisation"],
        "de": ["Ladeplanung mit Day-Ahead-Strompreisen", "Energiekosten", "Stromkosten", "GoodWe Time-of-Use-Optimierung"],
    }
    for lang, titles in expected.items():
        html = (examples / f"dashboard-cards-{lang}.html").read_text(encoding="utf-8")
        yaml_text = (examples / f"dashboard-cards-{lang}.yaml").read_text(encoding="utf-8")
        for title in titles:
            assert title in html
            assert title in yaml_text
    planner = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "out + \" (day ahead)\"" not in planner
    energy = (_WWW / "goodwe-tou-energy-cost-card.js").read_text(encoding="utf-8")
    assert "energyCostTitle" in energy
    assert "this._langOverride" in energy
    savings = (_WWW / "goodwe-tou-savings-card.js").read_text(encoding="utf-8")
    assert "this._langOverride" in savings


def test_today_soc_bar_and_battery_voltage_indicators() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'id="soc-bar-today"' in text
    assert "prices.has-socbar" in text
    assert 'class="soc-popup"' in text
    assert 'id="bvolt-today"' in text
    assert "battery_min_cell_voltage" in text
    assert "battery_max_cell_voltage" in text
    assert "estimatedSoc" in text
    assert "const lowDangerV = 3.00" in text
    assert "const lowWarnV = 3.10" in text
    assert "highDangerV" in text
    assert "tempCold" in text and "tempHot" in text
    assert "minT < 10" in text
    assert "maxT >= 45" in text
    assert 'id="soc-${key}"' not in text
    assert 'id="bvolt-${key}"' not in text
    assert "if (this._offsetForKey(this._plan) <= 1) {" in text
    assert 'forecastOnly ? "" : `<div class="yaxis right" id="yaxis-soc-${key}"></div>`' in text


def test_predicted_prices_are_grey_and_official_days_are_colored() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "socAdjust" not in text
    assert "Adjusted SOC (actual minus danger-zone delta)" not in text
    assert "predicted: true" in text
    assert "slot.predicted" in text
    assert "predictedDay" in text
    assert "var(--disabled-color, #9e9e9e)" in text
    assert "predicted-prices" in text


def test_add_scheme_popup_positions_at_cursor() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "#addSchemeModal { position: fixed" in text
    assert "pointerEvent.clientX" in text
    assert "pointerEvent.clientY" in text
    assert "this._openAddSchemeModal(this._plan, startMin, event)" in text
    assert "this._openAddSchemeModal(planKey, idx * 15, e)" in text


def test_gas_split_is_rendered_on_three_cards() -> None:
    planner = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    energy = (_WWW / "goodwe-tou-energy-cost-card.js").read_text(encoding="utf-8")
    savings = (_WWW / "goodwe-tou-savings-card.js").read_text(encoding="utf-8")
    for text in (planner, energy, savings):
        assert "hotwater_m3" in text or "gasHotwaterM3" in text
        assert "heating_m3" in text or "gasHeatingM3" in text
        assert "water_m3" in text or "gasWaterM3" in text


def test_planner_card_reads_conditions_from_the_settings_entities() -> None:
    """The conditions live on Instellingen; the planner only reads and sends them."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'id="spread"' not in text
    assert 'id="battery_cost"' not in text
    assert 'id="rte"' not in text
    assert 'id="max_kw"' not in text
    assert 'read("export_min_spread", this._spreadCt)' in text
    assert "export_min_spread: this._spreadCt / 100" in text
    assert "spread_ct" in text


def test_planner_card_has_side_by_side_planning_buttons() -> None:
    """Read, calculate, compare, and write either schedule from one path."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'id="auto_recalc"' in text
    assert 'id="auto_eco"' not in text
    assert 'id="manual"' not in text
    assert 'id="read"' in text
    assert 'id="calc"' in text
    assert 'id="apply"' in text
    assert 'id="apply_opt"' in text
    assert 'id="compare"' in text
    assert 'id="reason"' in text
    assert 'id="reasonModal"' in text  # optional remark asked after Apply
    # Calculation fills both days' editable rows; only the apply buttons write to HA.
    assert "this._optimized = { windows, tomorrow: { windows: tomorrowWindows } };" in text
    assert "this._withPlan(\"today\", () => this._applyPlan(windows))" in text
    assert "this._withPlan(\"tomorrow\", () => this._applyPlan(tomorrowWindows))" in text
    assert "this._compareWindows(this._currentWindows, optimum)" in text
    assert "this._estimateCost(this._currentWindows)" in text
    assert "this._estimateCost(optimum)" in text


def test_planner_card_shows_two_fixed_days_and_stages_tomorrow() -> None:
    """Today and tomorrow are fixed columns; only today can be written now."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert '["today", "tomorrow"]' in text
    assert 'id="head-${key}"' in text
    assert 'querySelector(`#head-${key}`)' in text
    assert "tomorrowColumn: \"Tomorrow\"" in text
    assert "predicted: \"predicted prices\"" in text
    assert "this._plans[key].plotEl" in text
    assert 'this._withPlan(key, () => this._onPriceMove(event))' in text
    assert '"goodwe_tou", "stage_tomorrow"' in text
    assert "this._dayStart()" in text
    assert "id=\"week\"" not in text
    assert "daysBtn" not in text
    assert "chips" not in text


def test_planner_card_draws_tomorrow_prices_above_tomorrow() -> None:
    """A weekday wrap must not put tomorrow's chart on the same day last week."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "this._dayOffset = key === \"today\" ? 0 : 1;" in text
    assert "addDays(startOfDay(this._now || new Date()), this._dayOffset)" in text
    assert "id=\"prices-${key}\"" in text
    assert ".plan {" in text and "border-radius: 12px" in text


def test_planner_card_offers_self_consumption_as_the_fourth_mode() -> None:
    """A zero-power window is self consumption, not a hidden fifth state."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'const MODES = ["charge", "discharge", "pause", "general"];' in text
    assert 'selfConsumption: "zelfverbruik"' in text
    assert 'selfConsumption: "self consumption"' in text
    assert 'seg.mode === "general"' in text
    assert "MODES[(MODES.indexOf(seg.mode) + 1) % MODES.length]" in text


def test_planner_card_costs_through_tomorrow_midnight() -> None:
    """The comparison prices the whole horizon, not just the current day."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    estimate = text.split("_estimateCost(windows) {")[1].split("_renderModes() {")[0]
    assert "limit.setDate(limit.getDate() + 1);" in estimate
    assert "limit.setHours(23, 59, 59, 999);" in estimate
    assert "if (slot.t > limit) break;" in estimate


def test_planner_card_labels_a_trickle_charge_as_pause() -> None:
    """A 1% hold is a battery pause in the UI, not a cheap charging window."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'pause: "pauze"' in text
    assert 'pause: "pause"' in text
    assert "PAUSE_MAX_PCT = 2" in text
    assert '.band .slot.charge {' in text
    assert 'button.mode.pause {' in text
    assert '-signed <= PAUSE_MAX_PCT ? "pause" : "charge"' in text
    assert '-power <= PAUSE_MAX_PCT ? "pause" : "charge"' in text
    assert 'reason.mode === "charge"' in text
    assert ': "pause";' in text


def test_overview_card_labels_a_trickle_charge_as_pause() -> None:
    """The week overview agrees with the planner about pause windows."""
    text = (_WWW / "goodwe-tou-card.js").read_text(encoding="utf-8")
    assert 'powerPause: (pct) => `${pct}% pauze`' in text
    assert 'powerPause: (pct) => `${pct}% pause`' in text
    assert "PAUSE_MAX_PCT = 2" in text
    assert '-signed <= PAUSE_MAX_PCT ? "pause" : "charge"' in text
    assert 'window.mode === "pause"' in text


def test_log_card_labels_a_trickle_charge_as_pause() -> None:
    """The activity log calls a 1% charge a pause as well."""
    text = (_WWW / "goodwe-tou-log-card.js").read_text(encoding="utf-8")
    assert 'pause: "pauze"' in text
    assert 'pause: "pause"' in text
    assert "PAUSE_MAX_PCT = 2" in text
    assert '-n <= PAUSE_MAX_PCT) return this._t("powerPause", n)' in text
    assert '-n <= PAUSE_MAX_PCT) return this._t("pause")' in text
    assert "max-height: 840px" in text


def test_cost_card_prices_the_p1_meter_and_listens_for_planner_edits() -> None:
    """The cost card reads the P1 totals and reacts to the planner's edits."""
    text = (_WWW / "goodwe-tou-cost-card.js").read_text(encoding="utf-8")
    assert 'IMPORT_DEFAULT = "sensor.p1_meter_energy_import"' in text
    assert 'EXPORT_DEFAULT = "sensor.p1_meter_energy_export"' in text
    assert "recorder/statistics_during_period" in text
    assert "goodwe-tou-windows-changed" in text
    # Green check for a cheaper change, red cross for a more expensive one.
    assert '"✓"' in text
    assert '"✗"' in text
    assert 'better: "{delta} goedkoper"' in text
    assert 'worse: "{delta} duurder"' in text


def test_cost_card_waits_for_the_inverter() -> None:
    """A dead inverter gets the exact warning and a red hourglass, no trend."""
    text = (_WWW / "goodwe-tou-cost-card.js").read_text(encoding="utf-8")
    assert "Inverter unavailable, waiting for the inverter to come back again" in text
    assert "_inverterUnavailable" in text
    assert 'id="inverterAlert"' in text
    assert 'class="inverter-wait"' in text


def test_cost_card_uses_only_the_p1_meter_for_energy() -> None:
    """Import/export always come from the P1 totals or their tariff children."""
    text = (_WWW / "goodwe-tou-cost-card.js").read_text(encoding="utf-8")
    # The inverter's own today counters must never drive the cost.
    assert "today_energy_import" not in text
    assert "today_energy_export" not in text
    assert "_energyFromTodayCounters" not in text
    # A total that has no statistics can be rebuilt from high/low tariffs.
    assert 'TARIFF_SUFFIXES = ["tariff_1", "tariff_2"]' in text
    assert "_sideKwh" in text
    assert "_energyStatisticIds" in text
    # Last resort is the P1 lifetime total minus its midnight history value.
    assert "history/history_during_period" in text
    assert "_energyFromP1Totals" in text


def test_cost_card_prices_imports_all_in_and_exports_wholesale() -> None:
    """Taxes and fees are added to imports, not earned back on exports."""
    text = (_WWW / "goodwe-tou-cost-card.js").read_text(encoding="utf-8")
    assert "all_in_price_entity" in text
    assert "all_in_average_entity" in text
    assert "import_price_adder" in text
    assert "_importPriceAt" in text
    assert "_exportPriceAt" in text
    assert "importAdder" in text
    # Priced all-in when the Tibber forecast exists, else market + adder.
    assert "this._priceAt(date) + this.importAdder()" in text
    assert "return this._priceAt(date);" in text
    assert 'taxes: "incl. {value}/kWh heffingen"' in text
    assert 'taxes: "incl. {value}/kWh taxes & fees"' in text


def test_planner_card_notifies_the_cost_card_of_window_edits() -> None:
    """Planner edits are visible to the cost card before Toepassen."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "_notifyCostCard" in text
    assert "goodwe-tou-windows-changed" in text
    assert "CustomEvent" in text


def test_dashboard_opens_with_the_cost_card() -> None:
    """The example dashboard puts the cost card first."""
    text = (_ROOT / "dashboards" / "goodwe_tou.yaml").read_text(encoding="utf-8")
    cost_at = text.index("custom:goodwe-tou-cost-card")
    overview_at = text.index("custom:goodwe-tou-card", cost_at)
    assert cost_at < overview_at
    first_card = text.index("cards:")
    assert text.index("custom:goodwe-tou-cost-card", first_card) < text.index(
        "custom:goodwe-tou-card", first_card
    )
    # The cost card prices imports all-in; the solar bar reads P1 history.
    assert "all_in_average_entity: sensor.akkerv5_electricity_price" in text
    assert "import_history_entity: sensor.p1_meter_energy_import" in text
    assert "export_history_entity: sensor.p1_meter_energy_export" in text
    assert "today_import_entity" not in text
    assert "import_history_entity: sensor.today_energy_import" not in text


def test_cost_card_shows_large_battery_and_grid_direction_symbols() -> None:
    """The cost card has a battery and a grid symbol whose colour is the state."""
    text = (_WWW / "goodwe-tou-cost-card.js").read_text(encoding="utf-8")
    assert 'BATTERY_POWER_DEFAULT = "sensor.battery_power"' in text
    assert 'GRID_POWER_DEFAULT = "sensor.meter_active_power_total"' in text
    assert "_powerInfo" in text
    assert "invert_grid" in text
    assert "power_idle_w" in text
    # Battery: grey idle, red charging, green discharging.
    assert ".ico.battery.charge { color: #dc2626; }" in text
    assert ".ico.battery.discharge { color: #16a34a; }" in text
    # Grid: grey idle, purple importing, blue exporting.
    assert ".ico.grid.import { color: #9333ea; }" in text
    assert ".ico.grid.export { color: #2563eb; }" in text
    assert "idle { color: var(--disabled-text-color" in text
    # All three languages name the states.
    for key in ("batCharge", "batDischarge", "gridImport", "gridExport"):
        assert text.count(f"{key}:") == 3, f"{key} must exist in nl, en and de"
    # A battery fill follows the state of charge.
    assert 'id="batFill"' in text
    assert "battery_state_of_charge" in text
    # Named placeholders in the translations are filled in by _t().
    assert "value.replace(/\\{(\\w+)\\}/g" in text
    assert "usedSub.textContent" in text


def test_planner_card_shows_write_is_blocked() -> None:
    """The restored block_write switch relabels and disables both write buttons."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert '_writeBlocked()' in text
    assert '_entity("switch", "block_write")' in text
    assert 'blocked ? "write is blocked"' in text
    assert 'manual.disabled = blocked' in text
    assert 'opt.disabled = blocked' in text


def test_planner_card_shows_eco_message_for_an_empty_optimum() -> None:
    """An empty calculation says why in the comparison, not only in the notes."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert (
        'optimized.length\n      ? this._formatWindowList(optimized)\n'
        '      : "24 hour self consumption mode";'
    ) in text
    assert '24 hour self consumption mode"' in text  # also in the hint above the rows
    assert 'programmedInfo: "Programmed with the optimal schedule"' in text
    assert 'id="programmedInfo"' in text
    # An empty optimum can be applied: no "calcFirst" guard in _applyOptimized.
    apply_opt = text.split("_applyOptimized()")[1].split("_applyChecks(")[0]
    assert 'this._t("calcFirst")' not in apply_opt


def test_planner_card_marks_and_caps_forced_balancing_charge() -> None:
    """Balance windows show the forced label and respect battery capacity."""
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "Balancing needed, forced charging" in text
    assert "attrs.cell_balance_active" in text
    assert "remainingChargeKwh" in text
    assert "battery capacity-capped for BMS balancing" in text
    assert "#34d5eb" in text
    assert "forcedBlockTitle" in text
    assert "_moveBlockBounds" in text
    assert "_forcedEditBlocked" in text
    assert "BMS · fixed" in text


def test_energy_cost_card_shows_soc_band_between_bms_and_adjusted() -> None:
    text = (_WWW / "goodwe-tou-energy-cost-card.js").read_text(encoding="utf-8")
    assert "brown band between real and adjusted" in text
    assert "socDelta" in text
    assert "projAdjPts" in text
    assert "projAdjD" in text
    assert "fill=\"rgba(121,85,72,0.28)\"" in text


def test_tooltip_next_year_only_when_a_next_tax_profile_exists() -> None:
    for name in ("goodwe-tou-planner-card.js", "goodwe-tou-planner-72h-card.js"):
        text = (_WWW / name).read_text(encoding="utf-8")
        assert "next_year_available === true" in text
        assert "pr.nextAvailable ? `Next year (from ${pr.nextDisplayDate})" in text
        assert "This year (${pr.currentYear" in text


def test_tooltip_hides_stale_post_saldering_line() -> None:
    for name in ("goodwe-tou-planner-card.js", "goodwe-tou-planner-72h-card.js"):
        text = (_WWW / name).read_text(encoding="utf-8")
        assert "pr.salderingActive || Math.abs(Number(pr.postAdjRaw || 0)) > 1e-9" in text


def test_pause_window_shows_its_reason_in_schedule_row() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "_windowReasonText(" in text
    assert 'seg.mode === "pause"' in text
    assert "pauseReasonFallback" in text
    assert "r.costEl.classList.add(\"reason\")" in text


def test_planner_title_uses_compact_heading_and_info_lines() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "title-block" in text
    assert "title-info-line" in text
    assert 'id="title_info"' in text
    assert "titleShort" in text
    assert "titleInfo" in text


def test_card_titles_strip_duplicate_day_ahead_suffix() -> None:
    www = _WWW
    for name in (
        "goodwe-tou-card.js",
        "goodwe-tou-planner-card.js",
        "goodwe-tou-planner-72h-card.js",
        "goodwe-tou-energy-cost-card.js",
        "goodwe-tou-log-card.js",
        "goodwe-tou-soc-card.js",
    ):
        text = (www / name).read_text(encoding="utf-8")
        assert "normalizeCardTitle" in text
    texts = (www / "goodwe-tou-texts.js").read_text(encoding="utf-8")
    assert " (Day Ahead)" not in texts


def test_single_test_button_opens_test_modal() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    block = text[text.index('class="actions test-actions"'):]
    assert 'id="test"' in block
    assert 'id="test_today"' not in text
    assert 'id="test_tomorrow"' not in text
    assert '.actions.test-actions { margin-top: 8px; flex-wrap: nowrap; }' in text


def test_write_to_inverter_sits_next_to_calculate_cheapest_hours() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    start = text.index('id="calc" type="button"')
    apply_pos = text.index('id="apply" type="button"', start)
    addmenu_pos = text.index('id="addmenu-${key}"', start)
    assert start < apply_pos < addmenu_pos
    actions = text[text.index('<div class="actions">'):text.index('<div class="actions test-actions">')]
    assert 'id="apply"' not in actions
    assert '.addbtn.applybtn.primary' in text


def test_calculate_button_is_only_blue_when_inputs_changed() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert ".addbtn.calcbtn { margin-left: 8px; background: var(--secondary-background-color);" in text
    assert ".addbtn.calcbtn.primary { background: var(--primary-color);" in text
    assert "_refreshCalcDirty()" in text
    assert "_markCalculated()" in text
    assert "btn.classList.toggle(\"primary\", need)" in text


def test_test_today_tomorrow_modal_has_multi_day_peak_span_simulation() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert 'id="testPeakDay"' in text
    assert 'id="testPeakStart"' in text
    assert 'id="testPeakEnd"' in text
    assert 'id="testPeakFactor"' in text
    assert 'min="-10" max="10"' in text
    assert "test_peak_simulations" in text
    assert "day_offset" in text
    assert "testPeakRules" in text
    assert "_setPeakRule" in text
    assert "_spanFactor" in text
    assert "factor: 1" in text
    assert "this._priceSlots = this._simulatePeakPrices(this._rawPriceSlots)" in text
    assert "activeRules" in text
    assert "factor !== 1" in text


def test_legend_has_visible_panel_count_selector_right_side() -> None:
    text = (_WWW / "goodwe-tou-planner-card.js").read_text(encoding="utf-8")
    assert "VISIBLE_PANELS_STORAGE_KEY" in text
    assert 'id="visible_panel_count"' in text
    assert ".graph-legend .visible-panels-wrap { margin-left: auto;" in text
    assert "_panelVisibleByCount(" in text
    assert "_applyPanelVisibility()" in text
    assert "selecting 2 shows today and tomorrow" not in text  # tooltip wording is localized
