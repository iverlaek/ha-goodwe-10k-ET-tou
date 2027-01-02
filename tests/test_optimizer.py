"""Unit tests for the cheapest-hours planner (pure logic)."""

from __future__ import annotations

import datetime as dt

import pytest

from conftest import load

optimizer = load("optimizer")


def _slots(start: dt.datetime, count: int, step_minutes: int = 15):
    return [
        optimizer.PriceSlot(start + dt.timedelta(minutes=step_minutes * i), i / 100.0)
        for i in range(count)
    ]


def test_cost_horizon_runs_through_tomorrow_midnight():
    """The 15-minute re-check prices today *and* tomorrow's staged windows."""
    start = dt.datetime(2026, 11, 16, 0, 0, tzinfo=dt.UTC)
    slots = _slots(start, 192)
    window = optimizer.TouWindow(
        start=dt.time(0, 0), stop=dt.time(23, 59), mode="charge", power=100
    )
    today_end = start + dt.timedelta(days=1)
    both = optimizer.windows_cost([window], slots, start, battery_cost_per_kwh=0.0)
    today = optimizer.windows_cost(
        [window], slots, start, battery_cost_per_kwh=0.0, end=today_end
    )
    assert optimizer.horizon_end(start).date() == start.date() + dt.timedelta(days=1)
    assert both > today


def test_slots_from_prices_parses_and_skips_bad_items():
    slots = optimizer.slots_from_prices(
        [
            {"time": "2026-11-16T00:00:00+01:00", "price": 0.12},
            {"time": "2026-11-16T00:15:00+01:00", "price": "0.10"},
            {"time": "not-a-date", "price": 0.1},
            {"time": "2026-11-16T00:30:00+01:00"},
            {},
        ]
    )
    assert len(slots) == 2
    assert slots[0].price == 0.12
    assert slots[1].price == 0.10


def test_slots_from_prices_accepts_nordpool_shape():
    slots = optimizer.slots_from_prices(
        [
            {
                "start": "2026-11-16T00:00:00+01:00",
                "end": "2026-11-16T00:15:00+01:00",
                "value": 0.176,
            },
            {
                "start": "2026-11-16T00:15:00+01:00",
                "end": "2026-11-16T00:30:00+01:00",
                "value": 0.167,
            },
            0.15,  # bare float (Nordpool's ``today`` list) -> skipped
        ]
    )
    assert len(slots) == 2
    assert slots[0].price == 0.176
    assert slots[1].time.minute == 15


def test_plan_charges_cheap_and_discharges_expensive():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    windows = optimizer.plan_windows(
        slots,
        start,
        soc=50,
        capacity_kwh=24,
        power_kw=7,
        target_soc=100,
        min_soc=20,
    )
    assert windows, "expected a plan"
    modes = [w.mode for w in windows]
    assert "charge" in modes
    assert "discharge" in modes

    charge = [w for w in windows if w.mode == "charge"]
    discharge = [w for w in windows if w.mode == "discharge"]
    # the cheapest slots are first, the most expensive last
    assert min(w.start for w in charge) <= dt.time(2, 0)
    assert max(w.stop for w in discharge) >= dt.time(22, 0)

    # every window is day-local
    for window in windows:
        assert window.start < window.stop


def test_pv_credit_is_a_discount_not_a_reduction():
    """PV is credited against the energy the house buys, not the charge target.

    The battery must be full in the evening, when the sun is gone, so the plan
    charges to the target either way; the PV forecast only shows up as a note.
    """
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    without = optimizer.plan_windows(
        slots, start, soc=20, capacity_kwh=24, power_kw=7, pv_credit_kwh=0
    )
    with_pv = optimizer.plan_windows(
        slots, start, soc=20, capacity_kwh=24, power_kw=7, pv_credit_kwh=10
    )

    def charge_minutes(plan):
        return sum(
            (w.stop.hour * 60 + w.stop.minute) - (w.start.hour * 60 + w.start.minute)
            for w in plan
            if w.mode == "charge"
        )

    assert charge_minutes(with_pv) == charge_minutes(without)

    plan = optimizer.build_plan(
        slots, start, soc=20, capacity_kwh=24, pv_credit_kwh=10, standby_kw=0
    )
    assert any("PV-prognose" in note for note in plan.notes)


def test_full_battery_only_discharges():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    windows = optimizer.plan_windows(
        slots, start, soc=100, capacity_kwh=24, power_kw=7, target_soc=100, min_soc=20
    )
    assert windows
    assert all(w.mode == "discharge" for w in windows)


def test_empty_prices_returns_nothing():
    assert optimizer.plan_windows([], dt.datetime(2026, 11, 16), soc=50) == []


