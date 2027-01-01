"""Planner tooltip tax-year logic: only show next year when a profile exists."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.const import (
    CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH,
    CONF_ENERGY_TAX_THIS_YEAR_PER_KWH,
    CONF_IMPORT_FEE_PER_KWH,
    CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH,
    CONF_NETWORK_MONTHLY_EUR,
    CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR,
    CONF_PRICING_SWITCHOVER_DATE,
    CONF_SELL_FEE_PER_KWH,
    CONF_SELL_FEE_NEXT_YEAR_PER_KWH,
    CONF_SUPPLIER_MONTHLY_EUR,
    CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR,
)


def _coordinator(options, tmp_path):
    coord = object.__new__(GoodweTouCoordinator)
    coord._settings = {}
    coord.config_entry = SimpleNamespace(options=dict(options), data={})
    coord.hass = SimpleNamespace(
        config=SimpleNamespace(path=lambda *parts: str(tmp_path.joinpath(*parts)))
    )
    return coord


def _options():
    return {
        CONF_PRICING_SWITCHOVER_DATE: "2027-01-01",
        CONF_IMPORT_FEE_PER_KWH: 0.0205,
        CONF_SELL_FEE_PER_KWH: 0.0205,
        CONF_NETWORK_MONTHLY_EUR: 39.66,
        CONF_SUPPLIER_MONTHLY_EUR: 6.99,
        CONF_ENERGY_TAX_THIS_YEAR_PER_KWH: 0.0916,
        CONF_ENERGY_TAX_NEXT_YEAR_PER_KWH: 0.0916,
        CONF_IMPORT_FEE_NEXT_YEAR_PER_KWH: 0.0205,
        CONF_SELL_FEE_NEXT_YEAR_PER_KWH: 0.0205,
        CONF_NETWORK_MONTHLY_NEXT_YEAR_EUR: 45.85,
        CONF_SUPPLIER_MONTHLY_NEXT_YEAR_EUR: 6.99,
    }


def test_current_year_uses_active_tariff_and_hides_missing_next_year(tmp_path):
    (tmp_path / "goodwe_tou_tariffs" / "taxes").mkdir(parents=True)
    coord = _coordinator(_options(), tmp_path)
    now = dt.datetime(2027, 1, 1, 21, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))

    meta = coord._pricing_year_metadata(now)

    assert meta["current_year"] == 2027
    # The switchover (2027-01-01) has passed, so 2027 uses the active
    # next-year tariff values, not the old 2026 base values.
    assert meta["current_year_values"]["networkMonthly"] == 45.85
    assert meta["current_year_values"]["tax"] == 0.0916
    assert meta["next_year_available"] is False
    assert meta["next_year_year"] is None


def test_next_year_is_shown_only_when_a_tax_file_exists(tmp_path):
    taxes = tmp_path / "goodwe_tou_tariffs" / "taxes"
    taxes.mkdir(parents=True)
    (taxes / "nl_2028.yaml").write_text(
        "energy_tax_this_year_per_kwh: 0.1050\n"
        'pricing_switchover_date: "2028-01-01"\n',
        encoding="utf-8",
    )
    coord = _coordinator(_options(), tmp_path)
    now = dt.datetime(2027, 1, 1, 21, 0, tzinfo=dt.timezone(dt.timedelta(hours=1)))

    meta = coord._pricing_year_metadata(now)

    assert meta["next_year_available"] is True
    assert meta["next_year_year"] == 2028
    assert meta["next_year_switchover"] == "2028-01-01"
    assert meta["next_year_values"]["tax"] == 0.105


def test_tax_profiles_are_cached_and_invalidated_after_reload(tmp_path):
    taxes = tmp_path / "goodwe_tou_tariffs" / "taxes"
    taxes.mkdir(parents=True)
    (taxes / "nl_2027.yaml").write_text(
        "energy_tax_this_year_per_kwh: 0.0916\n",
        encoding="utf-8",
    )
    coord = _coordinator(_options(), tmp_path)

    first = coord._tax_profile_years()
    assert 2027 in first
    assert 2028 not in first

    (taxes / "nl_2028.yaml").write_text(
        "energy_tax_this_year_per_kwh: 0.1050\n",
        encoding="utf-8",
    )
    assert 2028 not in coord._tax_profile_years()

    coord.invalidate_tax_profile_cache()
    refreshed = coord._tax_profile_years()
    assert refreshed[2027]["tax"] == 0.0916
    assert refreshed[2028]["tax"] == 0.1050
