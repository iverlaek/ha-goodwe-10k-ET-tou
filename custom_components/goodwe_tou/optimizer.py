"""Pure planning logic for the "cheapest hours" service.

The inverter only has four Time-of-Use windows and each window is a single
contiguous ``start``-``stop`` range on one or more weekdays. This module turns a
list of quarter-hourly prices plus the current battery state into a set of
windows that charge in the cheapest slots and discharge in the most expensive
ones.

The strategy is cost-aware:

* **Charge to the target (usually full), PV as a discount.** The battery is
  charged up to the target state of charge in the cheapest quarter hours. The
  forecast PV is treated as a discount on the energy the house would otherwise
  buy, so it is a reason to charge cheaply at night rather than a reason to
  charge less.
* **Discharge on the most expensive hours**, but only down to a floor and only
  up to an export cap, so the battery is never emptied so early that the house
  has to buy expensive power later. The house's standby consumption is taken
  into account so the plan is honest about what the battery really delivers.
  Purchased electricity is priced a few cents higher to cover battery wear, and
  the battery only exports when the spread over that buy price clears a minimum
  (20 ct/kWh by default).
* Every choice is explained in a human readable reason, which the planner card
  shows next to the plan.

Everything here is pure (no Home Assistant imports) so it is easy to test.
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from .const import (
    DEFAULT_BATTERY_COST_PER_KWH,
    DEFAULT_CAPACITY_KWH,
    DEFAULT_CHARGE_KW,
    DEFAULT_DISCHARGE_KW,
    DEFAULT_EXPORT_HOURS,
    DEFAULT_EXPORT_MIN_SPREAD,
    DEFAULT_HOLD_WINDOW_PERCENT,
    DEFAULT_LANGUAGE,
    DEFAULT_MIN_SOC,
    DEFAULT_POWER_KW,
    DEFAULT_RTE,
    DEFAULT_STANDBY_KW,
    DEFAULT_TARGET_SOC,
    SLOT_MINUTES,
    WINDOWS,
)
from .calibration import curve_value
from .i18n import day_label as _i18n_day_label
from .i18n import translate, weekday_name
from .profile import average_kw as _profile_average_kw
from .profile import daily_kwh as _profile_daily_kwh
from .profile import load_kwh as _profile_load_kwh
from .registers import TouWindow, day_bit, mask_to_days

#: Only fill a short gap between two charge windows with an explicit 1% pause
#: window. Longer gaps stay in general mode so the battery can self-consume and
#: discharge for the house instead of holding its charge all day.
MAX_PAUSE_GAP_MINUTES = 120


def _day_label(day: dt.date, today: dt.date, lang: str = DEFAULT_LANGUAGE) -> str:
    """A short label for ``day`` relative to ``today`` (``vandaag``/``morgen``).

    The price horizon only spans today and tomorrow, so "today"/"tomorrow" read
    more naturally than a weekday name. Anything further out (or in the past)
    falls back to the weekday.
    """
    return _i18n_day_label(lang, day, today)


def horizon_end(now: dt.datetime) -> dt.datetime:
    """End of tomorrow: the cost horizon always stops at the next midnight."""
    return (now + dt.timedelta(days=1)).replace(
        hour=23, minute=59, second=59, microsecond=999999
    )


@dataclass(frozen=True)
class PriceSlot:
    """One quarter-hour price slot."""

    time: dt.datetime
    price: float
    export_price: float | None = None

    def __post_init__(self) -> None:
        if self.export_price is None:
            object.__setattr__(self, "export_price", float(self.price))


@dataclass(frozen=True)
class PlanReason:
    """Why one planned window was filled in the way it was.

    ``window`` is the 1-based window number in the plan (0 for a general note),
    ``mode`` is ``charge``/``discharge``/``off`` and ``text`` is the explanation
    the planner card shows.
    """

    window: int
    mode: str
    text: str

    def as_dict(self) -> dict[str, object]:
        return {"window": self.window, "mode": self.mode, "text": self.text}


@dataclass
class Plan:
    """A planned set of windows plus the reasoning behind it."""

    windows: list[TouWindow] = field(default_factory=list)
    reasons: list[PlanReason] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    lang: str = DEFAULT_LANGUAGE
    #: The export-spread threshold this plan was computed with, so the dashboard
    #: can show the same value in its selector.
    export_min_spread: float | None = None
    #: The plan for the following day, when the horizon spans two days.
    tomorrow: "Plan | None" = None
    #: Per-day slices for forecast days beyond tomorrow (ISO date -> Plan).
    outlook: dict[str, "Plan"] = field(default_factory=dict)
    #: 15-min slot schedule for rolling 4-window execution. Each entry is
    #: {"time": iso, "mode": "charge|discharge|off", "power": int}
    slot_schedule: list[dict[str, object]] = field(default_factory=list)
    #: Battery state used by the planner, including cell-health derating.
    soc_used: float | None = None
    soc_raw: float | None = None
    cell_soc_cap: float | None = None
    cell_soc_reason: str | None = None
    cell_balance_active: bool = False
    min_soc_used: float | None = None
    high_price_force_charge: bool = False

    @property
    def summary(self) -> str:
        """A one-line summary suitable for the activity log."""
        return " ".join(self.notes) if self.notes else translate(
            self.lang, "plan.summary_empty"
        )

    @property
    def paragraphs(self) -> str:
        """The same summary with each note on its own paragraph."""
        return "\n\n".join(self.notes) if self.notes else self.summary

    def reason_texts(self) -> list[dict[str, object]]:
        return [reason.as_dict() for reason in self.reasons]


def slots_from_prices(prices: Iterable[Mapping[str, object]]) -> list[PriceSlot]:
    """Normalise a price forecast into :class:`PriceSlot` objects.

    Understands the shapes used by the common integrations: ENTSO-e exposes
    ``{time, price}`` while Nordpool exposes ``{start, end, value}``. Accepts
    ISO-8601 strings or :class:`datetime.datetime` for the timestamp. Items that
    cannot be parsed are skipped rather than raising, because the attribute comes
    straight from another integration.
    """
    result: list[PriceSlot] = []
    for item in prices or ():
        if not isinstance(item, Mapping):
            continue
        raw_time = item.get("time", item.get("start"))
        raw_price = item.get("price", item.get("value"))
        if raw_time is None or raw_price is None:
            continue
        moment = raw_time
        if isinstance(moment, str):
            try:
                moment = dt.datetime.fromisoformat(moment)
            except ValueError:
                continue
        if not isinstance(moment, dt.datetime):
            continue
        try:
            price = float(raw_price)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            continue
        raw_export = item.get("export_price", item.get("export"))
        export_price = price
        if raw_export is not None:
            try:
                export_price = float(raw_export)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                export_price = price
        result.append(PriceSlot(moment, price, export_price))
    result.sort(key=lambda slot: slot.time)
    return result


def _group_runs(indices: Sequence[int]) -> list[tuple[int, int]]:
    """Group sorted slot indices into inclusive ``(start, end)`` runs."""
    runs: list[tuple[int, int]] = []
    for index in sorted(indices):
        if runs and index == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], index)
        else:
            runs.append((index, index))
    return runs


def _merge_runs(runs: list[tuple[int, int]], max_runs: int) -> list[tuple[int, int]]:
    """Merge the closest runs until at most ``max_runs`` remain."""
    runs = list(runs)
    while len(runs) > max_runs and len(runs) > 1:
        gaps = [runs[i + 1][0] - runs[i][1] for i in range(len(runs) - 1)]
        smallest = min(range(len(gaps)), key=gaps.__getitem__)
        runs[smallest] = (runs[smallest][0], runs[smallest + 1][1])
        del runs[smallest + 1]
    return runs


def _next_midnight(moment: dt.datetime) -> dt.datetime:
    """The next midnight strictly after ``moment``."""
    start_of_day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    if start_of_day > moment:
        return start_of_day
    return start_of_day + dt.timedelta(days=1)


def _make_window(
    start_dt: dt.datetime,
    stop_dt: dt.datetime,
    mode: str,
    power_percent: int,
) -> TouWindow | None:
    """Build a single window for a half-open ``[start_dt, stop_dt)`` range."""
    if stop_dt <= start_dt:
        return None
    start_time = start_dt.time()
    stop_time = stop_dt.time()
    # The inverter stores a plain HH:MM and a weekly day mask. Keep every window
    # inside a single day: a block that ends exactly at midnight is clamped to
    # 23:59 so ``start < stop`` always holds.
    if stop_time == dt.time(0, 0):
        stop_time = dt.time(23, 59)
    if start_time >= stop_time:
        return None
    return TouWindow(
        start=start_time,
        stop=stop_time,
        mode=mode,
        power=min(100, max(1, int(power_percent))),
        days=mask_to_days(day_bit(start_dt)),
    )


def _run_to_windows(
    run: tuple[int, int],
    slots: Sequence[PriceSlot],
    slot_minutes: int,
    mode: str,
    power_percent: int,
) -> list[TouWindow]:
    """Turn a run of slot indices into one or more day-local windows."""
    start_dt = slots[run[0]].time
    stop_dt = slots[run[1]].time + dt.timedelta(minutes=slot_minutes)
    windows: list[TouWindow] = []
    cursor = start_dt
    while cursor < stop_dt:
        boundary = min(stop_dt, _next_midnight(cursor))
        window = _make_window(cursor, boundary, mode, power_percent)
        if window is not None:
            windows.append(window)
        cursor = boundary
    return windows


def _plan_overview(
    planned: Sequence[tuple[str, tuple[int, int], float, int]],
    slots: Sequence[PriceSlot],
    slot_minutes: int,
    today: dt.date,
    lang: str = DEFAULT_LANGUAGE,
) -> str:
    """A per-day summary of the plan, e.g. ``vandaag: ontladen 17:30-18:30``.

    The planner reasons name the day of their own window, but a reader who looks
    at the plan as a whole still has to piece together which day each window runs
    on. This one line does that for them.
    """
    if not planned:
        return ""
    by_day: dict[dt.date, list[str]] = {}
    for mode, run, _power, _percent in planned:
        start_dt = slots[run[0]].time
        stop_dt = slots[run[1]].time + dt.timedelta(minutes=slot_minutes)
        verb = translate(lang, f"mode.{mode}")
        # Split a run that crosses midnight into one item per day, exactly like
        # the windows it turns into.
        cursor = start_dt
        while cursor < stop_dt:
            boundary = min(stop_dt, _next_midnight(cursor))
            day = cursor.date()
            segment_stop = min(
                boundary, cursor.replace(hour=23, minute=59, second=0, microsecond=0)
            )
            by_day.setdefault(day, []).append(
                translate(
                    lang,
                    "plan.overview_item",
                    verb=verb,
                    start=f"{cursor:%H:%M}",
                    stop=f"{segment_stop:%H:%M}",
                )
            )
            cursor = boundary
    parts = [
        translate(
            lang,
            "plan.overview_day",
            day=_day_label(day, today, lang),
            items=", ".join(items),
        )
        for day, items in sorted(by_day.items())
    ]
    return translate(lang, "plan.overview", parts="; ".join(parts))


def _select_indices(
    indexed: Sequence[tuple[int, PriceSlot]],
    count: int,
    *,
    cheapest: bool,
) -> list[int]:
    """Return the ``count`` cheapest (or most expensive) slot indices."""
    if count <= 0:
        return []
    # Discharge sells to grid -> use export price; charge buys -> use import price.
    key = (lambda item: item[1].price) if cheapest else (lambda item: float(item[1].export_price))
    ordered = sorted(indexed, key=key, reverse=not cheapest)
    return [index for index, _ in ordered[:count]]


def _lowest_price_block(
    indexed: Sequence[tuple[int, PriceSlot]], count: int
) -> list[int]:
    """Indices of the ``count`` consecutive future slots with lowest total price."""
    if count <= 0 or not indexed:
        return []
    if count >= len(indexed):
        return [index for index, _ in indexed]
    prices = [float(slot.price) for _, slot in indexed]
    window = sum(prices[:count])
    best_sum = window
    best_start = 0
    for start in range(1, len(prices) - count + 1):
        window += prices[start + count - 1] - prices[start - 1]
        if window < best_sum - 1e-12:
            best_sum = window
            best_start = start
    return [indexed[i][0] for i in range(best_start, best_start + count)]


def _best_contiguous_block(
    day_slots: Sequence[tuple[int, PriceSlot]], count: int
) -> list[int]:
    """Indices of the ``count`` consecutive slots with the highest total price.

    Slots are consecutive only when their horizon indices are adjacent, so a gap
    left by a charge slot is never filled in, and only one day's slots are passed
    in, so the block never crosses midnight.
    """
    if count <= 0 or not day_slots:
        return []
    groups: list[list[tuple[int, PriceSlot]]] = []
    for item in day_slots:
        if groups and item[0] == groups[-1][-1][0] + 1:
            groups[-1].append(item)
        else:
            groups.append([item])
    best: list[int] = []
    best_sum = float("-inf")
    for group in groups:
        size = min(count, len(group))
        prices = [float(slot.export_price) for _, slot in group]
        window = sum(prices[:size])
        best_start = 0
        best_window = window
        for start in range(1, len(prices) - size + 1):
            window += prices[start + size - 1] - prices[start - 1]
            if window > best_window:
                best_window = window
                best_start = start
        if best_window > best_sum:
            best_sum = best_window
            best = [group[i][0] for i in range(best_start, best_start + size)]
    return best


def _morning_charge_indices(
    indexed: Sequence[tuple[int, PriceSlot]],
    *,
    battery_cost_per_kwh: float,
) -> tuple[list[int], float, float]:
    """Full 00:00-06:00 charge when the morning peak is worth covering.

    The euro simulation can reject a marginal night charge because its wear and
    RTE cost nearly equals the peak it displaces. The user's rule is simpler:
    when 05:00-11:00 is clearly dearer than the night before it, charge from
    midnight to 06:00 and leave the peak to self consumption. The long window
    also gives the slow last 20% of the charge curve time to finish.
    """
    empty: tuple[list[int], float, float] = ([], 0.0, 0.0)
    by_day: dict[dt.date, list[tuple[int, PriceSlot]]] = {}
    for index, slot in indexed:
        by_day.setdefault(slot.time.date(), []).append((index, slot))
    for day in sorted(by_day):
        slots = by_day[day]
        night = [item for item in slots if item[1].time.hour < 5]
        morning = [item for item in slots if 5 <= item[1].time.hour < 11]
        if not night or not morning:
            continue
        night_price = sum(slot.price for _, slot in night) / len(night)
        morning_price = sum(slot.price for _, slot in morning) / len(morning)
        if morning_price - night_price < battery_cost_per_kwh:
            continue
        block = [index for index, slot in slots if slot.time.hour < 6]
        if block:
            return block, night_price, morning_price
    return empty


def _discharge_runs_per_day(
    remaining: Sequence[tuple[int, PriceSlot]],
    *,
    discharge_per_slot: float,
    total_energy_kwh: float,
    per_day_energy_kwh: float,
    max_runs: int,
) -> list[tuple[int, int]]:
    """One capped, contiguous discharge run per calendar day (today first).

    Each day's budget is the export cap, so the rest of today gets its own
    discharge window instead of the whole budget being spent on tomorrow's peak.
    Picking a contiguous block keeps the window at the cap instead of stretching
    it over the cheap hours between two peaks. Days are filled chronologically and
    the total stays capped by ``total_energy_kwh``.
    """
    if total_energy_kwh <= 0 or discharge_per_slot <= 0 or max_runs <= 0:
        return []
    by_day: dict[dt.date, list[tuple[int, PriceSlot]]] = {}
    for index, slot in remaining:
        by_day.setdefault(slot.time.date(), []).append((index, slot))
    runs: list[tuple[int, int]] = []
    left = total_energy_kwh
    for day in sorted(by_day):
        if left <= 0 or len(runs) >= max_runs:
            break
        budget = min(per_day_energy_kwh, left)
        count = min(len(by_day[day]), math.ceil(budget / discharge_per_slot))
        block = _best_contiguous_block(by_day[day], count)
        if not block:
            continue
        runs.append((block[0], block[-1]))
        left -= len(block) * discharge_per_slot
    return runs


def _run_stats(
    run: tuple[int, int],
    slots: Sequence[PriceSlot],
    slot_minutes: int,
    power_kw: float,
) -> dict[str, float]:
    """Average price, duration and energy for one run of slot indices."""
    count = run[1] - run[0] + 1
    prices = [slots[index].price for index in range(run[0], run[1] + 1)]
    export_prices = [float(slots[index].export_price) for index in range(run[0], run[1] + 1)]
    return {
        "count": float(count),
        "minutes": float(count * slot_minutes),
        "hours": count * slot_minutes / 60.0,
        "avg_price": sum(prices) / len(prices) if prices else 0.0,
        "avg_export_price": sum(export_prices) / len(export_prices) if export_prices else 0.0,
        "min_price": min(prices) if prices else 0.0,
        "max_price": max(prices) if prices else 0.0,
        "energy_kwh": count * max(0.0, float(power_kw)) * slot_minutes / 60.0,
    }


@dataclass(frozen=True)
class _ChargeChoice:
    """The outcome of the cost simulation: what to do and what it costs."""

    baseline: float
    cost: float
    charge: tuple[int, ...] = ()
    hold: tuple[int, int] | None = None
    charge_cost: float | None = None
    hold_cost: float | None = None
    # A cheap night block kept even when the full cost simulation is marginal,
    # so the battery enters the morning price peak charged.
    morning_peak: bool = False


def _resolve_profile(
    profile: Sequence[float] | Mapping[str, Any] | None,
    moment: dt.datetime,
) -> Sequence[float] | None:
    """Resolve a temp-aware profile dict to a 96-slot sequence for ``moment``."""
    if profile is None:
        return None
    if isinstance(profile, Mapping):
        matched_days = profile.get("days")
        if isinstance(matched_days, Mapping):
            values = matched_days.get(moment.date().isoformat())
            if isinstance(values, (list, tuple)) and values:
                return [float(v) for v in values]
        flat = profile.get("flat") or profile.get("load")
        temp_bins = profile.get("temp_bins") or profile.get("bins")
        if not isinstance(flat, list):
            return None
        day_temps = profile.get("day_temps") or {}
        temp_c = day_temps.get(moment.date().isoformat())
        if temp_c is None:
            # try datetime key or fallback
            temp_c = profile.get("default_temp_c")
        from .profile import profile_for_temp

        return profile_for_temp(
            temp_bins if isinstance(temp_bins, dict) else None,
            flat,
            float(temp_c) if temp_c is not None else None,
            bin_c=float(profile.get("bin_c", 2.0)),
        )
    return profile


def _profile_source_label(
    profile: Sequence[float] | Mapping[str, Any] | None,
    day: dt.date,
    lang: str,
    standby_kw: float,
) -> str:
    """Describe which part of the consumption profile supplies ``day``."""
    standby = translate(
        lang,
        "plan.budget_table_source_standby",
        kw=max(0.0, float(standby_kw)),
    )
    if profile is None:
        return standby
    if not isinstance(profile, Mapping):
        return translate(lang, "plan.budget_table_source_flat")
    key = day.isoformat()
    matched_days = profile.get("days")
    if isinstance(matched_days, Mapping) and key in matched_days:
        matches = profile.get("matches") or {}
        info = matches.get(key) if isinstance(matches, Mapping) else None
        if isinstance(info, Mapping):
            target_t = info.get("target_temp")
            source = info.get("source_date")
            if target_t is not None and source is not None:
                near = (
                    ""
                    if info.get("exact")
                    else translate(lang, "plan.profile_nearest")
                )
                return translate(
                    lang,
                    "plan.budget_table_source_matched",
                    target=float(target_t),
                    source=source,
                    near=near,
                )
        return translate(lang, "plan.budget_table_source_historical")
    flat = profile.get("flat") or profile.get("load")
    if not isinstance(flat, (list, tuple)):
        return standby
    if profile.get("temp_bins"):
        day_temps = profile.get("day_temps") or {}
        temp_c = day_temps.get(key) if isinstance(day_temps, Mapping) else None
        if temp_c is not None:
            return translate(
                lang,
                "plan.budget_table_source_temp",
                temp=float(temp_c),
            )
        default_temp = profile.get("default_temp_c")
        if default_temp is not None:
            return translate(
                lang,
                "plan.budget_table_source_default",
                temp=float(default_temp),
            )
    return translate(lang, "plan.budget_table_source_flat")


def _slot_load_kwh(
    profile: Sequence[float] | Mapping[str, Any] | None,
    standby_kw: float,
    moment: dt.datetime,
    slot_minutes: int,
) -> float:
    """Energy the house draws in one slot, from the measured profile if we have it."""
    resolved = _resolve_profile(profile, moment)
    if resolved is not None:
        return _profile_load_kwh(
            resolved,
            moment,
            moment + dt.timedelta(minutes=slot_minutes),
            slot_minutes=slot_minutes,
            fallback_kw=standby_kw,
        )
    return max(0.0, standby_kw) * slot_minutes / 60.0


def _simulate_cost(
    future: Sequence[PriceSlot],
    profile: Sequence[float] | Mapping[str, Any] | None,
    standby_kw: float,
    slot_minutes: int,
    *,
    soc_kwh: float,
    usable_kwh: float,
    charge_kw: float,
    discharge_kw: float,
    rte: float,
    battery_cost_per_kwh: float,
    charge_idx: Iterable[int] = (),
    hold_idx: Iterable[int] = (),
    hold_kw: float = 0.0,
    pv_credit_kwh: float = 0.0,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    trace_out: list[float] | None = None,
) -> float:
    """Predicted grid cost (EUR) of running the battery over the whole horizon.

    This follows what the inverter actually does in general mode: outside a
    window the battery covers the house load (up to its power limit and its
    charge) and the rest is bought. A charge window buys the full charge power
    *plus* the house load and only the charged kWh carry the battery wear. A hold
    window buys the house load at the full house load and keeps the battery in
    place with a small trickle, so its energy survives until the expensive hour.

    Everything is expressed in kWh above ``min_soc``, which is the energy the
    battery can actually use.
    """
    slot_hours = slot_minutes / 60.0
    soc = max(0.0, min(usable_kwh, soc_kwh))
    charge = set(charge_idx)
    hold = set(hold_idx)
    cost = 0.0
    pv_per_slot = max(0.0, float(pv_credit_kwh)) / len(future) if future else 0.0
    for index, slot in enumerate(future):
        load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
        # Solar priority: house first, then battery, then grid (ignored here).
        solar = pv_per_slot
        if pv_profile:
            key = slot.time.replace(second=0, microsecond=0)
            solar = max(0.0, float(pv_profile.get(key, 0.0))) * 0.5  # conservative 50%
        solar_to_house = min(load, solar)
        load -= solar_to_house
        solar_left = solar - solar_to_house
        if solar_left > 0 and soc < usable_kwh - 1e-9:
            soc = min(usable_kwh, soc + solar_left * rte)
        if index in charge and soc < usable_kwh - 1e-9:
            kw = max(0.0, charge_kw)
            if usable_kwh > 0:
                frac = max(0.0, min(1.0, soc / usable_kwh))
                if frac >= 0.9:
                    kw *= max(0.1, 1.0 - (frac - 0.9) / 0.1 * 0.9)
            drawn = kw * slot_hours
            soc = min(usable_kwh, soc + drawn * rte)
            cost += drawn * (slot.price + battery_cost_per_kwh)
            cost += load * slot.price
        elif index in hold:
            room = max(0.0, usable_kwh - soc)
            drawn = min(max(0.0, hold_kw) * slot_hours, room / max(rte, 1e-9))
            soc = min(usable_kwh, soc + drawn * rte)
            cost += drawn * slot.price
            cost += load * slot.price
        else:
            discharge = min(load, soc, max(0.0, discharge_kw) * slot_hours)
            soc = max(0.0, soc - discharge)
            cost += (load - discharge) * slot.price
        if trace_out is not None:
            trace_out.append(soc)
    return cost


def _projected_soc_kwh(
    future: Sequence[PriceSlot],
    profile: Sequence[float] | Mapping[str, Any] | None,
    standby_kw: float,
    slot_minutes: int,
    *,
    start_index: int,
    soc_kwh: float,
    usable_kwh: float,
    discharge_kw: float,
    rte: float,
    pv_credit_kwh: float = 0.0,
    pv_profile: Mapping[dt.datetime, float] | None = None,
) -> float:
    """Project battery energy above min before ``start_index`` without charging."""
    slot_hours = slot_minutes / 60.0
    soc = max(0.0, min(usable_kwh, float(soc_kwh)))
    pv_per_slot = (
        max(0.0, float(pv_credit_kwh)) / len(future) if future else 0.0
    )
    for slot in future[: max(0, int(start_index))]:
        load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
        solar = pv_per_slot
        if pv_profile:
            key = slot.time.replace(second=0, microsecond=0)
            solar = max(0.0, float(pv_profile.get(key, 0.0))) * 0.5
        solar_to_house = min(load, solar)
        load -= solar_to_house
        solar_left = solar - solar_to_house
        if solar_left > 0 and soc < usable_kwh - 1e-9:
            soc = min(usable_kwh, soc + solar_left * rte)
        if load > 0 and soc > 0:
            discharge = min(load, soc, max(0.0, discharge_kw) * slot_hours)
            soc = max(0.0, soc - discharge)
    return soc


def _hold_starts(
    future: Sequence[PriceSlot],
    now: dt.datetime,
    slot_minutes: int,
    limit: int = 3,
) -> list[int]:
    """Candidate slots to hold the battery until: the start of a price peak.

    The battery is held from now until just before one of these slots. Holding
    until the single most expensive slot is not always best (the peak is a whole
    block, and the battery may be better spent on an earlier one), so the three
    most expensive, well-separated slots are offered to the simulation.
    """
    if len(future) < 9:
        return []
    minimum = max(4, int(round(60 / max(1, slot_minutes))))
    starts: list[int] = []
    by_price = sorted(
        range(len(future)), key=lambda i: future[i].price, reverse=True
    )
    for index in by_price:
        if index < minimum or future[index].time - now < dt.timedelta(hours=2):
            continue
        if any(abs(index - other) < 4 for other in starts):
            continue
        starts.append(index)
        if len(starts) >= limit:
            break
    return sorted(starts)


def _find_best_hold(
    future: Sequence[PriceSlot],
    profile: Sequence[float] | Mapping[str, Any] | None,
    standby_kw: float,
    slot_minutes: int,
    *,
    common: Mapping[str, Any],
    charge_idx: Sequence[int],
    charge_cost: float,
) -> tuple[tuple[int, int] | None, float | None]:
    """Find a profitable full-battery hold window after charging.

    Holding means the inverter stays in a trickle-charge window instead of
    returning to ECO self-consumption. The grid supplies the house load during
    the hold while the stored battery energy is preserved for a later expensive
    period. Only candidate windows in cheap slots before the projected minimum
    SOC floor are simulated; the best one is returned only when the whole-horizon
    cost is strictly lower than the charge-only plan.
    """
    if not charge_idx:
        return None, None
    charge_runs = _group_runs(sorted(set(charge_idx)))
    trace: list[float] = []
    _simulate_cost(
        future,
        profile,
        standby_kw,
        slot_minutes,
        charge_idx=charge_idx,
        trace_out=trace,
        **common,
    )
    min_gain = 0.02  # €/kWh; ignore marginal/noise trades
    max_hold_slots = max(4, int(round(6 * 60 / max(1, slot_minutes))))
    best_hold: tuple[int, int] | None = None
    best_cost = charge_cost
    for run_pos, (_run_start, run_stop) in enumerate(charge_runs):
        charge_end = run_stop + 1
        segment_end = (
            charge_runs[run_pos + 1][0]
            if run_pos + 1 < len(charge_runs)
            else len(future)
        )
        if charge_end >= segment_end:
            continue
        floor_idx: int | None = None
        for index in range(charge_end, segment_end):
            if trace[index] <= 1e-9:
                floor_idx = index
                break
        if floor_idx is None or floor_idx <= charge_end:
            continue
        # Only preserve energy if there is a later purchase it can displace at a
        # meaningfully higher price than buying the house load during the hold.
        peak_price = max(
            (slot.price for slot in future[floor_idx:segment_end]), default=0.0
        )
        if peak_price <= 0:
            continue
        cheap_limit = peak_price - min_gain
        start = charge_end
        while start < floor_idx:
            if future[start].price > cheap_limit:
                start += 1
                continue
            run_end = start
            while (
                run_end + 1 < floor_idx
                and future[run_end + 1].price <= cheap_limit
            ):
                run_end += 1
            run_len = run_end - start + 1
            if run_len <= max_hold_slots:
                candidates = [(start, run_end)]
            else:
                last_start = run_end - max_hold_slots + 1
                candidates = [
                    (s, s + max_hold_slots - 1)
                    for s in range(start, last_start + 1)
                ]
            for hold_start, hold_stop in candidates:
                hold_stop = min(hold_stop, floor_idx - 1, segment_end - 1)
                if hold_stop < hold_start:
                    continue
                hold_idx = range(hold_start, hold_stop + 1)
                cost = _simulate_cost(
                    future,
                    profile,
                    standby_kw,
                    slot_minutes,
                    charge_idx=charge_idx,
                    hold_idx=hold_idx,
                    hold_kw=0.0,
                    **common,
                )
                if cost < best_cost - 1e-9:
                    best_cost = cost
                    best_hold = (hold_start, hold_stop)
            start = run_end + 1
    if best_hold is None or best_cost >= charge_cost - 0.01:
        return None, None
    return best_hold, best_cost


def _choose_charge(
    indexed: Sequence[tuple[int, PriceSlot]],
    future: Sequence[PriceSlot],
    profile: Sequence[float] | Mapping[str, Any] | None,
    standby_kw: float,
    slot_minutes: int,
    *,
    now: dt.datetime,
    soc_kwh: float,
    usable_kwh: float,
    charge_kw: float,
    discharge_kw: float,
    rte: float,
    battery_cost_per_kwh: float,
    hold_kw: float,
    pv_credit_kwh: float = 0.0,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    max_blocks: int = 1,
) -> _ChargeChoice:
    """Choose charge slots across the full horizon and the best hold window.

    The algorithm works quarter-hour by quarter-hour: for each calendar day (up
    to ``max_blocks``) it selects the cheapest individual slots needed to reach
    the target SOC, so an expensive quarter between two cheap quarters is
    skipped. Adjacent selected quarters are merged into continuous start-to-end
    windows later by ``_group_runs`` / ``_run_to_windows`` for display and
    inverter programming. ``cost`` is the predicted cost of the winning option
    and ``baseline`` is the cost of doing nothing.
    """
    slot_hours = slot_minutes / 60.0
    common = dict(
        soc_kwh=soc_kwh,
        usable_kwh=usable_kwh,
        charge_kw=charge_kw,
        discharge_kw=discharge_kw,
        rte=rte,
        battery_cost_per_kwh=battery_cost_per_kwh,
        pv_credit_kwh=pv_credit_kwh,
        pv_profile=pv_profile,
    )
    baseline = _simulate_cost(
        future, profile, standby_kw, slot_minutes, **common
    )
    best_cost = baseline
    best_idx: list[int] = []
    best_hold: tuple[int, int] | None = None
    best_charge_cost: float | None = None
    best_hold_cost: float | None = None
    morning_peak = False
    if usable_kwh - soc_kwh > 1e-9 and max_blocks > 0:
        # Full-charge budget per calendar day across the whole horizon. For each
        # day, project the battery energy at the start of its cheapest charging
        # slots (including earlier days), because house load between now and
        # then drains the battery. The selected quarter-hours are individual
        # prices, not a forced contiguous block; adjacent ones are merged later.
        per_slot = max(1e-6, charge_kw * rte * slot_hours)
        days = sorted({slot.time.date() for slot in future})
        selected: set[int] = set()
        blocks: list[list[int]] = []
        for day in days:
            if len(blocks) >= max_blocks:
                break
            day_items = [(index, slot) for index, slot in indexed if slot.time.date() == day]
            if not day_items:
                continue
            trace: list[float] = []
            _simulate_cost(
                future,
                profile,
                standby_kw,
                slot_minutes,
                charge_idx=selected,
                trace_out=trace,
                **common,
            )
            first_index = int(day_items[0][0])
            soc_start = (
                trace[first_index - 1]
                if first_index > 0
                else min(usable_kwh, soc_kwh)
            )
            count = min(
                len(day_items),
                max(1, math.ceil(max(0.0, usable_kwh - soc_start) / per_slot)),
            )
            block = sorted(_select_indices(day_items, count, cheapest=True))
            for _ in range(8):
                if not block:
                    break
                start_index = int(block[0])
                soc_before = (
                    trace[start_index - 1]
                    if start_index > 0
                    else min(usable_kwh, soc_kwh)
                )
                needed = max(0.0, usable_kwh - soc_before)
                new_count = (
                    min(len(day_items), math.ceil(needed / per_slot))
                    if needed > 1e-6
                    else 0
                )
                if new_count <= 0:
                    count = 0
                    block = []
                    break
                if new_count == count:
                    break
                count = new_count
                block = sorted(_select_indices(day_items, count, cheapest=True))
            if block:
                blocks.append(block)
                selected.update(block)
        if selected:
            chosen = sorted(selected)
            cost = _simulate_cost(
                future,
                profile,
                standby_kw,
                slot_minutes,
                charge_idx=chosen,
                **common,
            )
            best_cost = cost
            best_charge_cost = cost
            best_idx = chosen
            best_hold, best_hold_cost = _find_best_hold(
                future,
                profile,
                standby_kw,
                slot_minutes,
                common=common,
                charge_idx=chosen,
                charge_cost=cost,
            )
            if best_hold is not None and best_hold_cost is not None:
                best_cost = best_hold_cost
    return _ChargeChoice(
        baseline=baseline,
        cost=best_cost,
        charge=tuple(best_idx),
        hold=best_hold,
        charge_cost=best_charge_cost,
        hold_cost=best_hold_cost,
        morning_peak=morning_peak,
    )


def build_plan(
    prices: Sequence[PriceSlot],
    now: dt.datetime,
    *,
    soc: float,
    capacity_kwh: float = DEFAULT_CAPACITY_KWH,
    charge_power_kw: float = DEFAULT_CHARGE_KW,
    discharge_power_kw: float = DEFAULT_DISCHARGE_KW,
    target_soc: float = DEFAULT_TARGET_SOC,
    min_soc: float = DEFAULT_MIN_SOC,
    pv_credit_kwh: float = 0.0,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    standby_kw: float = DEFAULT_STANDBY_KW,
    load_profile: Sequence[float] | Mapping[str, Any] | None = None,
    export_hours: float | None = DEFAULT_EXPORT_HOURS,
    rte: float = DEFAULT_RTE,
    battery_cost_per_kwh: float = DEFAULT_BATTERY_COST_PER_KWH,
    export_min_spread: float = DEFAULT_EXPORT_MIN_SPREAD,
    high_price_threshold: float = 0.30,
    max_windows: int = 8,
    charge_windows: int = 2,
    discharge_windows: int = 2,
    slot_minutes: int = SLOT_MINUTES,
    power_percent: int = 100,
    lang: str = DEFAULT_LANGUAGE,
    end: dt.datetime | None = None,
    high_price_force_start: dt.datetime | None = None,
) -> Plan:
    """Plan Time-of-Use windows from prices and the battery state, with reasons.

    ``prices`` is the full list of quarter-hourly slots (today and, when
    available, tomorrow). Only slots at or after ``now`` and before ``end`` are
    considered; ``end`` keeps a two-column plan on its own day.

    ``pv_credit_kwh`` is the forecast PV that will be produced; it is reported as
    a discount on the energy the house would otherwise buy, so it explains why
    charging cheaply now is worth it. ``standby_kw`` is the house load the battery
    has to cover in ECO mode; it drains the battery and has to be charged back
    too. When ``load_profile`` is given (a 96-value quarter-hour profile in kW) it
    replaces the flat ``standby_kw``: the drain before the charge window and the
    load during charging are read from the profile, so the plan follows the real
    daily rhythm. ``export_hours`` caps the energy that may be exported at full
    discharge power so a bad solar period cannot drain the battery too early; pass
    ``None`` to disable the cap. ``rte`` is the round-trip efficiency of the
    battery: because it loses energy, a cheap hour is only worth using when
    ``charge_price / rte < later_buy_price``. When the spread does not cover the
    losses the plan leaves the battery alone instead of charging it.

    ``battery_cost_per_kwh`` is added to the price of every purchased kWh, so
    the planner accounts for battery wear when it decides whether charging pays
    off. ``export_min_spread`` is the minimum difference between the export
    price and that battery-cost-adjusted purchase price: the battery only
    exports in hours that clear it. Both are reported in the plan notes (and
    therefore in the activity log) so the calculation is visible.

    The result is sorted by start time, never exceeds ``max_windows`` and carries
    one :class:`PlanReason` per window plus general ``notes``.
    """
    if not prices:
        return Plan(notes=[translate(lang, "plan.no_prices")], lang=lang)

    future = [
        slot
        for slot in prices
        if slot.time >= now and (end is None or slot.time < end)
    ]
    if not future:
        return Plan(notes=[translate(lang, "plan.no_future_prices")], lang=lang)

    slot_hours = slot_minutes / 60.0
    charge_power_kw = max(0.0, float(charge_power_kw))
    discharge_power_kw = max(0.0, float(discharge_power_kw))
    discharge_per_slot = max(0.1, discharge_power_kw * slot_hours)

    capacity_kwh = max(0.0, float(capacity_kwh))
    target_soc = min(100.0, max(0.0, float(target_soc)))
    min_soc = min(target_soc, max(0.0, float(min_soc)))
    soc = min(100.0, max(0.0, float(soc)))
    pv_credit_kwh = max(0.0, float(pv_credit_kwh))
    standby_kw = max(0.0, float(standby_kw))
    rte = min(1.0, max(0.1, float(rte)))
    battery_cost_per_kwh = max(0.0, float(battery_cost_per_kwh))
    export_min_spread = max(0.0, float(export_min_spread))

    # The measured quarter-hour house load, when we have one. It replaces the flat
    # standby: the drain before charging and the load during charging come from the
    # profile, so the plan follows the real daily rhythm instead of one number. A
    # zero quarter is a real zero (the recorder had no draw then); a quarter the
    # profile does not cover falls back to the configured standby.
    temp_profile: Mapping[str, Any] | None = (
        load_profile if isinstance(load_profile, Mapping) else None
    )
    profile: Sequence[float] | Mapping[str, Any] | None = (
        [max(0.0, float(value)) for value in load_profile]
        if load_profile and not isinstance(load_profile, Mapping)
        else load_profile
    )

    def _drain_kwh(begin: dt.datetime, finish: dt.datetime) -> float:
        resolved = (
            _resolve_profile(temp_profile, begin)
            if temp_profile is not None
            else profile
        )
        if resolved is not None:
            return _profile_load_kwh(
                resolved,
                begin,
                finish,
                slot_minutes=slot_minutes,
                fallback_kw=standby_kw,
            )
        return standby_kw * max(0.0, (finish - begin).total_seconds() / 3600.0)

    def _load_kw(begin: dt.datetime, finish: dt.datetime) -> float:
        resolved = (
            _resolve_profile(temp_profile, begin)
            if temp_profile is not None
            else profile
        )
        if resolved is not None:
            return _profile_average_kw(
                resolved,
                begin,
                finish,
                slot_minutes=slot_minutes,
                fallback_kw=standby_kw,
            )
        return standby_kw

    available_kwh = max(0.0, (soc - min_soc) / 100.0 * capacity_kwh)
    export_cap_kwh: float | None = None
    if export_hours is not None and float(export_hours) > 0:
        export_cap_kwh = discharge_power_kw * float(export_hours)

    budget = max(1, int(max_windows))
    charge_windows = max(0, int(charge_windows))
    discharge_windows = max(0, int(discharge_windows))
    per_day_discharge = export_cap_kwh is not None

    indexed = list(enumerate(future))

    # -- charge, hold or leave alone: pick the cheapest of the three.
    #
    # The old gate compared the average charge price with the most expensive
    # hour. That ignores the measured load and the way the inverter drains the
    # battery to cover the house when no window is active. With a load forecast
    # we simulate the whole horizon instead: leave the battery alone, charge the
    # cheapest quarter hours, or hold it back for a peak with a small charge
    # window (without one the inverter would self-consume the energy away).
    charge_idx: list[int] = []
    discharge_idx: list[int] = []
    charge_avg = 0.0
    reference_avg = 0.0
    skipped_charge = False
    hold_run: tuple[int, int] | None = None
    choice: _ChargeChoice | None = None
    usable_kwh = max(0.0, (target_soc - min_soc) / 100.0 * capacity_kwh)
    soc_above_min = max(0.0, (soc - min_soc) / 100.0 * capacity_kwh)

    # Battery energy budget for the full days covered by the price horizon:
    # required battery energy = total house load - expected PV input.
    # Forced discharge is only allowed from battery energy above that reserve.
    horizon_days = sorted({slot.time.date() for slot in future})
    horizon_day_loads: list[tuple[dt.date, float]] = []
    total_house_load_kwh = 0.0
    for day in horizon_days:
        day_start = dt.datetime.combine(day, dt.time(0, 0), tzinfo=now.tzinfo)
        day_kwh = _drain_kwh(day_start, day_start + dt.timedelta(days=1))
        horizon_day_loads.append((day, day_kwh))
        total_house_load_kwh += day_kwh
    expected_pv_kwh = max(0.0, float(pv_credit_kwh))
    if pv_profile:
        pv_total = 0.0
        for slot in future:
            key = slot.time.replace(second=0, microsecond=0)
            pv_total += max(0.0, float(pv_profile.get(key, 0.0))) * 0.5
        expected_pv_kwh = max(expected_pv_kwh, pv_total)
    required_battery_budget_kwh = max(0.0, total_house_load_kwh - expected_pv_kwh)
    forced_discharge_kwh = max(0.0, available_kwh - required_battery_budget_kwh)

    # A 1% trickle charge was meant to reserve energy, but it won over real
    # overnight charging and read as "pause" to the user. Night charging and
    # self consumption cover the peak instead.
    hold_kw = 0.0

    simulate = (profile is not None or standby_kw > 0.0) and capacity_kwh > 0
    if simulate and soc < target_soc:
        choice = _choose_charge(
            indexed,
            future,
            profile,
            standby_kw,
            slot_minutes,
            now=now,
            soc_kwh=soc_above_min,
            usable_kwh=usable_kwh,
            charge_kw=charge_power_kw,
            discharge_kw=discharge_power_kw,
            rte=rte,
            battery_cost_per_kwh=battery_cost_per_kwh,
            hold_kw=hold_kw if soc_above_min > 0 else 0.0,
            pv_credit_kwh=pv_credit_kwh,
            pv_profile=pv_profile,
            max_blocks=len(horizon_days) if charge_windows > 0 else 0,
        )
        charge_idx = list(choice.charge)
        hold_run = choice.hold

        # Spec: if expected energy usage > available battery energy (usable 24kWh),
        # charge cheapest slots so there is enough energy for the rest of the day.
        # Conservative PV (50%) reduces expected load (house first).
        expected_load_kwh = sum(
            _slot_load_kwh(profile, standby_kw, s.time, slot_minutes) for s in future
        )
        if pv_profile:
            solar_kwh = 0.0
            for s in future:
                key = s.time.replace(second=0, microsecond=0)
                solar_kwh += max(0.0, float(pv_profile.get(key, 0.0))) * 0.5
            solar_kwh = min(expected_load_kwh, solar_kwh)
        else:
            solar_kwh = min(expected_load_kwh, max(0.0, pv_credit_kwh))
        net_need_kwh = max(0.0, expected_load_kwh - solar_kwh)
        deficit_kwh = max(0.0, net_need_kwh - soc_above_min)
        if deficit_kwh > 1e-6 and charge_power_kw > 0 and not charge_idx:
            per_slot_stored = max(0.001, charge_power_kw * rte * slot_hours)
            room_kwh = max(0.0, usable_kwh - soc_above_min)
            needed_energy = min(deficit_kwh, room_kwh)
            needed_slots = (
                min(len(future), math.ceil(needed_energy / per_slot_stored))
                if needed_energy > 1e-6
                else 0
            )
            if needed_slots > 0:
                cheapest = _select_indices(indexed, needed_slots, cheapest=True)
                merged = sorted(set(charge_idx) | set(cheapest))
                charge_idx = merged

        # High-price zone rule: if price >= threshold in consecutive slots and
        # predicted usage in that zone <= usable battery energy, charge to 100%
        # before zone so battery covers it.
        high_thr = max(0.0, float(high_price_threshold))
        if high_thr > 0 and future:
            # runs of consecutive slots above threshold
            run_start = None
            for i, s in enumerate(future):
                high = s.price >= high_thr
                if high and run_start is None:
                    run_start = i
                end_run = (not high and run_start is not None) or (high and i == len(future)-1)
                if end_run and run_start is not None:
                    run_end = i if high and i == len(future)-1 else i-1
                    zone_load = sum(_slot_load_kwh(profile, standby_kw, future[j].time, slot_minutes) for j in range(run_start, run_end+1))
                    zone_solar = 0.0
                    if pv_profile:
                        for j in range(run_start, run_end+1):
                            key = future[j].time.replace(second=0, microsecond=0)
                            zone_solar += max(0.0, float(pv_profile.get(key, 0.0))) * 0.5
                    zone_net = max(0.0, zone_load - zone_solar)
                    # If spread in horizon is very large (>0.75), force full cover.
                    prices_only = [sl.price for sl in future]
                    spread = (max(prices_only) - min(prices_only)) if prices_only else 0.0
                    must_cover = zone_net <= usable_kwh or spread >= 0.75
                    if must_cover and zone_net > 0 and charge_power_kw > 0:
                        needed = max(0.0, min(usable_kwh, zone_net) - soc_above_min)
                        # for big spread, prefer full battery
                        if spread >= 0.75:
                            needed = max(needed, usable_kwh - soc_above_min)
                        if needed > 1e-6:
                            per_slot_stored = max(0.001, charge_power_kw * rte * slot_hours)
                            n = min(run_start, math.ceil(needed / per_slot_stored))
                            if n > 0:
                                before = [(idx, sl) for idx, sl in indexed if idx < run_start]
                                extra = _select_indices(before, n, cheapest=True)
                                charge_idx = sorted(set(charge_idx) | set(extra))
                    run_start = None

        if charge_idx:
            charge_avg = sum(future[i].price for i in charge_idx) / len(charge_idx)
    elif soc < target_soc and capacity_kwh > 0:
        # No load forecast: keep the historical price-average gate. It cannot
        # model self-consumption, so it only compares the charge price with the
        # expensive hours, and existing behaviour is preserved.
        n_charge = min(
            len(future),
            math.ceil(
                (target_soc - soc)
                / 100.0
                * capacity_kwh
                / max(0.1, charge_power_kw * rte * slot_hours)
            ),
        )
        for _ in range(16):
            if n_charge <= 0:
                break
            candidate = _select_indices(indexed, n_charge, cheapest=True)
            start_slot = future[min(candidate)].time
            stop_slot = future[max(candidate)].time + dt.timedelta(
                minutes=slot_minutes
            )
            # The battery is drained by the house load between now and the first
            # charge slot, so it has to start lower than the current state of
            # charge would suggest.
            soc_start = min(
                target_soc,
                max(
                    min_soc,
                    soc - _drain_kwh(now, start_slot) / capacity_kwh * 100.0,
                ),
            )
            stored_needed = (target_soc - soc_start) / 100.0 * capacity_kwh
            # The load during the charge window eats into the net charge rate, so
            # the window is sized from the real load there, not the flat standby.
            net_charge_kw = charge_power_kw * rte - _load_kw(start_slot, stop_slot)
            n_new = (
                min(
                    len(future),
                    max(0, math.ceil(stored_needed / net_charge_kw / slot_hours)),
                )
                if net_charge_kw > 0
                else 0
            )
            if n_new == n_charge:
                break
            n_charge = n_new
        if n_charge > 0:
            charge_idx = _select_indices(indexed, n_charge, cheapest=True)
            charge_avg = sum(future[i].price for i in charge_idx) / len(charge_idx)
            used = set(charge_idx)
            rest = [(i, slot) for i, slot in indexed if i not in used]
            reference = _select_indices(rest, len(charge_idx), cheapest=False)
            reference_avg = (
                sum(future[i].price for i in reference) / len(reference)
                if reference
                else charge_avg
            )
            # A kWh from the grid is about 1/RTE more expensive once the losses
            # are counted, and battery wear adds ``battery_cost_per_kwh`` on top.
            # Only charge when the stored kWh still beats the price we would pay
            # later (a later purchase does not wear the battery). Otherwise the
            # battery stays as it is. With no losses and no battery cost,
            # charging is never harmful, so the gate is skipped and the
            # historical behaviour is kept.
            if (rte < 1.0 or battery_cost_per_kwh > 0) and (
                (charge_avg + battery_cost_per_kwh) / rte >= reference_avg
            ):
                charge_idx = []
                skipped_charge = True

    charge_runs = (
        _merge_runs(_group_runs(charge_idx), charge_windows * len(horizon_days))
        if charge_idx and charge_windows
        else []
    )

    used = set(charge_idx)
    remaining = [(index, slot) for index, slot in indexed if index not in used]

    # Exporting only pays off when the expensive hour clears the price the energy
    # cost to buy, plus the battery wear, by at least the required spread. When
    # nothing was charged, the cheapest remaining slot is the opportunity cost of
    # the stored energy (what a replacement kWh would cost). RTE: buying 1 kWh
    # delivers only rte kWh to the battery, so effective cost per discharged kWh
    # is (import_price + battery_cost) / rte.
    if charge_idx:
        reference_buy = (charge_avg + battery_cost_per_kwh) / rte
    else:
        cheapest_import = min((slot.price for _, slot in remaining), default=0.0)
        reference_buy = (cheapest_import + battery_cost_per_kwh) / rte
    export_floor = (
        reference_buy + export_min_spread if export_min_spread > 0 else None
    )
    candidates = remaining
    export_skipped = False
    if export_floor is not None:
        # The tolerance keeps an exact threshold (e.g. 0.30) from being lost to
        # floating-point rounding.
        candidates = [
            (index, slot)
            for index, slot in remaining
            if float(slot.export_price) + 1e-9 >= export_floor
        ]
        export_skipped = (
            forced_discharge_kwh > 0 and bool(remaining) and not candidates
        )
    if hold_run is not None:
        # The energy is being held for the peak at the end of the hold, so do
        # not export it on an earlier peak that the hold window covers.
        candidates = [
            (index, slot) for index, slot in candidates if index > hold_run[1]
        ]

    if export_cap_kwh is not None:
        # One capped, contiguous window per day so the export budget is spread
        # over the days instead of being spent on a single peak.
        discharge_runs = (
            _discharge_runs_per_day(
                candidates,
                discharge_per_slot=discharge_per_slot,
                total_energy_kwh=forced_discharge_kwh,
                per_day_energy_kwh=export_cap_kwh,
                max_runs=discharge_windows * len(horizon_days),
            )
            if discharge_windows
            else []
        )
    else:
        count = (
            min(
                len(candidates),
                math.ceil(forced_discharge_kwh / discharge_per_slot),
            )
            if forced_discharge_kwh > 0
            else 0
        )
        discharge_idx = _select_indices(candidates, count, cheapest=False)
        discharge_runs = (
            _merge_runs(_group_runs(discharge_idx), discharge_windows * len(horizon_days))
            if discharge_idx and discharge_windows
            else []
        )

    # -- bulb discharge: price > 4x day min => reserve self-consumption, export rest
    bulb_discharge_pct: dict[int, int] = {}
    if capacity_kwh > 0 and discharge_power_kw > 0 and forced_discharge_kwh > 0:
        by_day_prices: dict[dt.date, list[tuple[int, PriceSlot]]] = {}
        for i, s in enumerate(future):
            by_day_prices.setdefault(s.time.date(), []).append((i, s))
        for day, items in by_day_prices.items():
            day_min = min(float(s.export_price) for _, s in items)
            if day_min <= 1e-12:
                continue
            bulb = [(i, s) for i, s in items if float(s.export_price) > day_min * 4.0 + 1e-9]
            if not bulb:
                continue
            bulb.sort(key=lambda x: x[0])
            first_bulb = bulb[0][0]
            last_bulb = bulb[-1][0]
            # reserve house load through whole bulb (priority 1)
            load_kwh = 0.0
            for i in range(first_bulb, last_bulb + 1):
                load_kwh += _slot_load_kwh(profile, standby_kw, future[i].time, slot_minutes)
            # predicted SOC at first bulb
            s_kwh = max(0.0, min(usable_kwh, soc_above_min))
            hset = set(range(hold_run[0], hold_run[1] + 1)) if hold_run is not None else set()
            cset = set(charge_idx)
            dset = set(discharge_idx)
            for idx in range(max(0, first_bulb)):
                slot = future[idx]
                load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
                if idx in cset and s_kwh < usable_kwh - 1e-9:
                    kw = max(0.0, charge_power_kw)
                    if usable_kwh > 0:
                        frac = max(0.0, min(1.0, s_kwh / usable_kwh))
                        if frac >= 0.9:
                            kw *= max(0.1, 1.0 - (frac - 0.9) / 0.1 * 0.9)
                    s_kwh = min(usable_kwh, s_kwh + kw * slot_hours * rte)
                elif idx in hset:
                    room = max(0.0, usable_kwh - s_kwh)
                    drawn = min(max(0.0, hold_kw) * slot_hours, room / max(rte, 1e-9))
                    s_kwh = min(usable_kwh, s_kwh + drawn * rte)
                elif idx in dset:
                    s_kwh = max(0.0, s_kwh - min(max(0.0, discharge_power_kw) * slot_hours, s_kwh))
                else:
                    s_kwh = max(0.0, s_kwh - min(load, s_kwh, max(0.0, discharge_power_kw) * slot_hours))
            export_kwh = min(
                max(0.0, s_kwh - load_kwh), forced_discharge_kwh
            )
            # assign discharge: highest price gets 100% (capped 70), others load+20%
            bulb_by_price = sorted(bulb, key=lambda x: x[1].price, reverse=True)
            for rank, (i, s) in enumerate(bulb_by_price):
                load_kw = _slot_load_kwh(profile, standby_kw, s.time, slot_minutes) / max(slot_hours, 1e-9)
                base_pct = (load_kw / max(discharge_power_kw, 1e-9)) * 100.0 + 20.0
                pct = 100.0 if rank == 0 else base_pct
                pct = max(0.0, min(70.0, pct))
                # cap by available export energy
                if export_kwh <= 1e-9:
                    pct = min(pct, (load_kw / max(discharge_power_kw, 1e-9)) * 100.0)
                bulb_discharge_pct[i] = int(round(max(0.0, min(100.0, pct))))
                export_kwh -= max(0.0, (pct / 100.0 * discharge_power_kw) - load_kw) * slot_hours

    # -- extra charge: fill before long expensive window if profitable -----
    extra_charge_idx: list[int] = []
    extra_charge_runs: list[tuple[int, int]] = []
    if capacity_kwh > 0 and charge_windows > 0 and soc < target_soc:
        _hold_set = set(range(hold_run[0], hold_run[1] + 1)) if hold_run is not None else set()
        used_all = set(charge_idx) | set(discharge_idx) | _hold_set
        # look for expensive future peaks and see if earlier cheaper slots pay off
        peak_indices = [i for i, _ in indexed if i not in used_all]
        if peak_indices:
            peak_price = max(future[i].price for i in peak_indices)
            # candidate charge slots: not used, cheaper than peak after losses+cost
            threshold = peak_price * rte - battery_cost_per_kwh
            cand = [
                (i, future[i])
                for i in peak_indices
                if future[i].price + 1e-9 < threshold and (peak_price - future[i].price) >= 0.08
            ]
            # only before highest-priced peak, within 8 hours
            peak_i = max(peak_indices, key=lambda i: future[i].price)
            cand = [(i, s) for i, s in cand if 0 < (peak_i - i) <= 32]
            if cand:
                needed_kwh = max(0.0, usable_kwh - len(charge_idx) * charge_power_kw * rte * slot_hours)
                if needed_kwh > 0:
                    n_extra = min(len(cand), max(1, math.ceil(needed_kwh / max(0.1, charge_power_kw * rte * slot_hours))), 8)
                    picked = sorted(cand, key=lambda x: x[1].price)[:n_extra]
                    extra_charge_idx = sorted(i for i, _ in picked if i not in set(discharge_idx))
                    extra_charge_runs = _merge_runs(_group_runs(extra_charge_idx), max(1, charge_windows)) if extra_charge_idx else []
                    if extra_charge_runs:
                        extra_charge_note = translate(
                            lang,
                            "plan.extra_charge_note",
                            slots=len(extra_charge_idx),
                            peak=peak_price,
                        )
                elif needed_kwh <= 0:
                    extra_charge_note = translate(
                        lang, "plan.extra_charge_capacity_covered", peak=peak_price
                    )
            elif peak_price - min((s.price for _, s in cand), default=peak_price) < 0.08:
                extra_charge_note = translate(
                    lang, "plan.extra_charge_moderate", peak=peak_price
                )
        if peak_indices and not extra_charge_runs and 'extra_charge_note' not in locals():
            extra_charge_note = translate(
                lang, "plan.extra_charge_no_profitable", peak=peak_price
            )
    if 'extra_charge_note' not in locals():
        extra_charge_note = None

    # Protective charge: price spike > 2.5x avg of 24 lowest of day -> top to 100%.
    protective_note = None
    protective_charge_idx: list[int] = []
    if capacity_kwh > 0 and charge_windows > 0:
        def _soc_before_peak(end_i: int, extra: set[int]) -> float:
            s_kwh = max(0.0, min(usable_kwh, soc_above_min))
            hset = set(range(hold_run[0], hold_run[1] + 1)) if hold_run is not None else set()
            cset = set(charge_idx) | set(extra_charge_idx) | set(extra)
            dset = set(discharge_idx)
            for idx in range(max(0, end_i)):
                slot = future[idx]
                load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
                if idx in cset and s_kwh < usable_kwh - 1e-9:
                    kw = max(0.0, charge_power_kw)
                    if usable_kwh > 0:
                        frac = max(0.0, min(1.0, s_kwh / usable_kwh))
                        if frac >= 0.9:
                            kw *= max(0.1, 1.0 - (frac - 0.9) / 0.1 * 0.9)
                    s_kwh = min(usable_kwh, s_kwh + kw * slot_hours * rte)
                    s_kwh = max(0.0, s_kwh - min(load, s_kwh, max(0.0, discharge_power_kw) * slot_hours) * 0.0)  # load covered by grid in charge
                elif idx in hset:
                    room = max(0.0, usable_kwh - s_kwh)
                    drawn = min(max(0.0, hold_kw) * slot_hours, room / max(rte, 1e-9))
                    s_kwh = min(usable_kwh, s_kwh + drawn * rte)
                elif idx in dset:
                    discharge = min(max(0.0, discharge_power_kw) * slot_hours, s_kwh)
                    s_kwh = max(0.0, s_kwh - discharge)
                    # grid covers rest of load
                else:
                    discharge = min(load, s_kwh, max(0.0, discharge_power_kw) * slot_hours)
                    s_kwh = max(0.0, s_kwh - discharge)
            return min_soc + (s_kwh / capacity_kwh * 100.0) if capacity_kwh > 0 else min_soc

        by_day: dict[dt.date, list[tuple[int, float]]] = {}
        for i, s in enumerate(future):
            by_day.setdefault(s.time.date(), []).append((i, s.price))
        for day, items in by_day.items():
            prices_day = sorted(p for _, p in items)
            low_n = prices_day[:24] if len(prices_day) >= 24 else prices_day
            avg_low = sum(low_n) / len(low_n) if low_n else 0.0
            if avg_low <= 1e-12:
                continue
            threshold_p = avg_low * 2.5
            peaks = [
                (i, p)
                for i, p in items
                if p > threshold_p
                and (
                    future[i].time.hour >= 13
                    or (
                        high_price_force_start is not None
                        and future[i].time >= high_price_force_start
                    )
                )
            ]
            if not peaks:
                continue
            first_peak_i = min(i for i, _ in peaks)
            last_peak_i = max(i for i, _ in peaks)
            protect_target = 100.0
            _hold_set2 = set(range(hold_run[0], hold_run[1] + 1)) if hold_run is not None else set()
            used_prot = set(charge_idx) | set(extra_charge_idx) | set(discharge_idx) | _hold_set2 | set(protective_charge_idx)
            soc_before = _soc_before_peak(first_peak_i, set(protective_charge_idx))
            if soc_before >= protect_target - 1e-6:
                protective_note = translate(
                    lang,
                    "plan.protective_already",
                    day=f"{day:%Y-%m-%d}",
                    avg=avg_low,
                    soc=soc_before,
                )
                continue
            peak_set = {i for i, _ in peaks}
            cand2 = [
                (i, future[i])
                for i in range(last_peak_i)
                if i not in used_prot and i not in peak_set and future[i].price <= threshold_p
            ]
            cand2.sort(key=lambda x: x[1].price)
            added = 0
            for i, _ in cand2:
                protective_charge_idx.append(i)
                added += 1
                soc_before = _soc_before_peak(first_peak_i, set(protective_charge_idx))
                if soc_before >= protect_target - 1e-6:
                    break
            if added > 0:
                protective_note = translate(
                    lang,
                    "plan.protective_added",
                    avg=avg_low,
                    day=f"{day:%Y-%m-%d}",
                    soc=soc_before,
                )
            else:
                protective_note = translate(
                    lang,
                    "plan.protective_no_slots",
                    day=f"{day:%Y-%m-%d}",
                    avg=avg_low,
                    soc=soc_before,
                )
    protective_charge_idx = sorted(set(protective_charge_idx))
    protective_charge_runs = _group_runs(protective_charge_idx) if protective_charge_idx else []

    # -- standby at minimum SOC: hold the reserve with a 1% charge window --
    # Once the battery reaches min_soc, normal general mode would keep drawing
    # from it. A 1% charge window makes the inverter hold that reserve and lets
    # the grid supply the house load instead.
    standby_runs: list[tuple[int, int]] = []
    if capacity_kwh > 0 and future:
        planned_charge_slots = (
            set(charge_idx) | set(extra_charge_idx) | set(protective_charge_idx)
        )
        hold_set = (
            set(range(hold_run[0], hold_run[1] + 1))
            if hold_run is not None
            else set()
        )
        planned_discharge_slots = set(discharge_idx)
        for run_start, run_stop in discharge_runs:
            planned_discharge_slots.update(range(run_start, run_stop + 1))
        for idx, pct in bulb_discharge_pct.items():
            if pct > 0:
                planned_discharge_slots.add(idx)
        soc_kwh = max(0.0, min(usable_kwh, soc_above_min))
        in_standby = False
        standby_start: int | None = None
        for idx, slot in enumerate(future):
            is_hold = idx in hold_set
            is_charge = idx in planned_charge_slots
            is_discharge = idx in planned_discharge_slots
            if soc_kwh <= 1e-9 and not is_charge and not is_hold and not is_discharge:
                if not in_standby:
                    in_standby = True
                    standby_start = idx
                continue
            if in_standby and (is_charge or is_hold or is_discharge):
                if standby_start is not None and idx - 1 >= standby_start:
                    standby_runs.append((standby_start, idx - 1))
                in_standby = False
                standby_start = None
            load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
            if is_hold:
                # A hold window keeps the battery energy in place (the 1%
                # trickle only holds it; grid supplies house load).
                pass
            elif is_charge:
                kw = max(0.0, charge_power_kw)
                if usable_kwh > 0:
                    frac = max(0.0, min(1.0, soc_kwh / usable_kwh))
                    if frac >= 0.9:
                        kw *= max(0.1, 1.0 - (frac - 0.9) / 0.1 * 0.9)
                soc_kwh = min(usable_kwh, soc_kwh + kw * rte * slot_hours)
            elif is_discharge:
                soc_kwh = max(
                    0.0, soc_kwh - max(0.0, discharge_power_kw) * slot_hours
                )
            else:
                discharge = min(
                    load, soc_kwh, max(0.0, discharge_power_kw) * slot_hours
                )
                soc_kwh = max(0.0, soc_kwh - discharge)
        if in_standby and standby_start is not None:
            standby_runs.append((standby_start, len(future) - 1))

    # -- explicit pause between separate charge runs on the same day --------
    # Outside programmed windows the inverter falls back to general mode and
    # self-consumes the battery. A 1% charge window holds the battery between
    # two charge windows, so energy charged in the first window is still there
    # for the next cheap window instead of draining away during the gap.
    pause_runs: list[tuple[int, int]] = []
    charge_action_runs: list[tuple[int, int]] = []
    for run_start, run_stop in sorted(
        [*charge_runs, *extra_charge_runs, *protective_charge_runs]
    ):
        if charge_action_runs and run_start <= charge_action_runs[-1][1] + 1:
            charge_action_runs[-1] = (
                charge_action_runs[-1][0],
                max(charge_action_runs[-1][1], run_stop),
            )
        else:
            charge_action_runs.append((run_start, run_stop))
    if len(charge_action_runs) >= 2:
        occupied: set[int] = set()
        if hold_run is not None:
            occupied.update(range(hold_run[0], hold_run[1] + 1))
        for run_start, run_stop in standby_runs:
            occupied.update(range(run_start, run_stop + 1))
        for run_start, run_stop in discharge_runs:
            occupied.update(range(run_start, run_stop + 1))
        occupied.update(idx for idx, pct in bulb_discharge_pct.items() if pct > 0)
        for (_, run_a_stop), (run_b_start, _) in zip(
            charge_action_runs, charge_action_runs[1:]
        ):
            if future[run_a_stop].time.date() != future[run_b_start].time.date():
                continue
            gap_start = run_a_stop + 1
            gap_end = run_b_start - 1
            if gap_start > gap_end:
                continue
            max_gap_slots = max(
                1, int(round(MAX_PAUSE_GAP_MINUTES / max(1, slot_minutes)))
            )
            if gap_end - gap_start + 1 > max_gap_slots:
                # Leave long gaps unprogrammed: general mode lets the battery
                # cover house load / discharge instead of holding it via 1%.
                continue
            cursor = gap_start
            while cursor <= gap_end:
                if cursor in occupied:
                    cursor += 1
                    continue
                pause_start = cursor
                while cursor <= gap_end and cursor not in occupied:
                    cursor += 1
                pause_runs.append((pause_start, cursor - 1))

    # -- reasoning ---------------------------------------------------------
    notes: list[str] = []
    if standby_runs:
        notes.append(translate(lang, "plan.standby_charge_note", soc=min_soc))
    notes.append(
        translate(
            lang,
            "plan.budget_note",
            load=total_house_load_kwh,
            days=len(horizon_day_loads),
            avg=(
                total_house_load_kwh / len(horizon_day_loads)
                if horizon_day_loads
                else 0.0
            ),
            pv=expected_pv_kwh,
            need=required_battery_budget_kwh,
            avail=available_kwh,
            forced=forced_discharge_kwh,
        )
    )
    if horizon_day_loads:
        table_lines = [
            translate(lang, "plan.budget_table_title"),
            "| "
            + " | ".join(
                (
                    translate(lang, "plan.budget_table_col_day"),
                    translate(lang, "plan.budget_table_col_load"),
                    translate(lang, "plan.budget_table_col_source"),
                )
            )
            + " |",
            "|---|---|---|",
        ]
        for day, kwh in horizon_day_loads:
            source = _profile_source_label(profile, day, lang, standby_kw)
            table_lines.append(f"| {day:%Y-%m-%d} | {kwh:.1f} kWh | {source} |")
        table_lines.append(
            "| "
            + translate(lang, "plan.budget_table_total")
            + f" | {total_house_load_kwh:.1f} kWh | "
            + translate(
                lang,
                "plan.budget_table_summary",
                days=len(horizon_day_loads),
                avg=(
                    total_house_load_kwh / len(horizon_day_loads)
                    if horizon_day_loads
                    else 0.0
                ),
            )
            + " |"
        )
        notes.append("\n".join(table_lines))
    if protective_note:
        notes.append(protective_note)
    if extra_charge_note:
        notes.append(extra_charge_note)
    if skipped_charge:
        notes.append(
            translate(
                lang,
                "plan.skipped_charge",
                charge=charge_avg,
                rte=rte * 100,
                reference=reference_avg,
            )
        )
    elif soc >= target_soc:
        notes.append(translate(lang, "plan.already_target", soc=soc))
    elif choice is not None:
        if hold_run is not None:
            hold_stop = future[hold_run[1]].time + dt.timedelta(
                minutes=slot_minutes
            )
            notes.append(
                translate(
                    lang,
                    "plan.hold_worth_it",
                    stop=f"{hold_stop:%H:%M}",
                    cost=choice.cost,
                    baseline=choice.baseline,
                    saving=choice.baseline - choice.cost,
                )
            )
        elif charge_idx:
            charged_kwh = len(charge_idx) * charge_power_kw * slot_hours
            charge_stop = future[max(charge_idx)].time + dt.timedelta(
                minutes=slot_minutes
            )
            notes.append(
                translate(
                    lang,
                    "plan.charge_note",
                    soc=soc,
                    target=target_soc,
                    standby=_load_kw(now, charge_stop),
                    rte=rte * 100,
                    kwh=charged_kwh,
                )
            )
            saving = choice.baseline - choice.cost
            if choice.morning_peak:
                notes.append(translate(lang, "plan.morning_peak_charge"))
            elif saving > 0:
                notes.append(
                    translate(
                        lang,
                        "plan.charge_worth_it",
                        cost=choice.cost,
                        baseline=choice.baseline,
                        saving=saving,
                    )
                )
            else:
                notes.append(
                    translate(
                        lang, "plan.full_charge_budget", slots=len(charge_idx)
                    )
                )
        else:
            best_charge = (
                choice.charge_cost
                if choice.charge_cost is not None
                else choice.baseline
            )
            notes.append(
                translate(
                    lang,
                    "plan.charge_not_worth_it",
                    cost=best_charge,
                    baseline=choice.baseline,
                )
            )
    elif charge_idx:
        charged_kwh = len(charge_idx) * charge_power_kw * slot_hours
        charge_stop = future[max(charge_idx)].time + dt.timedelta(minutes=slot_minutes)
        notes.append(
            translate(
                lang,
                "plan.charge_note",
                soc=soc,
                target=target_soc,
                standby=_load_kw(now, charge_stop),
                rte=rte * 100,
                kwh=charged_kwh,
            )
        )
    else:
        notes.append(
            translate(lang, "plan.no_cheap_hours", soc=soc, target=target_soc)
        )
    if pv_credit_kwh > 0:
        notes.append(translate(lang, "plan.pv_note", pv=pv_credit_kwh))
    if export_cap_kwh is not None and available_kwh > export_cap_kwh:
        notes.append(
            translate(
                lang,
                "plan.export_cap_note",
                cap=export_cap_kwh,
                hours=float(export_hours),
                avail=available_kwh,
                min_soc=min_soc,
            )
        )
    elif available_kwh > 0:
        notes.append(
            translate(
                lang, "plan.available_note", avail=available_kwh, min_soc=min_soc
            )
        )
    # Make the pricing calculation visible. These notes travel with the plan to
    # the planner card and into the activity log, so the user can see why the
    # battery did (or did not) export.
    if battery_cost_per_kwh > 0 or export_min_spread > 0:
        notes.append(
            translate(
                lang,
                "plan.battery_cost_note",
                cost=battery_cost_per_kwh,
                spread=export_min_spread,
            )
        )
    if export_floor is not None:
        if export_skipped:
            best_available = max(
                (slot.price for _, slot in remaining), default=0.0
            )
            notes.append(
                translate(
                    lang,
                    "plan.export_skipped",
                    best=best_available,
                    actual=best_available - reference_buy,
                    buy=reference_buy,
                    spread=export_min_spread,
                )
            )
        elif discharge_runs:
            best_export = max(
                (
                    future[index].price
                    for run in discharge_runs
                    for index in range(run[0], run[1] + 1)
                ),
                default=0.0,
            )
            notes.append(
                translate(
                    lang,
                    "plan.export_spread_note",
                    price=best_export,
                    actual=best_export - reference_buy,
                    buy=reference_buy,
                    spread=export_min_spread,
                )
            )
    if profile is not None:
        matched_days = (
            profile.get("days") if isinstance(profile, Mapping) else None
        )
        if isinstance(matched_days, Mapping) and matched_days:
            matches = profile.get("matches") or {}
            parts: list[str] = []
            for day_key in sorted(matched_days):
                info = matches.get(day_key) if isinstance(matches, Mapping) else None
                if not isinstance(info, Mapping):
                    continue
                source = info.get("source_date")
                target_t = info.get("target_temp")
                source_t = info.get("source_temp")
                if source is None or target_t is None or source_t is None:
                    continue
                near = ""
                if not info.get("exact"):
                    near = translate(lang, "plan.profile_nearest")
                parts.append(
                    translate(
                        lang,
                        "plan.profile_matched_item",
                        day=day_key,
                        target=float(target_t),
                        source=source,
                        source_temp=float(source_t),
                        near=near,
                    )
                )
            if parts:
                head = translate(lang, "plan.load_profile_head")
                notes.append(
                    translate(
                        lang,
                        "plan.profile_matched_line",
                        head=head,
                        parts="; ".join(parts),
                    )
                )
        else:
            flat_profile = (
                profile.get("flat", profile) if isinstance(profile, Mapping) else profile
            )
            if isinstance(flat_profile, (list, tuple)):
                daily = _profile_daily_kwh(flat_profile, slot_minutes=slot_minutes)
                notes.append(
                    translate(
                        lang,
                        "plan.profile_note",
                        load=daily / 24.0,
                        kwh=daily,
                    )
                )
            if isinstance(profile, Mapping) and profile.get("temp_bins"):
                day_temps = profile.get("day_temps") or {}
                temp_c = day_temps.get(
                    now.date().isoformat(), profile.get("default_temp_c")
                )
                if temp_c is not None:
                    bin_c = float(profile.get("bin_c", 1.0))
                    bin_t = int(
                        round(float(temp_c) / max(0.5, bin_c)) * max(0.5, bin_c)
                    )
                    resolved = _resolve_profile(profile, now)
                    if isinstance(resolved, (list, tuple)):
                        step = max(1, int(slot_minutes))
                        start_idx = (now.hour * 60 + now.minute) // step
                        parts = []
                        for i in range(start_idx, 96):
                            h, m = divmod(i * step, 60)
                            if h >= 24:
                                break
                            val = float(resolved[i]) if i < len(resolved) else 0.0
                            parts.append(f"{h:02d}:{m:02d} {val:.2f}kW")
                        if parts:
                            notes.append(
                                translate(
                                    lang,
                                    "plan.profile_temp_line",
                                    head=translate(lang, "plan.load_profile_head"),
                                    temp=float(temp_c),
                                    bin=bin_t,
                                    values=", ".join(parts),
                                )
                            )
    elif standby_kw > 0:
        notes.append(translate(lang, "plan.standby_note", standby=standby_kw))

    planned: list[tuple[str, tuple[int, int], float, int]] = []
    for run in charge_runs:
        planned.append(("charge", run, charge_power_kw, power_percent))
    for run in protective_charge_runs:
        planned.append(("protective_charge", run, charge_power_kw, power_percent))
    for run in extra_charge_runs:
        planned.append(("extra_charge", run, charge_power_kw, power_percent))
    if hold_run is not None:
        planned.append(
            ("hold", hold_run, hold_kw, DEFAULT_HOLD_WINDOW_PERCENT)
        )
    for run in discharge_runs:
        planned.append(("discharge", run, discharge_power_kw, power_percent))
    for run in standby_runs:
        planned.append(
            (
                "standby",
                run,
                charge_power_kw * DEFAULT_HOLD_WINDOW_PERCENT / 100.0,
                DEFAULT_HOLD_WINDOW_PERCENT,
            )
        )
    for run in pause_runs:
        planned.append(
            (
                "pause",
                run,
                charge_power_kw * DEFAULT_HOLD_WINDOW_PERCENT / 100.0,
                DEFAULT_HOLD_WINDOW_PERCENT,
            )
        )
    planned.sort(key=lambda item: item[1][0])

    windows: list[TouWindow] = []
    reasons: list[PlanReason] = []
    for mode, run, power_kw, percent in planned:
        stats = _run_stats(run, future, slot_minutes, power_kw)
        # A hold is a physical charge window at a trickle; only the explanation
        # and the per-day overview call it "hold".
        physical_mode = (
            "charge"
            if mode in (
                "hold",
                "extra_charge",
                "protective_charge",
                "standby",
                "pause",
            )
            else mode
        )
        first_number = len(windows) + 1
        for window in _run_to_windows(
            run, future, slot_minutes, physical_mode, percent
        ):
            windows.append(window)
        if len(windows) < first_number:
            continue
        if mode == "standby":
            text = translate(lang, "plan.standby_reason", soc=min_soc)
        elif mode == "pause":
            text = translate(lang, "plan.pause_reason")
        elif mode == "hold":
            peak = max(
                (slot.price for slot in future[run[1] + 1 :]), default=0.0
            )
            run_stop = future[run[1]].time + dt.timedelta(minutes=slot_minutes)
            text = translate(
                lang,
                "plan.hold_reason",
                start=f"{future[run[0]].time:%H:%M}",
                stop=f"{run_stop:%H:%M}",
                percent=percent,
                kwh=soc_above_min,
                peak=peak,
            )
        elif mode == "protective_charge":
            text = translate(
                lang,
                "plan.protective_reason",
                minutes=stats["minutes"],
                avg=stats["avg_price"],
            )
        elif mode == "extra_charge":
            text = translate(
                lang,
                "plan.extra_charge_reason",
                minutes=stats["minutes"],
                avg=stats["avg_price"],
            )
        elif mode == "charge":
            house_kwh = sum(
                _slot_load_kwh(profile, standby_kw, future[i].time, slot_minutes)
                for i in range(run[0], run[1] + 1)
            )
            text = translate(
                lang,
                "plan.charge_reason",
                minutes=stats["minutes"],
                avg=stats["avg_price"],
                power=power_kw,
                kwh=stats["energy_kwh"] * rte,
                rte=rte * 100,
                house_kwh=house_kwh,
            )
        else:
            revenue = stats["energy_kwh"] * stats["avg_export_price"]
            when = (
                weekday_name(lang, future[run[0]].time.weekday())
                if per_day_discharge
                else translate(lang, "plan.coming_period")
            )
            text = translate(
                lang,
                "plan.discharge_reason",
                minutes=stats["minutes"],
                when=when,
                avg=stats["avg_export_price"],
                power=power_kw,
                kwh=stats["energy_kwh"],
                revenue=revenue,
            )
        # A run that crosses midnight becomes one window per day; explain each
        # of them so the reason list stays aligned with the windows.
        for number in range(first_number, len(windows) + 1):
            reasons.append(PlanReason(window=number, mode=mode, text=text))

    if not windows:
        # Do not say "no windows" as if the planner gave up: name the real
        # reason, which is either a full battery or ECO self-consumption.
        notes.append(
            translate(
                lang,
                "plan.no_windows_target"
                if soc >= target_soc
                else "plan.no_windows_selfuse",
            )
        )

    if bulb_discharge_pct:
        notes.append(translate(lang, "plan.bulb_rule_note"))

    # Lead with a per-day overview so the plan as a whole names which day each
    # window runs on ("vandaag ... en morgen ..."), not just each window's own reason.
    overview = _plan_overview(planned, future, slot_minutes, now.date(), lang)
    if overview:
        notes.insert(0, overview)

    windows = windows[:budget]
    reasons = [reason for reason in reasons if reason.window <= budget]

    # 15-min slot schedule for rolling execution / diagnostics.
    charge_set = set(charge_idx)
    discharge_set = set(discharge_idx)
    extra_set = set(extra_charge_idx)
    protective_set = set(protective_charge_idx)
    standby_set = set()
    for run_start, run_stop in standby_runs:
        standby_set.update(range(run_start, run_stop + 1))
    pause_set = set()
    for run_start, run_stop in pause_runs:
        pause_set.update(range(run_start, run_stop + 1))
    hold_set = set()
    if hold_run is not None:
        hold_set = set(range(hold_run[0], hold_run[1] + 1))
    slot_schedule = []
    for idx, slot in enumerate(future):
        if idx in hold_set:
            mode, pct = "charge", int(DEFAULT_HOLD_WINDOW_PERCENT)
        elif idx in standby_set or idx in pause_set:
            mode, pct = "pause", int(DEFAULT_HOLD_WINDOW_PERCENT)
        elif idx in protective_set:
            mode, pct = "protective_charge", int(power_percent)
        elif idx in extra_set:
            mode, pct = "extra_charge", int(power_percent)
        elif idx in charge_set:
            mode, pct = "charge", int(power_percent)
        elif idx in discharge_set:
            mode, pct = "discharge", int(bulb_discharge_pct.get(idx, power_percent))
        elif idx in bulb_discharge_pct and bulb_discharge_pct[idx] > 0:
            mode, pct = "discharge", int(bulb_discharge_pct[idx])
        else:
            mode, pct = "off", 0
        slot_schedule.append({
            "time": slot.time.isoformat(),
            "mode": mode,
            "power": pct,
        })

    return Plan(
        windows=windows,
        reasons=reasons,
        notes=notes,
        lang=lang,
        export_min_spread=export_min_spread,
        slot_schedule=slot_schedule,
    )



def _aggr_transition(
    action: str,
    energy_kwh: float,
    load_kwh: float,
    pv_kwh: float,
    *,
    usable_kwh: float,
    charge_kw: float,
    discharge_kw: float,
    rte: float,
    slot_hours: float,
    power_percent: int = 100,
) -> tuple[float, float, float, float, float]:
    """Apply one aggressive-plan slot action.

    Returns ``(new_energy, grid_import, total_export, battery_export,
    grid_charge)``. Energy is stored kWh above the hard SOC floor.
    """
    action = str(action or "eco")
    energy = max(0.0, min(usable_kwh, float(energy_kwh)))
    pct = max(0.0, min(100.0, float(power_percent))) / 100.0
    max_charge_kw = max(0.0, float(charge_kw))
    max_discharge_kw = max(0.0, float(discharge_kw))

    # PV serves the house first.
    solar_to_house = min(load_kwh, pv_kwh)
    rem_load = max(0.0, load_kwh - solar_to_house)
    solar_left = max(0.0, pv_kwh - solar_to_house)

    if action == "discharge":
        deliv = min(energy, max_discharge_kw * pct * slot_hours)
        to_house = min(deliv, rem_load)
        batt_export = max(0.0, deliv - to_house)
        grid_import = max(0.0, rem_load - to_house)
        total_export = batt_export + solar_left
        return energy - deliv, grid_import, total_export, batt_export, 0.0

    room = max(0.0, usable_kwh - energy)
    if action in ("charge", "hold"):
        max_input = max_charge_kw * slot_hours
        if action == "charge":
            total_input_limit = max_charge_kw * pct * slot_hours
        else:
            total_input_limit = max_charge_kw * (DEFAULT_HOLD_WINDOW_PERCENT / 100.0) * slot_hours
        solar_into_batt = min(solar_left, max_input, room / max(rte, 1e-9))
        room -= solar_into_batt * rte
        solar_left -= solar_into_batt
        grid_limit = total_input_limit if action == "hold" else max(0.0, total_input_limit - solar_into_batt)
        grid_charge = min(max(0.0, grid_limit), room / max(rte, 1e-9))
        energy += (solar_into_batt + grid_charge) * rte
        grid_import = rem_load + grid_charge
        return energy, grid_import, solar_left, 0.0, grid_charge

    # ECO: solar surplus charges the battery, then the battery covers house load.
    charge_limit = max_charge_kw * slot_hours
    solar_into_batt = min(solar_left, charge_limit, room / max(rte, 1e-9))
    energy += solar_into_batt * rte
    solar_left -= solar_into_batt
    dis = min(rem_load, energy, max_discharge_kw * slot_hours)
    energy -= dis
    grid_import = max(0.0, rem_load - dis)
    return energy, grid_import, solar_left, 0.0, 0.0

def _aggr_slot_prices(
    slot: PriceSlot,
    *,
    export_vat_percent: float,
    export_vat_from: dt.date | None,
) -> tuple[float, float]:
    """Return ``(import_price, effective_export_price)`` for one slot."""
    p_imp = float(slot.price)
    p_exp = float(slot.export_price if slot.export_price is not None else slot.price)
    if (
        export_vat_from is not None
        and slot.time.date() >= export_vat_from
        and export_vat_percent > 0
    ):
        p_exp = p_exp / (1.0 + float(export_vat_percent) / 100.0)
    return p_imp, max(0.0, p_exp)


def _aggr_slot_pv(
    slot_time: dt.datetime,
    pv_profile: Mapping[dt.datetime, float] | None,
    pv_fallback: float,
) -> float:
    if pv_profile:
        key = slot_time.replace(second=0, microsecond=0)
        try:
            return max(0.0, float(pv_profile.get(key, 0.0))) * 0.5
        except Exception:
            return 0.0
    return max(0.0, float(pv_fallback))


def evaluate_plan_cost(
    windows: Sequence[TouWindow],
    prices: Sequence[PriceSlot],
    now: dt.datetime,
    *,
    soc: float,
    capacity_kwh: float = DEFAULT_CAPACITY_KWH,
    min_soc: float = DEFAULT_MIN_SOC,
    target_soc: float = DEFAULT_TARGET_SOC,
    charge_power_kw: float = DEFAULT_CHARGE_KW,
    discharge_power_kw: float = DEFAULT_DISCHARGE_KW,
    standby_kw: float = DEFAULT_STANDBY_KW,
    load_profile: Sequence[float] | Mapping[str, Any] | None = None,
    pv_credit_kwh: float = 0.0,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    export_hours: float | None = DEFAULT_EXPORT_HOURS,
    rte: float = DEFAULT_RTE,
    battery_cost_per_kwh: float = DEFAULT_BATTERY_COST_PER_KWH,
    export_min_spread: float = DEFAULT_EXPORT_MIN_SPREAD,
    export_vat_percent: float = 0.0,
    export_vat_from: dt.date | None = None,
    slot_minutes: int = SLOT_MINUTES,
    end: dt.datetime | None = None,
) -> float:
    """Projected net cost of a set of TOU windows with the aggressive model.

    This is deliberately side-effect free and mirrors the inverter behaviour:
    outside a window the battery self-consumes; charge/discharge windows use
    their configured percentage; the battery never goes below ``min_soc``.
    Grid-charge wear is included and next-year export VAT is applied when due.
    """
    future = [
        slot
        for slot in prices
        if slot.time >= now and (end is None or slot.time < end)
    ]
    if not future:
        return 0.0
    slot_hours = slot_minutes / 60.0
    capacity_kwh = max(0.0, float(capacity_kwh))
    target_soc = min(100.0, max(0.0, float(target_soc)))
    min_soc = min(target_soc, max(0.0, float(min_soc)))
    usable = max(0.0, (target_soc - min_soc) / 100.0 * capacity_kwh)
    soc = min(100.0, max(0.0, float(soc)))
    energy = max(0.0, min(usable, (soc - min_soc) / 100.0 * capacity_kwh))
    rte = min(1.0, max(0.1, float(rte)))
    wear = max(0.0, float(battery_cost_per_kwh))
    pv_fallback = max(0.0, float(pv_credit_kwh)) / len(future)
    temp_profile = load_profile if isinstance(load_profile, Mapping) else None
    profile = load_profile if isinstance(load_profile, Mapping) else list(load_profile or []) or None

    def active_window(slot: dt.datetime) -> TouWindow | None:
        minute = slot.hour * 60 + slot.minute
        bit = day_bit(slot)
        for window in windows:
            if not window.enabled or not (window.mask & bit):
                continue
            start = window.start.hour * 60 + window.start.minute
            stop = window.stop.hour * 60 + window.stop.minute
            if stop <= start:
                stop += 24 * 60
            minute_adj = minute if minute >= start or stop > 24 * 60 else minute + 24 * 60
            if start <= minute_adj < stop:
                return window
        return None

    total = 0.0
    for slot in future:
        load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
        pv = _aggr_slot_pv(slot.time, pv_profile, pv_fallback)
        p_imp, p_exp = _aggr_slot_prices(
            slot,
            export_vat_percent=export_vat_percent,
            export_vat_from=export_vat_from,
        )
        win = active_window(slot.time)
        if win is not None and win.mode == "discharge":
            action = "discharge"
            pct = win.power
        elif win is not None and win.mode in ("charge", "compensate"):
            action = "charge"
            pct = win.power
        else:
            action = "eco"
            pct = 100
        energy, gimp, gexp, bexp, gchg = _aggr_transition(
            action,
            energy,
            load,
            pv,
            usable_kwh=usable,
            charge_kw=charge_power_kw,
            discharge_kw=discharge_power_kw,
            rte=rte,
            slot_hours=slot_hours,
            power_percent=pct,
        )
        pv_export = max(0.0, gexp - bexp)
        batt_rev_price = max(0.0, p_exp - max(0.0, float(export_min_spread)))
        total += (
            gimp * p_imp
            + gchg * wear
            - pv_export * p_exp
            - bexp * batt_rev_price
        )
    return total


def build_aggressive_plan(
    prices: Sequence[PriceSlot],
    now: dt.datetime,
    *,
    soc: float,
    capacity_kwh: float = DEFAULT_CAPACITY_KWH,
    charge_power_kw: float = DEFAULT_CHARGE_KW,
    discharge_power_kw: float = DEFAULT_DISCHARGE_KW,
    target_soc: float = DEFAULT_TARGET_SOC,
    min_soc: float = 30.0,
    pv_credit_kwh: float = 0.0,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    standby_kw: float = DEFAULT_STANDBY_KW,
    load_profile: Sequence[float] | Mapping[str, Any] | None = None,
    export_hours: float | None = DEFAULT_EXPORT_HOURS,
    rte: float = DEFAULT_RTE,
    battery_cost_per_kwh: float = DEFAULT_BATTERY_COST_PER_KWH,
    export_min_spread: float = DEFAULT_EXPORT_MIN_SPREAD,
    export_vat_percent: float = 0.0,
    export_vat_from: dt.date | None = None,
    max_windows: int = 8,
    charge_windows: int = 2,
    discharge_windows: int = 2,
    slot_minutes: int = SLOT_MINUTES,
    power_percent: int = 100,
    lang: str = DEFAULT_LANGUAGE,
    end: dt.datetime | None = None,
) -> Plan:
    """Aggressive peak-shifting planner for the ``$$`` mode.

    Unlike :func:`build_plan`, this is a chronological battery dispatch:
    it keeps a hard SOC floor (30% by default), lets PV charge first, buys
    grid power only when the later avoided cost clears RTE + wear + export
    margin, and exports only when profitable.  Next-year export VAT is applied
    per slot before deciding anything.
    """
    if not prices:
        return Plan(notes=[translate(lang, "plan.no_prices")], lang=lang)
    future = [
        slot
        for slot in prices
        if slot.time >= now and (end is None or slot.time < end)
    ]
    if not future:
        return Plan(notes=[translate(lang, "plan.no_future_prices")], lang=lang)

    slot_hours = slot_minutes / 60.0
    capacity_kwh = max(0.0, float(capacity_kwh))
    target_soc = min(100.0, max(0.0, float(target_soc)))
    min_soc = min(target_soc, max(0.0, float(min_soc)))
    soc = min(100.0, max(0.0, float(soc)))
    usable = max(0.0, (target_soc - min_soc) / 100.0 * capacity_kwh)
    start_energy = max(0.0, min(usable, (soc - min_soc) / 100.0 * capacity_kwh))
    charge_kw = max(0.0, float(charge_power_kw))
    discharge_kw = max(0.0, float(discharge_power_kw))
    rte = min(1.0, max(0.1, float(rte)))
    wear = max(0.0, float(battery_cost_per_kwh))
    export_margin = max(0.0, float(export_min_spread))
    pv_fallback = max(0.0, float(pv_credit_kwh)) / len(future)
    temp_profile = load_profile if isinstance(load_profile, Mapping) else None
    profile = load_profile if isinstance(load_profile, Mapping) else list(load_profile or []) or None

    # 0.1 kWh energy resolution, with loads/PV quantised to the same grid so
    # transitions do not drift from rounding. Export budgets are enforced with
    # an iterative per-day penalty instead of a huge DP state dimension.
    step = 0.1
    n_states = int(math.floor(usable / step + 1e-9)) + 1
    energies = [min(usable, i * step) for i in range(n_states)]
    start_idx = min(n_states - 1, max(0, int(round(start_energy / step))))
    export_cap = None
    if export_hours is not None and float(export_hours) > 0:
        export_cap = max(0.0, discharge_kw * float(export_hours))
    max_ch_steps = max(
        0, int(math.floor(charge_kw * slot_hours * rte / step + 1e-9))
    )
    max_dis_steps = max(
        0, int(math.floor(discharge_kw * slot_hours / step + 1e-9))
    )
    # Run the dispatch DP without an export-cap dimension, then cap each
    # calendar day's battery export afterwards by keeping the highest-value
    # export slots. This keeps the DP fast and avoids unsafe truncation.
    actions_order = ("eco", "hold", "charge", "discharge")
    action_idx = {name: i for i, name in enumerate(actions_order)}
    switch_penalty = 0.03
    dp: dict[tuple[int, int], float] = {(start_idx, action_idx["eco"]): 0.0}
    parents: list[dict[tuple[int, int], tuple[tuple[int, int], str]]] = []
    for slot in future:
        load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
        pv = _aggr_slot_pv(slot.time, pv_profile, pv_fallback)
        load_steps = max(0, int(round(load / step)))
        pv_steps = max(0, int(round(pv / step)))
        p_imp, p_exp = _aggr_slot_prices(
            slot,
            export_vat_percent=export_vat_percent,
            export_vat_from=export_vat_from,
        )
        pv_house = min(load_steps, pv_steps)
        rem_load = load_steps - pv_house
        pv_left = pv_steps - pv_house
        ndp: dict[tuple[int, int], float] = {}
        par: dict[tuple[int, int], tuple[tuple[int, int], str]] = {}
        for (ei, prev_idx), base_cost in dp.items():
            prev_action = actions_order[prev_idx]
            room = n_states - 1 - ei
            candidates: list[tuple[str, int, float]] = []
            # ECO: PV surplus charges, then battery covers house load.
            solar_batt = min(pv_left, max_ch_steps, room)
            e1 = ei + solar_batt
            pv_export = (pv_left - solar_batt) * step
            dis = min(rem_load, e1, max_dis_steps)
            ne = e1 - dis
            gimp = (rem_load - dis) * step
            cost = base_cost + gimp * p_imp - pv_export * p_exp
            candidates.append(("eco", ne, cost))
            # HOLD: 1% trickle charge, battery does not discharge.
            hold_kwh = charge_kw * (DEFAULT_HOLD_WINDOW_PERCENT / 100.0) * slot_hours
            cost = (
                base_cost
                + (rem_load * step + hold_kwh) * p_imp
                + hold_kwh * wear
                - pv_export * p_exp
            )
            candidates.append(("hold", min(n_states - 1, e1), cost))
            # CHARGE: solar first, then grid fills the remaining power budget.
            if room > 0 and max_ch_steps > 0:
                solar_steps = min(pv_left, max_ch_steps, room)
                grid_steps = min(max_ch_steps - solar_steps, room - solar_steps)
                if grid_steps + solar_steps > 0:
                    ne = ei + solar_steps + grid_steps
                    pv_exp = (pv_left - solar_steps) * step
                    grid_charge = grid_steps * step / max(rte, 1e-9)
                    cost = (
                        base_cost
                        + (rem_load * step + grid_charge) * p_imp
                        + grid_charge * wear
                        - pv_exp * p_exp
                    )
                    candidates.append(("charge", ne, cost))
            # DISCHARGE: battery serves house first, surplus is exported.
            if ei > 0 and max_dis_steps > 0:
                dis = min(max_dis_steps, ei)
                to_house = min(dis, rem_load)
                batt_export = dis - to_house
                ne = ei - dis
                gimp = (rem_load - to_house) * step
                pv_exp = pv_left * step
                batt_rev = batt_export * step * max(0.0, p_exp - export_margin)
                cost = (
                    base_cost
                    + gimp * p_imp
                    - pv_exp * p_exp
                    - batt_rev
                )
                candidates.append(("discharge", ne, cost))
            for act, ne, cost in candidates:
                ai = action_idx[act]
                if act != prev_action:
                    cost += switch_penalty
                key = (ne, ai)
                if cost < ndp.get(key, 1e30) - 1e-12:
                    ndp[key] = cost
                    par[key] = ((ei, prev_idx), act)
        dp = ndp
        parents.append(par)
    best_state = min(dp, key=lambda st: dp[st])
    actions_rev: list[str] = []
    state = best_state
    for i in range(len(future) - 1, -1, -1):
        prev_state, action = parents[i][state]
        actions_rev.append(action)
        state = prev_state
    actions_list = list(reversed(actions_rev))

    def _step_house(load: float, pv: float) -> tuple[int, int, int, int]:
        ls = max(0, int(round(load / step)))
        ps = max(0, int(round(pv / step)))
        ph = min(ls, ps)
        return ls - ph, ps - ph, ls, ps

    # Cap battery export per day, preferring the highest export-price slots.
    if export_cap is not None:
        by_day: dict[dt.date, list[tuple[int, float, float]]] = {}
        for i, slot in enumerate(future):
            if actions_list[i] != "discharge":
                continue
            load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
            pv = _aggr_slot_pv(slot.time, pv_profile, pv_fallback)
            rem_load, _pv_left, _, _ = _step_house(load, pv)
            _pi, p_exp = _aggr_slot_prices(
                slot, export_vat_percent=export_vat_percent, export_vat_from=export_vat_from
            )
            # Conservative estimate: full discharge power, capped by house load.
            bexp_kwh = max(0, max_dis_steps - min(max_dis_steps, rem_load)) * step
            by_day.setdefault(slot.time.date(), []).append((i, p_exp, bexp_kwh))
        keep: set[int] = set()
        for day, items in by_day.items():
            total = sum(x[2] for x in items)
            if total <= export_cap + 1e-9:
                keep.update(i for i, _p, _k in items)
                continue
            budget = export_cap
            for i, _price, kwh in sorted(items, key=lambda x: x[1], reverse=True):
                if kwh <= 0:
                    keep.add(i)
                elif kwh <= budget + 1e-9:
                    keep.add(i)
                    budget -= kwh
        # Re-simulate chronologically so removed export slots cannot push the
        # remaining export past the cap or the battery below the floor.
        e_idx = start_idx
        day_used: dict[dt.date, float] = {}
        for i, slot in enumerate(future):
            load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
            pv = _aggr_slot_pv(slot.time, pv_profile, pv_fallback)
            rem_load, pv_left, _ls, _ps = _step_house(load, pv)
            act = actions_list[i]
            if act == "discharge":
                room = n_states - 1 - e_idx
                # actual delivery/export from current simulated state
                dis = min(max_dis_steps, e_idx)
                to_house = min(dis, rem_load)
                bexp = max(0, dis - to_house) * step
                day = slot.time.date()
                if i not in keep or day_used.get(day, 0.0) + bexp > export_cap + 1e-9:
                    actions_list[i] = "eco"
                    act = "eco"
                else:
                    day_used[day] = day_used.get(day, 0.0) + bexp
            # advance simulated energy exactly like the DP transitions
            if act == "eco":
                sol = min(pv_left, max_ch_steps, max(0, n_states - 1 - e_idx))
                e1 = e_idx + sol
                e_idx = e1 - min(rem_load, e1, max_dis_steps)
            elif act == "hold":
                sol = min(pv_left, max_ch_steps, max(0, n_states - 1 - e_idx))
                e_idx = min(n_states - 1, e_idx + sol)
            elif act == "charge":
                room = n_states - 1 - e_idx
                solar_steps = min(pv_left, max_ch_steps, room)
                grid_steps = min(max_ch_steps - solar_steps, room - solar_steps)
                e_idx = e_idx + solar_steps + grid_steps
            elif act == "discharge":
                e_idx = e_idx - min(max_dis_steps, e_idx)

    # Rebuild consistent chosen actions/energies after any cap edits.
    chosen: list[tuple[str, float]] = []
    e_idx = start_idx
    for i, slot in enumerate(future):
        load = _slot_load_kwh(profile, standby_kw, slot.time, slot_minutes)
        pv = _aggr_slot_pv(slot.time, pv_profile, pv_fallback)
        rem_load, pv_left, _ls, _ps = _step_house(load, pv)
        act = actions_list[i]
        chosen.append((act, energies[e_idx]))
        if act == "eco":
            sol = min(pv_left, max_ch_steps, max(0, n_states - 1 - e_idx))
            e1 = e_idx + sol
            e_idx = e1 - min(rem_load, e1, max_dis_steps)
        elif act == "hold":
            sol = min(pv_left, max_ch_steps, max(0, n_states - 1 - e_idx))
            e_idx = min(n_states - 1, e_idx + sol)
        elif act == "charge":
            room = n_states - 1 - e_idx
            solar_steps = min(pv_left, max_ch_steps, room)
            grid_steps = min(max_ch_steps - solar_steps, room - solar_steps)
            e_idx = e_idx + solar_steps + grid_steps
        elif act == "discharge":
            e_idx = e_idx - min(max_dis_steps, e_idx)
    # Any ECO slot at the hard floor becomes a 1% standby charge: the inverter
    # must not keep drawing the reserve below the BMS floor.
    for j, (act, e_start) in enumerate(chosen):
        if act == "eco" and e_start <= 1e-9:
            chosen[j] = ("hold", e_start)

    # Group consecutive actions into runs.
    runs: list[tuple[str, int, int]] = []
    j = 0
    while j < len(chosen):
        act = chosen[j][0]
        k = j
        while k + 1 < len(chosen) and chosen[k + 1][0] == act:
            k += 1
        if act != "eco":
            runs.append((act, j, k))
        j = k + 1

    # Keep the inverter window budget finite. Truncating a run could leave a
    # later discharge without the charge that kept it above 30%, so if the DP
    # produces too many separate runs we fall back safely (coordinator compares
    # with the normal A plan and keeps A when it is cheaper).
    if len(runs) > max(1, int(max_windows)):
        return Plan(
            notes=[translate(lang, "plan.aggressive_fallback")],
            lang=lang,
            export_min_spread=export_min_spread,
        )

    planned: list[tuple[str, tuple[int, int], float, int]] = []
    for act, a, b in runs:
        if act == "discharge":
            planned.append(("discharge", (a, b), discharge_kw, power_percent))
        elif act == "hold":
            planned.append(
                (
                    "standby",
                    (a, b),
                    charge_kw * DEFAULT_HOLD_WINDOW_PERCENT / 100.0,
                    DEFAULT_HOLD_WINDOW_PERCENT,
                )
            )
        else:
            planned.append(("charge", (a, b), charge_kw, power_percent))
    planned.sort(key=lambda item: item[1][0])

    windows: list[TouWindow] = []
    reasons: list[PlanReason] = []
    export_kwh = 0.0
    for mode, run, power_kw, pct in planned:
        stats = _run_stats(run, future, slot_minutes, power_kw)
        physical_mode = "charge" if mode in ("standby",) else mode
        first_number = len(windows) + 1
        for window in _run_to_windows(run, future, slot_minutes, physical_mode, pct):
            windows.append(window)
        if len(windows) < first_number:
            continue
        if mode == "standby":
            text = translate(lang, "plan.aggressive_hold_reason", soc=min_soc)
        elif mode == "charge":
            text = translate(
                lang,
                "plan.aggressive_charge_reason",
                minutes=stats["minutes"],
                avg=stats["avg_price"],
                power=power_kw,
                kwh=stats["energy_kwh"] * rte,
            )
        else:
            # Estimate export portion for the window (house load is served first).
            export_run = 0.0
            for idx in range(run[0], run[1] + 1):
                load = _slot_load_kwh(profile, standby_kw, future[idx].time, slot_minutes)
                export_run += max(0.0, power_kw * slot_hours - load)
            export_kwh += export_run
            text = translate(
                lang,
                "plan.aggressive_discharge_reason",
                minutes=stats["minutes"],
                avg=stats["avg_export_price"],
                power=power_kw,
                kwh=stats["energy_kwh"],
                export=export_run,
            )
        for number in range(first_number, len(windows) + 1):
            reasons.append(PlanReason(window=number, mode=mode, text=text))

    notes: list[str] = []
    overview = _plan_overview(planned, future, slot_minutes, now.date(), lang)
    if overview:
        notes.append(overview)
    notes.append(
        translate(
            lang,
            "plan.aggressive_note",
            floor=min_soc,
            wear=wear,
            vat=export_vat_percent,
        )
    )
    if not windows:
        notes.append(translate(lang, "plan.no_windows_selfuse"))
    # Keep the same slot_schedule contract as build_plan.
    action_by_slot: dict[int, str] = {}
    for act, a, b in runs:
        for idx in range(a, b + 1):
            action_by_slot[idx] = act
    slot_schedule: list[dict[str, object]] = []
    for idx, slot in enumerate(future):
        act = action_by_slot.get(idx, "eco")
        if act == "charge":
            mode, pct = "charge", int(power_percent)
        elif act == "discharge":
            mode, pct = "discharge", int(power_percent)
        elif act == "hold":
            mode, pct = "pause", int(DEFAULT_HOLD_WINDOW_PERCENT)
        else:
            mode, pct = "off", 0
        slot_schedule.append({"time": slot.time.isoformat(), "mode": mode, "power": pct})
    return Plan(
        windows=windows[:max(1, int(max_windows))],
        reasons=[r for r in reasons if r.window <= max(1, int(max_windows))],
        notes=notes,
        lang=lang,
        export_min_spread=export_min_spread,
        slot_schedule=slot_schedule,
    )

def plan_windows(
    prices: Sequence[PriceSlot],
    now: dt.datetime,
    *,
    soc: float,
    capacity_kwh: float = DEFAULT_CAPACITY_KWH,
    power_kw: float = DEFAULT_POWER_KW,
    target_soc: float = DEFAULT_TARGET_SOC,
    min_soc: float = DEFAULT_MIN_SOC,
    pv_credit_kwh: float = 0.0,
    max_windows: int = 8,
    charge_windows: int = 2,
    discharge_windows: int = 2,
    slot_minutes: int = SLOT_MINUTES,
    power_percent: int = 100,
) -> list[TouWindow]:
    """Backwards-compatible wrapper around :func:`build_plan`.

    Uses one combined power for charging and discharging and no export cap, so
    the historical behaviour (and its tests) is unchanged.
    """
    plan = build_plan(
        prices,
        now,
        soc=soc,
        capacity_kwh=capacity_kwh,
        charge_power_kw=power_kw,
        discharge_power_kw=power_kw,
        target_soc=target_soc,
        min_soc=min_soc,
        pv_credit_kwh=pv_credit_kwh,
        standby_kw=0.0,
        export_hours=None,
        rte=1.0,
        battery_cost_per_kwh=0.0,
        export_min_spread=0.0,
        max_windows=max_windows,
        charge_windows=charge_windows,
        discharge_windows=discharge_windows,
        slot_minutes=slot_minutes,
        power_percent=power_percent,
    )
    return plan.windows


def windows_cost(
    windows: Sequence[TouWindow],
    prices: Sequence[PriceSlot],
    now: dt.datetime,
    *,
    charge_power_kw: float = DEFAULT_CHARGE_KW,
    discharge_power_kw: float = DEFAULT_DISCHARGE_KW,
    slot_minutes: int = SLOT_MINUTES,
    battery_cost_per_kwh: float = DEFAULT_BATTERY_COST_PER_KWH,
    end: dt.datetime | None = None,
) -> float:
    """Net grid cost of a set of windows from ``now`` until tomorrow midnight.

    Charging costs money (positive), discharging earns it (negative). The
    purchase price includes ``battery_cost_per_kwh`` so the estimate accounts for
    battery wear, exactly as the planner does. Used to decide whether a
    re-planned schedule is actually cheaper than the one that is on the inverter
    right now.
    """
    slot_hours = slot_minutes / 60.0
    limit = horizon_end(now) if end is None else end
    total = 0.0
    for slot in prices:
        if slot.time < now or slot.time > limit:
            continue
        moment = slot.time.time()
        weekday_bit = day_bit(slot.time)
        for window in windows:
            if not window.enabled or not (window.mask & weekday_bit):
                continue
            if not (window.start <= moment < window.stop):
                continue
            if window.mode == "charge":
                total += (
                    (slot.price + max(0.0, float(battery_cost_per_kwh)))
                    * max(0.0, float(charge_power_kw))
                    * max(0.0, window.power) / 100.0
                    * slot_hours
                )
            elif window.mode == "discharge":
                total -= (
                    slot.price
                    * max(0.0, float(discharge_power_kw))
                    * max(0.0, window.power) / 100.0
                    * slot_hours
                )
            break
    return total


def forecast_soc(
    windows: Sequence[TouWindow],
    start: dt.datetime,
    end: dt.datetime,
    *,
    soc: float,
    capacity_kwh: float = DEFAULT_CAPACITY_KWH,
    power_kw: float = DEFAULT_POWER_KW,
    charge_power_kw: float | None = None,
    discharge_power_kw: float | None = None,
    charge_curve: Sequence[float] | Mapping[int, float] | None = None,
    discharge_curve: Sequence[float] | Mapping[int, float] | None = None,
    base_load_kw: float = 0.0,
    load_profile: Sequence[float] | Mapping[str, Any] | None = None,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    step_minutes: int = SLOT_MINUTES,
    min_soc: float = 0.0,
    max_soc: float = 100.0,
    rte: float = DEFAULT_RTE,
) -> list[tuple[dt.datetime, float]]:
    """Project the battery state of charge if ``windows`` are followed.

    Walks from ``start`` to ``end`` in ``step_minutes`` steps. For every step the
    energy each active window moves is added: a charge window raises the state of
    charge, a discharge window lowers it (the power percentage is a fraction of
    the matching power). ``rte`` is the round-trip efficiency, applied when
    charging, so only ``rte`` of the energy taken from the grid lands in the
    battery. ``base_load_kw`` is the house's standby consumption, which the
    battery also covers, so it lowers the state of charge in every step outside
    a forced charge window; during a charge window the grid supplies the house
    load and the battery receives the full charge power. ``pv_profile`` is the
    predicted PV energy per slot; it first offsets the house load, and any
    surplus charges the battery. The result is clamped to ``[min_soc, max_soc]``.
    Returns ``(moment, soc)`` pairs, including the value at ``start``.

    Pure (no Home Assistant imports), so the card's forecast is easy to test.
    Windows are day-local, so a window never crosses midnight.
    """
    capacity_kwh = max(0.1, float(capacity_kwh))
    power_kw = max(0.0, float(power_kw))
    charge_kw = power_kw if charge_power_kw is None else max(0.0, float(charge_power_kw))
    discharge_kw = (
        power_kw if discharge_power_kw is None else max(0.0, float(discharge_power_kw))
    )
    base_load_kw = max(0.0, float(base_load_kw))
    temp_profile: Mapping[str, Any] | None = (
        load_profile if isinstance(load_profile, Mapping) else None
    )
    profile: Sequence[float] | Mapping[str, Any] | None = (
        [max(0.0, float(value)) for value in load_profile]
        if load_profile and not isinstance(load_profile, Mapping)
        else load_profile
    )
    rte = min(1.0, max(0.1, float(rte)))
    step = dt.timedelta(minutes=max(1, int(step_minutes)))

    current = min(max_soc, max(min_soc, float(soc)))
    points: list[tuple[dt.datetime, float]] = [(start, current)]

    moment = start
    while moment < end:
        boundary = min(moment + step, end)
        hours = (boundary - moment).total_seconds() / 3600.0
        # The house load drains the battery every step. With a measured profile
        # the load follows the time of day; without one the flat standby is used.
        resolved = _resolve_profile(temp_profile, moment) if temp_profile else profile
        load_kw = (
            _profile_average_kw(
                resolved,
                moment,
                boundary,
                slot_minutes=step_minutes,
                fallback_kw=base_load_kw,
            )
            if resolved is not None
            else base_load_kw
        )
        load_kwh = load_kw * hours
        pv_kwh = 0.0
        if pv_profile:
            pv_key = moment.replace(
                minute=(moment.minute // step_minutes) * step_minutes,
                second=0,
                microsecond=0,
            )
            try:
                pv_kwh = max(0.0, float(pv_profile.get(pv_key, 0.0) or 0.0))
            except (TypeError, ValueError):
                pv_kwh = 0.0
        solar_to_house = min(load_kwh, pv_kwh)
        load_after_solar = max(0.0, load_kwh - solar_to_house)
        solar_surplus = max(0.0, pv_kwh - load_kwh)
        delta = 0.0
        charge_hours = 0.0
        day = moment.replace(hour=0, minute=0, second=0, microsecond=0)
        weekday_bit = day_bit(day)
        for window in windows:
            if not window.enabled or not (window.mask & weekday_bit):
                continue
            w_start = day.replace(hour=window.start.hour, minute=window.start.minute)
            w_stop = day.replace(hour=window.stop.hour, minute=window.stop.minute)
            overlap_start = max(moment, w_start)
            overlap_stop = min(boundary, w_stop)
            if overlap_stop <= overlap_start:
                continue
            overlap_hours = (overlap_stop - overlap_start).total_seconds() / 3600.0
            if window.mode == "charge":
                charge_hours += overlap_hours
                kw = (
                    min(charge_kw, curve_value(charge_curve, window.power))
                    if charge_curve
                    else window.power / 100.0 * charge_kw
                )
                # LFP taper: hold near-full power until 90% of max, then ramp down.
                if max_soc > 0:
                    frac = max(0.0, min(1.0, current / max_soc))
                    if frac >= 0.9:
                        kw *= max(0.1, 1.0 - (frac - 0.9) / 0.1 * 0.9)
                energy_kwh = kw * rte * overlap_hours
            elif window.mode == "discharge":
                kw = (
                    min(discharge_kw, curve_value(discharge_curve, window.power))
                    if discharge_curve
                    else window.power / 100.0 * discharge_kw
                )
                energy_kwh = -kw * overlap_hours
            else:
                energy_kwh = 0.0
            delta += energy_kwh / capacity_kwh * 100.0
        load_hours = max(0.0, hours - min(hours, charge_hours))
        load_fraction = (load_hours / hours) if hours > 0 else 0.0
        delta -= (
            load_after_solar * load_fraction / capacity_kwh * 100.0
        )
        if solar_surplus > 0 and load_fraction > 0:
            solar_to_battery = min(
                solar_surplus,
                max(0.0, charge_kw) * hours * load_fraction,
            )
            delta += (
                solar_to_battery * rte / capacity_kwh * 100.0
            )
        current = min(max_soc, max(min_soc, current + delta))
        moment = boundary
        points.append((moment, current))

    return points


def plan_registers(
    windows: Sequence[TouWindow], window_count: int = len(WINDOWS)
) -> list[TouWindow]:
    """Pad a plan to exactly ``window_count`` windows, disabling the rest."""
    plan = list(windows[:window_count])
    while len(plan) < window_count:
        plan.append(
            TouWindow(
                start=dt.time(0, 0),
                stop=dt.time(0, 0),
                mode="off",
                power=0,
                days="none",
            )
        )
    return plan