def test_plan_registers_pads_to_four():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    windows = optimizer.plan_windows(slots, start, soc=50, capacity_kwh=24, power_kw=7)
    padded = optimizer.plan_registers(windows)
    assert len(padded) == 4
    assert padded[0].mode != "off"
    for window in padded[len(windows) :]:
        assert window.mode == "off"
        assert window.days == "none"


def test_forecast_soc_follows_windows():
    day = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    windows = [
        optimizer.TouWindow(
            start=dt.time(2, 0), stop=dt.time(4, 0), mode="charge", power=100, days="mon"
        ),
        optimizer.TouWindow(
            start=dt.time(18, 0),
            stop=dt.time(20, 0),
            mode="discharge",
            power=100,
            days="mon",
        ),
    ]
    points = optimizer.forecast_soc(
        windows, day, day + dt.timedelta(days=1), soc=50, capacity_kwh=10, power_kw=5
    )
    values = dict(points)
    assert values[day] == 50
    assert values[dt.datetime(2026, 11, 16, 2, 0)] == 50
    assert values[dt.datetime(2026, 11, 16, 4, 0)] == 100  # charged to full
    assert values[dt.datetime(2026, 11, 16, 18, 0)] == 100
    assert values[dt.datetime(2026, 11, 16, 20, 0)] == 0  # discharged empty


def test_nominal_capacity_subtracts_min_soc_once():
    """A 3x10 kWh battery with a 20% floor has 24 kWh usable, not 19.2."""
    assert optimizer.DEFAULT_CAPACITY_KWH == 30
    day = dt.datetime(2026, 11, 16, 0, 0)
    windows = [
        optimizer.TouWindow(
            start=dt.time(0, 0), stop=dt.time(4, 0), mode="discharge", power=100
        )
    ]
    points = dict(
        optimizer.forecast_soc(
            windows,
            day,
            day + dt.timedelta(hours=2),
            soc=100,
            capacity_kwh=30,
            discharge_power_kw=6,
            min_soc=20,
            rte=1,
        )
    )
    # 2 h at 6 kW drains 12 kWh from a nominal 30 kWh pack: 60%, not 50%.
    assert points[day + dt.timedelta(hours=2)] == pytest.approx(60)


def test_forecast_soc_respects_days():
    day = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    window = optimizer.TouWindow(
        start=dt.time(0, 0),
        stop=dt.time(23, 59),
        mode="discharge",
        power=100,
        days="tue",
    )
    points = optimizer.forecast_soc(
        [window], day, day + dt.timedelta(days=1), soc=80, capacity_kwh=10, power_kw=5
    )
    assert all(value == 80 for _, value in points)


def test_forecast_soc_clamps_to_min_soc():
    day = dt.datetime(2026, 11, 16, 0, 0)
    window = optimizer.TouWindow(
        start=dt.time(1, 0), stop=dt.time(5, 0), mode="discharge", power=100, days="mon"
    )
    points = optimizer.forecast_soc(
        [window],
        day,
        day + dt.timedelta(hours=6),
        soc=30,
        capacity_kwh=10,
        power_kw=5,
        min_soc=20,
    )
    assert min(value for _, value in points) == 20


def test_forecast_soc_base_load_drains_the_battery():
    day = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    points = optimizer.forecast_soc(
        [],
        day,
        day + dt.timedelta(hours=2),
        soc=100,
        capacity_kwh=10,
        base_load_kw=1.0,
    )
    values = dict(points)
    # 1 kW for 2 hours on a 10 kWh battery = 20 percentage points.
    assert values[day + dt.timedelta(hours=2)] == 80


def test_build_plan_explains_every_window():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=40,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=7,
        target_soc=100,
        min_soc=20,
        export_hours=1.0,
    )
    assert plan.windows
    # One reason per planned window, in the same order as the windows.
    assert len(plan.reasons) == len(plan.windows)
    for reason in plan.reasons:
        assert reason.window >= 1
        assert reason.mode in ("charge", "discharge", "extra_charge", "protective_charge")
        assert reason.text
    # Charging and discharging both carry a human readable explanation.
    modes = {reason.mode for reason in plan.reasons}
    assert "charge" in modes or "extra_charge" in modes or "protective_charge" in modes
    assert "discharge" in modes
    assert plan.summary
    # The log field shows each note as its own paragraph.
    assert plan.paragraphs.count("\n\n") == len(plan.notes) - 1


def test_build_plan_export_cap_limits_discharge():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    capped = optimizer.build_plan(
        slots,
        start,
        soc=100,
        capacity_kwh=24,
        discharge_power_kw=7,
        min_soc=20,
        export_hours=1.0,
    )
    uncapped = optimizer.build_plan(
        slots,
        start,
        soc=100,
        capacity_kwh=24,
        discharge_power_kw=7,
        min_soc=20,
        export_hours=None,
    )

    def discharge_minutes(plan):
        return sum(
            (w.stop.hour * 60 + w.stop.minute) - (w.start.hour * 60 + w.start.minute)
            for w in plan.windows
            if w.mode == "discharge"
        )

    assert discharge_minutes(capped) <= 60
    assert discharge_minutes(capped) < discharge_minutes(uncapped)


def test_build_plan_discharges_on_today_and_tomorrow():
    """The export cap is per day, so the rest of today is planned as well.

    With a single shared budget the four most expensive quarter hours all fall on
    the expensive day, leaving today grey in the planner. A per-day budget gives
    both days their own discharge window.
    """
    start = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    prices = [0.17] * 192
    for day in (0, 96):  # an expensive block on both today and tomorrow
        for i in range(day + 68, day + 72):  # 17:00-18:00
            prices[i] = 0.425
    slots = _slots_from_prices(start, prices)
    now = start + dt.timedelta(hours=12)
    plan = optimizer.build_plan(
        slots,
        now,
        soc=100,
        capacity_kwh=24,
        discharge_power_kw=6,
        min_soc=20,
        export_hours=1.0,
    )
    discharge_days = {w.days for w in plan.windows if w.mode == "discharge"}
    assert discharge_days == {"mon", "tue"}
    # Each day is capped at the one-hour export limit.
    for day in ("mon", "tue"):
        minutes = sum(
            (w.stop.hour * 60 + w.stop.minute) - (w.start.hour * 60 + w.start.minute)
            for w in plan.windows
            if w.mode == "discharge" and w.days == day
        )
        assert minutes <= 60
    # The reason names the day it discharges on.
    assert any("dinsdag" in reason.text for reason in plan.reasons)


def test_plan_summary_names_the_day_of_each_window():
    """The plan leads with a per-day overview: "vandaag ... en morgen ..."."""
    start = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    prices = [0.17] * 192
    for day in (0, 96):  # an expensive block on both today and tomorrow
        for i in range(day + 68, day + 72):  # 17:00-18:00
            prices[i] = 0.425
    slots = _slots_from_prices(start, prices)
    now = start + dt.timedelta(hours=12)
    plan = optimizer.build_plan(
        slots,
        now,
        soc=100,
        capacity_kwh=24,
        discharge_power_kw=6,
        min_soc=20,
        export_hours=1.0,
    )
    assert "vandaag" in plan.summary
    assert "morgen" in plan.summary
    # The overview leads; the general notes follow.
    assert plan.notes[0].startswith("Geplande tijdvakken")


def test_plan_can_speak_english():
    """``build_plan(lang="en")`` produces English reasons, notes and summary."""
    start = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    prices = [0.17] * 192
    for day in (0, 96):  # an expensive block on both today and tomorrow
        for i in range(day + 68, day + 72):  # 17:00-18:00
            prices[i] = 0.425
    slots = _slots_from_prices(start, prices)
    now = start + dt.timedelta(hours=12)
    plan = optimizer.build_plan(
        slots,
        now,
        soc=100,
        capacity_kwh=24,
        discharge_power_kw=6,
        min_soc=20,
        export_hours=1.0,
        lang="en",
    )
    assert "today" in plan.summary
    assert "tomorrow" in plan.summary
    assert plan.notes[0].startswith("Window plan")
    assert not any("vandaag" in note or "morgen" in note for note in plan.notes)
    assert any("Most expensive" in reason.text for reason in plan.reasons)


def test_discharge_runs_do_not_fill_the_gap_between_peaks():
    """Two peaks with a cheap gap must stay one capped block, not be merged.

    Merging the two runs would fill the cheap hours in between and stretch the
    window past the one-hour export cap (the released 0.7.1 produced a 90-minute,
    9 kWh window this way).
    """
    start = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    prices = [0.10] * 96
    for i in range(20, 24):  # peak A: 05:00-06:00
        prices[i] = 0.40
    for i in range(28, 32):  # peak B: 07:00-08:00, a cheap hour in between
        prices[i] = 0.40
    slots = _slots_from_prices(start, prices)

    runs = optimizer._discharge_runs_per_day(
        list(enumerate(slots)),
        discharge_per_slot=1.5,
        total_energy_kwh=6.0,
        per_day_energy_kwh=6.0,
        max_runs=2,
    )

    assert len(runs) == 1
    first, last = runs[0]
    assert last - first + 1 == 4  # 60 minutes at the cap, not 12 slots


def _slots_from_prices(start: dt.datetime, prices, step_minutes: int = 15):
    return [
        optimizer.PriceSlot(start + dt.timedelta(minutes=step_minutes * i), price)
        for i, price in enumerate(prices)
    ]


def test_charging_is_skipped_when_the_spread_does_not_cover_the_losses():
    """With flat prices the round-trip losses make charging a losing deal."""
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots_from_prices(start, [0.20] * 96)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=40,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        rte=0.85,
        # Isolate the charge gate: without the export gate the battery still
        # discharges the charge it already holds.
        export_min_spread=0.0,
    )
    assert plan.windows, "the battery still discharges its existing charge"
    assert all(w.mode != "charge" for w in plan.windows)
    assert any("overgeslagen" in note for note in plan.notes)


def test_charging_is_kept_when_the_spread_beats_the_losses():
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.05] * 20 + [0.30] * 76
    slots = _slots_from_prices(start, prices)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=20,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        rte=0.85,
    )
    assert any(w.mode == "charge" for w in plan.windows)
    assert not any("overgeslagen" in note for note in plan.notes)


def test_battery_cost_makes_a_marginal_charge_unprofitable():
    """The 5 ct/kWh battery wear is added to the purchase price."""
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.20] * 20 + [0.24] * 76
    slots = _slots_from_prices(start, prices)

    def charges(battery_cost: float) -> bool:
        plan = optimizer.build_plan(
            slots,
            start,
            soc=20,
            capacity_kwh=24,
            charge_power_kw=6,
            discharge_power_kw=6,
            target_soc=100,
            min_soc=20,
            standby_kw=0.0,
            rte=1.0,
            battery_cost_per_kwh=battery_cost,
            export_min_spread=0.0,
        )
        return any(w.mode == "charge" for w in plan.windows)

    # 0.20 cheap vs 0.24 later is only a 4 ct spread: without battery cost it
    # pays off, but with the 5 ct adder the stored kWh no longer beats buying
    # later.
    assert charges(0.0)
    assert not charges(0.05)


def test_export_gate_requires_a_20_cent_spread():
    """The battery exports only when the spread over the buy price is 20 ct."""
    start = dt.datetime(2026, 11, 16, 0, 0)

    def plan_with_peak(peak: float):
        prices = [0.05] * 96
        for i in range(68, 72):  # 17:00-18:00
            prices[i] = peak
        return optimizer.build_plan(
            _slots_from_prices(start, prices),
            start,
            soc=100,
            capacity_kwh=24,
            discharge_power_kw=6,
            target_soc=100,
            min_soc=20,
            standby_kw=0.0,
            export_hours=1.0,
        )

    # Buy price 0.05 + 0.05 battery cost = 0.10, so export needs at least 0.30.
    allowed = plan_with_peak(0.36)  # 26 ct spread
    assert any(w.mode == "discharge" for w in allowed.windows)
    spread_note = next(
        note for note in allowed.notes if "Terugleveren toegestaan" in note
    )
    assert "0.260" in spread_note  # actual spread
    assert "0.20" in spread_note  # required spread

    blocked = plan_with_peak(0.28)  # 18 ct spread
    assert all(w.mode != "discharge" for w in blocked.windows)
    skipped = next(
        note for note in blocked.notes if "Terugleveren overgeslagen" in note
    )
    assert "0.180" in skipped


def test_plan_notes_explain_the_battery_cost_and_spread_in_both_languages():
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.05] * 96
    for i in range(68, 72):
        prices[i] = 0.40
    slots = _slots_from_prices(start, prices)

    def notes(lang: str) -> str:
        plan = optimizer.build_plan(
            slots,
            start,
            soc=100,
            capacity_kwh=24,
            discharge_power_kw=6,
            min_soc=20,
            standby_kw=0.0,
            export_hours=1.0,
            lang=lang,
        )
        return " ".join(plan.notes)

    nl = notes("nl")
    assert "batterijkosten" in nl and "0.050" in nl and "0.20" in nl
    assert "Terugleveren toegestaan" in nl and "0.400" in nl
    en = notes("en")
    assert "battery costs" in en and "0.050" in en and "0.20" in en
    assert "Export allowed" in en and "0.400" in en


def test_rte_sizes_the_charge_window():
    """A lossy battery needs more cheap quarter hours to reach the target."""
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.05] * 20 + [0.30] * 76
    slots = _slots_from_prices(start, prices)

    def charge_minutes(rte):
        plan = optimizer.build_plan(
            slots,
            start,
            soc=20,
            capacity_kwh=24,
            charge_power_kw=6,
            discharge_power_kw=6,
            target_soc=100,
            min_soc=20,
            standby_kw=0.0,
            rte=rte,
        )
        return sum(
            (w.stop.hour * 60 + w.stop.minute) - (w.start.hour * 60 + w.start.minute)
            for w in plan.windows
            if w.mode == "charge"
        )

    assert charge_minutes(0.85) > charge_minutes(1.0)


def test_normal_charge_windows_are_not_joined_by_pause():
    """Ordinary gaps stay in general mode: pauses are only for peak times."""
    start = dt.datetime(2027, 1, 1, 21, 0)
    prices = [
        0.08, 0.09, 0.085, 0.08, 0.081,
        0.25, 0.25,
        0.082, 0.083, 0.084, 0.086, 0.20,
        0.20, 0.20, 0.20, 0.20,
    ]
    slots = _slots_from_prices(start, prices)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=20,
        capacity_kwh=15.625,
        charge_power_kw=7,
        discharge_power_kw=7,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=[0.2] * 96,
        rte=0.95,
        battery_cost_per_kwh=0.05,
        export_hours=0,
        export_min_spread=0,
        charge_windows=2,
        discharge_windows=0,
        max_windows=56,
        end=start + dt.timedelta(hours=4),
    )
    pauses = [w for w in plan.windows if w.mode == "charge" and w.power == 1]
    assert not pauses
    assert any(reason.mode == "pause" for reason in plan.reasons) is False


def test_long_gap_between_charge_windows_is_not_filled_with_pause():
    """A long daytime gap must stay in general mode so the battery can discharge."""
    start = dt.datetime(2027, 1, 2, 0, 0)
    prices = [0.30] * 96
    for index in [*range(8, 12), *range(80, 84)]:
        prices[index] = 0.08
    slots = _slots_from_prices(start, prices)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=70,
        capacity_kwh=30,
        charge_power_kw=7,
        discharge_power_kw=7,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=[1.0] * 96,
        rte=0.95,
        battery_cost_per_kwh=0.05,
        export_hours=0,
        export_min_spread=0,
        charge_windows=2,
        discharge_windows=0,
        max_windows=56,
        end=start + dt.timedelta(days=1),
    )
    charge_windows = [w for w in plan.windows if w.mode == "charge" and w.power > 1]
    assert len(charge_windows) >= 2
    # The two charge runs are hours apart; there must be no 1% pause between them.
    pauses = [w for w in plan.windows if w.mode == "charge" and w.power == 1]
    assert not pauses
    assert any(
        w.start == dt.time(2, 0) and w.stop == dt.time(3, 0)
        for w in charge_windows
    )
    assert any(
        w.start == dt.time(20, 0) and w.stop == dt.time(20, 45)
        for w in charge_windows
    )


def test_choose_charge_picks_individual_quarters_and_skips_expensive_gap():
    """The algorithm may skip an expensive quarter between two cheap ones.

    Adjacent selected quarters stay one continuous display/programming window:
    (2, 3, 4) becomes 21:30-22:15 and (7, 8, 9, 10) becomes 22:45-23:45.
    """
    start = dt.datetime(2027, 1, 1, 21, 0)
    prices = [
        0.08, 0.09, 0.085, 0.08, 0.081,
        0.25, 0.25,
        0.082, 0.083, 0.084, 0.086, 0.20,
        0.20, 0.20, 0.20, 0.20,
    ]
    slots = _slots_from_prices(start, prices)
    choice = optimizer._choose_charge(
        list(enumerate(slots)),
        slots,
        [0.2] * 96,
        0.2,
        15,
        now=start,
        soc_kwh=0.0,
        usable_kwh=12.5,
        charge_kw=7.0,
        discharge_kw=7.0,
        rte=0.95,
        battery_cost_per_kwh=0.05,
        hold_kw=0.0,
        max_blocks=1,
    )
    chosen = set(choice.charge)
    assert 5 not in chosen and 6 not in chosen, "expensive gap is skipped"
    assert chosen == {0, 2, 3, 4, 7, 8, 9, 10}
    runs = optimizer._group_runs(choice.charge)
    assert runs == [(0, 0), (2, 4), (7, 10)]
    windows = optimizer._run_to_windows((2, 4), slots, 15, "charge", 100)
    assert len(windows) == 1
    assert windows[0].start == dt.time(21, 30)
    assert windows[0].stop == dt.time(22, 15)


def test_forecast_soc_applies_round_trip_efficiency():
    day = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    window = optimizer.TouWindow(
        start=dt.time(2, 0), stop=dt.time(3, 0), mode="charge", power=100, days="mon"
    )
    lossless = optimizer.forecast_soc(
        [window],
        day,
        day + dt.timedelta(hours=3),
        soc=50,
        capacity_kwh=10,
        power_kw=5,
        rte=1.0,
    )
    lossy = optimizer.forecast_soc(
        [window],
        day,
        day + dt.timedelta(hours=3),
        soc=50,
        capacity_kwh=10,
        power_kw=5,
        rte=0.5,
    )
    # 5 kW for 1 h = 5 kWh; half of it lands in a 10 kWh battery = +25%.
    assert dict(lossless)[day + dt.timedelta(hours=3)] == 100
    assert dict(lossy)[day + dt.timedelta(hours=3)] == 75


def test_windows_cost_counts_charge_and_discharge():
    day = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    slots = [
        optimizer.PriceSlot(day + dt.timedelta(hours=1), 0.10),
        optimizer.PriceSlot(day + dt.timedelta(hours=2), 0.30),
    ]
    windows = [
        optimizer.TouWindow(
            start=dt.time(1, 0), stop=dt.time(1, 15), mode="charge", power=100, days="mon"
        ),
        optimizer.TouWindow(
            start=dt.time(2, 0),
            stop=dt.time(2, 15),
            mode="discharge",
            power=100,
            days="mon",
        ),
    ]
    cost = optimizer.windows_cost(
        windows, slots, day, charge_power_kw=6, discharge_power_kw=7
    )
    # Charging 6 kW * 0.25 h at 0.10 + 0.05 battery cost = +0.225; discharging
    # 7 kW * 0.25 h at 0.30 = -0.525; net = -0.30.
    assert cost == pytest.approx(-0.30)


# -- measured quarter-hour load profile ------------------------------------


def _flat_profile(kw: float) -> list[float]:
    return [kw] * 96


def test_forecast_soc_uses_the_load_profile():
    day = dt.datetime(2026, 11, 16, 0, 0)  # a Monday
    points = optimizer.forecast_soc(
        [],
        day,
        day + dt.timedelta(hours=2),
        soc=100,
        capacity_kwh=10,
        load_profile=_flat_profile(2.0),
    )
    values = dict(points)
    # 2 kW for 2 hours on a 10 kWh battery = 40 percentage points.
    assert values[day + dt.timedelta(hours=2)] == 60


def test_forecast_soc_load_profile_overrides_the_flat_base_load():
    day = dt.datetime(2026, 11, 16, 0, 0)
    points = optimizer.forecast_soc(
        [],
        day,
        day + dt.timedelta(hours=1),
        soc=100,
        capacity_kwh=10,
        base_load_kw=1.0,
        load_profile=_flat_profile(3.0),
    )
    # The profile wins: 3 kW for 1 hour = 30 points, not the 10 of the standby.
    assert dict(points)[day + dt.timedelta(hours=1)] == 70


def test_build_plan_profile_note_replaces_the_standby_note():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=20,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        standby_kw=1.8,
        load_profile=_flat_profile(1.2),
        lang="nl",
    )
    text = " ".join(plan.notes)
    assert "verbruiksprofiel" in text
    assert "standby" not in text


def test_build_plan_without_a_profile_keeps_the_standby_note():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=20,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        standby_kw=1.8,
        lang="nl",
    )
    text = " ".join(plan.notes)
    assert "standby" in text
    assert "verbruiksprofiel" not in text


def test_build_plan_profile_changes_the_charge_sizing():
    start = dt.datetime(2026, 11, 16, 0, 0)
    slots = _slots(start, 96)
    flat = optimizer.build_plan(
        slots,
        start,
        soc=20,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        standby_kw=0.5,
        lang="nl",
    )
    heavy = optimizer.build_plan(
        slots,
        start,
        soc=20,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        standby_kw=0.5,
        load_profile=_flat_profile(2.5),
        lang="nl",
    )
    # A heavier measured load means more energy has to be charged back in, so the
    # plan asks for at least as many charge slots as the flat standby did.
    flat_charge = sum(1 for w in flat.windows if w.mode == "charge")
    heavy_charge = sum(1 for w in heavy.windows if w.mode == "charge")
    assert heavy_charge >= flat_charge




def test_no_trickle_charge_pause_before_the_peak():
    """The optimizer charges or self-consumes; it no longer fakes a pause."""
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.05] * 68 + [0.45] * 4 + [0.05] * 24
    plan = optimizer.build_plan(
        _slots_from_prices(start, prices),
        start,
        soc=60,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=_flat_profile(1.0),
        rte=0.85,
        battery_cost_per_kwh=0.05,
        export_min_spread=0.0,
        lang="nl",
    )
    holds = [w for w in plan.windows if w.mode == "charge" and w.power <= 2]
    assert not holds, "a 1% trickle must not stand in for a real charge"
    assert any(w.mode == "discharge" for w in plan.windows)
    assert not any("vasthouden" in note for note in plan.notes)


def test_rolling_seven_day_plan_charges_on_all_days():
    """The rolling 7-day / 672-slot horizon gets a charge block per day."""
    start = dt.datetime(2026, 12, 30, 0, 0)
    prices = []
    for day in range(7):
        for index in range(96):
            hour = (index * 15) // 60
            if hour < 5:
                price = 0.12
            elif hour < 17:
                price = 0.22
            elif hour < 21:
                price = 0.32
            else:
                price = 0.22
            prices.append(price + day * 0.001)
    plan = optimizer.build_plan(
        _slots_from_prices(start, prices),
        start,
        soc=57,
        capacity_kwh=30,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=_flat_profile(1.5),
        rte=0.95,
        battery_cost_per_kwh=0.05,
        export_min_spread=0.0,
        charge_windows=2,
        discharge_windows=2,
        max_windows=56,
        end=start + dt.timedelta(days=7),
    )
    charge_days = {w.days for w in plan.windows if w.mode == "charge" and w.power > 2}
    assert len(charge_days) == 7, "each day in the rolling week should recharge"


def test_full_battery_hold_in_cheap_slot_protects_evening_peak():
    """Hold a full battery through a cheap period instead of self-consuming it."""
    start = dt.datetime(2026, 12, 30, 0, 0)
    prices = []
    for index in range(96):
        minute = index * 15
        hour, minute_in_hour = divmod(minute, 60)
        if hour < 5 or (hour == 5 and minute_in_hour < 30):
            price = 0.05
        elif hour < 21 or (hour == 21 and minute_in_hour < 30):
            price = 0.15
        elif hour < 23:
            price = 0.27
        else:
            price = 0.05
        prices.append(price)
    plan = optimizer.build_plan(
        _slots_from_prices(start, prices),
        start,
        soc=54,
        capacity_kwh=30,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=_flat_profile(2.5),
        rte=0.95,
        battery_cost_per_kwh=0.05,
        export_min_spread=0.0,
        charge_windows=2,
        discharge_windows=2,
        lang="nl",
        end=start + dt.timedelta(days=1),
    )
    holds = [w for w in plan.windows if w.mode == "charge" and w.power <= 2]
    assert holds, "a profitable full-battery hold window should be planned"
    assert any("vasthouden" in note for note in plan.notes)
    # The hold must not overlap a full charge/discharge window.
    for hold in holds:
        for window in plan.windows:
            if window is hold:
                continue
            assert not (
                window.start < hold.stop
                and hold.start < window.stop
                and window.days == hold.days
            ), "hold window must not overlap another window"


def test_two_day_plan_charges_before_the_morning_peak():
    """A cheap night wins over a marginal peak when 05:00-11:00 is dearer."""
    start = dt.datetime(2026, 11, 29, 19, 15)
    prices = []
    for minute in range(0, 29 * 24 * 60, 15):
        moment = start + dt.timedelta(minutes=minute)
        day = moment.date()
        clock = moment.hour * 60 + moment.minute
        if day == dt.date(2026, 11, 30):
            if 60 <= clock < 300:  # 01:00-05:00, the cheap night
                price = 0.18
            elif 300 <= clock < 660:  # 05:00-11:00, the morning peak
                price = 0.26
            else:
                price = 0.20
        else:
            price = 0.20
        prices.append(price)
    plan = optimizer.build_plan(
        _slots_from_prices(start, prices),
        start,
        soc=50,
        capacity_kwh=30,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=_flat_profile(1.5),
        rte=0.85,
        battery_cost_per_kwh=0.05,
        export_min_spread=0.2,
        export_hours=1.0,
        charge_windows=2,
        discharge_windows=2,
        lang="nl",
        end=optimizer.horizon_end(start),
    )
    charges = [w for w in plan.windows if w.mode == "charge"]
    assert charges
    assert all(w.power > 2 for w in charges), "no trickle-charge pause"
    assert any(
        w.days == "mon" and w.start.hour == 0 and w.stop.hour == 6 for w in charges
    ), "charges from midnight to 06:00"
    assert any("ochtendpiek" in note for note in plan.notes)
    assert not any("vasthouden" in note for note in plan.notes)


def test_morning_charge_includes_current_night_when_early():
    """At 00:04 the remaining 00:00-06:00 night is still cheap and usable."""
    start = dt.datetime(2026, 12, 1, 0, 4)
    prices = []
    for minute in range(0, 2 * 24 * 60, 15):
        moment = start + dt.timedelta(minutes=minute)
        clock = moment.hour * 60 + moment.minute
        if moment.date() == dt.date(2026, 12, 1):
            if clock < 300:
                price = 0.18
            elif 300 <= clock < 660:
                price = 0.26
            else:
                price = 0.20
        else:
            price = 0.20
        prices.append(price)
    plan = optimizer.build_plan(
        _slots_from_prices(start, prices),
        start,
        soc=20,
        capacity_kwh=30,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=_flat_profile(1.5),
        rte=0.85,
        battery_cost_per_kwh=0.05,
        export_min_spread=0.2,
        export_hours=1.0,
        charge_windows=2,
        discharge_windows=2,
        lang="nl",
        end=optimizer.horizon_end(start),
    )
    charges = [w for w in plan.windows if w.mode == "charge"]
    assert any(
        w.days == "tue" and w.start.hour == 0 and w.stop.hour == 6 for w in charges
    ), "should charge remaining current night 00:00-06:00"


def test_charge_decision_reports_the_euro_comparison():
    """The planner logs what charging would cost against leaving the battery."""
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.40] * 96
    plan = optimizer.build_plan(
        _slots_from_prices(start, prices),
        start,
        soc=40,
        capacity_kwh=24,
        charge_power_kw=6,
        discharge_power_kw=6,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=_flat_profile(1.0),
        rte=0.85,
        battery_cost_per_kwh=0.05,
        export_min_spread=0.20,
        lang="nl",
    )
    assert all(w.mode != "charge" for w in plan.windows)
    note = " ".join(plan.notes)
    assert "Laden overgeslagen" in note
    assert "\u20ac" in note


def test_peak_times_charge_full_at_cheapest_slots_before_peak_and_pause():
    """Type-2 peak: precharge to 100% before the peak, then preserve it."""
    start = dt.datetime(2026, 12, 31, 0, 0, tzinfo=dt.UTC)
    prices = [0.25] * 96
    # Cheap available quarter-hours before the evening peak.
    for idx in (12, 13, 48, 49, 72):  # 03:00-03:30, 12:00-12:30, 18:00-18:15
        prices[idx] = 0.10
    # Expensive run-up just before the peak, then the extreme peak itself.
    for idx in (76, 77, 78, 79):
        prices[idx] = 0.60
    for idx in (80, 81):
        prices[idx] = 1.00
    slots = _slots_from_prices(start, prices)
    peak_start = start + dt.timedelta(hours=20)
    peak_stop = peak_start + dt.timedelta(minutes=30)
    plan = optimizer.build_plan(
        slots,
        start,
        soc=50,
        capacity_kwh=30,
        charge_power_kw=7,
        discharge_power_kw=7,
        target_soc=100,
        min_soc=20,
        standby_kw=0.0,
        load_profile=[0.5] * 96,
        rte=0.95,
        battery_cost_per_kwh=0.05,
        max_windows=64,
        charge_windows=2,
        discharge_windows=0,
        export_hours=0,
        export_min_spread=0,
        end=start + dt.timedelta(days=1),
        peak_runs=[(peak_start, peak_stop)],
    )
    charge_windows = [
        w for w in plan.windows if w.mode == "charge" and w.power > 1
    ]
    assert charge_windows
    # Every pre-peak charge window finishes before 20:00.
    assert all(w.stop <= dt.time(20, 0) for w in charge_windows)
    # A pause protects the charged energy from the first charge until the peak.
    pauses = [w for w in plan.windows if w.mode == "charge" and w.power == 1]
    assert pauses
    assert any(w.start <= dt.time(19, 45) and w.stop == dt.time(20, 0) for w in pauses)
    # Peak itself stays general mode: no programmed charge/pause during the peak.
    for w in plan.windows:
        if w.enabled and w.days == "thu":
            assert not (w.start < dt.time(20, 30) and dt.time(20, 0) < w.stop)
        for other in plan.windows:
            if w is other or w.days != other.days:
                continue
            assert not (w.start < other.stop and other.start < w.stop)
    assert any(reason.mode == "charge" and "piektijd" in reason.text.lower() for reason in plan.reasons)


def test_prepare_peak_charges_uses_cheapest_pre_peak_slots_and_pauses():
    start = dt.datetime(2026, 12, 31, 0, 0, tzinfo=dt.UTC)
    prices = [0.25] * 96
    cheap = {12, 13, 48, 49, 72}
    for idx in cheap:
        prices[idx] = 0.10
    peak_start = start + dt.timedelta(hours=20)
    peak_stop = peak_start + dt.timedelta(minutes=30)
    for idx in (76, 77, 78, 79):
        prices[idx] = 0.60
    for idx in (80, 81):
        prices[idx] = 1.00
    slots = _slots_from_prices(start, prices)
    charge, pause = optimizer._prepare_peak_charges(
        slots,
        [(peak_start, peak_stop)],
        profile=[0.5] * 96,
        standby_kw=0.0,
        slot_minutes=15,
        soc_above_min=9.0,
        usable_kwh=24.0,
        charge_power_kw=7.0,
        discharge_power_kw=7.0,
        rte=0.95,
        battery_cost_per_kwh=0.05,
        pv_credit_kwh=0.0,
        pv_profile=None,
        existing_charge=set(),
        occupied=set(),
    )
    assert cheap <= charge
    assert not ({80, 81} & charge)
    assert not ({80, 81} & pause)
    assert pause
    assert max(pause) < 80
    assert 79 in pause  # hold through the expensive run-up to the peak


def test_export_spread_is_a_parameter():
    """The minimum export spread can be chosen per plan."""
    start = dt.datetime(2026, 11, 16, 0, 0)
    prices = [0.10] * 68 + [0.35] * 4 + [0.10] * 24
    slots = _slots_from_prices(start, prices)

    def exports(spread: float) -> bool:
        plan = optimizer.build_plan(
            slots,
            start,
            soc=90,
            capacity_kwh=24,
            charge_power_kw=6,
            discharge_power_kw=6,
            min_soc=20,
            standby_kw=0.0,
            rte=1.0,
            battery_cost_per_kwh=0.0,
            export_min_spread=spread,
        )
        return any(w.mode == "discharge" for w in plan.windows)

    assert exports(0.20)
    assert not exports(0.30)
