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
    #: 15-min slot schedule for rolling 4-window execution. Each entry is
    #: {"time": iso, "mode": "charge|discharge|off", "power": int}
    slot_schedule: list[dict[str, object]] = field(default_factory=list)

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
        flat = profile.get("flat") or profile.get("load")
        temp_bins = profile.get("temp_bins") or profile.get("bins")
        if not isinstance(flat, list):
            return None
        day_temps = profile.get("day_temps") or {}
        day_key = moment.date().isoformat()
        temp_c = day_temps.get(day_key)
        if temp_c is None:
            # No matching bin for this day: use today's temp for tomorrow (1-day horizon only).
            today_key = dt.datetime.now(moment.tzinfo).date().isoformat() if moment.tzinfo else None
            if today_key and day_key > today_key:
                temp_c = day_temps.get(today_key)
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
    return cost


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
) -> _ChargeChoice:
    """The cheapest of: leave the battery alone, charge N cheap slots, or hold.

    ``cost`` is the predicted cost of the winning option; ``baseline`` is the
    cost of doing nothing, so the note can show the euro saving. The baseline is
    always a candidate, so charging or holding is only chosen when it is
    genuinely cheaper over the whole horizon.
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
    if usable_kwh - soc_kwh > 1e-9:
        night, _, _ = _morning_charge_indices(
            indexed, battery_cost_per_kwh=battery_cost_per_kwh
        )
        if night:
            # A long midnight-to-06:00 window wins even when a shorter cheap
            # block looks marginally better on paper: the last 20% charges
            # slowly, and those hours stay among the cheapest of the day.
            chosen = frozenset(night)
            best_cost = _simulate_cost(
                future,
                profile,
                standby_kw,
                slot_minutes,
                charge_idx=chosen,
                **common,
            )
            best_charge_cost = best_cost
            best_idx = night
            morning_peak = True
        else:
            per_slot = max(1e-6, charge_kw * rte * slot_hours)
            max_slots = min(
                len(future), max(1, math.ceil((usable_kwh - soc_kwh) / per_slot))
            )
            for count in range(1, max_slots + 1):
                chosen = frozenset(_select_indices(indexed, count, cheapest=True))
                cost = _simulate_cost(
                    future,
                    profile,
                    standby_kw,
                    slot_minutes,
                    charge_idx=chosen,
                    **common,
                )
                if best_charge_cost is None or cost < best_charge_cost:
                    best_charge_cost = cost
                if cost < best_cost - 1e-9:
                    best_cost = cost
                    best_idx = sorted(chosen)
                    best_hold = None
            if hold_kw > 0:
                for start in _hold_starts(future, now, slot_minutes):
                    hold = frozenset(range(0, start))
                    cost = _simulate_cost(
                        future,
                        profile,
                        standby_kw,
                        slot_minutes,
                        hold_idx=hold,
                        hold_kw=hold_kw,
                        **common,
                    )
                    if best_hold_cost is None or cost < best_hold_cost:
                        best_hold_cost = cost
                    if cost < best_cost - 1e-9:
                        best_cost = cost
                        best_idx = []
                        best_hold = (0, start - 1)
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
    profile: list[float] | None = (
        None
        if temp_profile is not None
        else (
            [max(0.0, float(value)) for value in load_profile]
            if load_profile
            else None
        )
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
    charge_windows = max(0, min(int(charge_windows), budget))
    discharge_windows = max(0, min(int(discharge_windows), budget))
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
        if deficit_kwh > 1e-6 and charge_power_kw > 0:
            per_slot_stored = max(0.001, charge_power_kw * rte * slot_hours)
            needed_slots = min(len(future), math.ceil(deficit_kwh / per_slot_stored))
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
        _merge_runs(_group_runs(charge_idx), charge_windows)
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
        export_skipped = available_kwh > 0 and bool(remaining) and not candidates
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
                total_energy_kwh=available_kwh,
                per_day_energy_kwh=export_cap_kwh,
                max_runs=discharge_windows,
            )
            if discharge_windows
            else []
        )
    else:
        count = (
            min(len(candidates), math.ceil(available_kwh / discharge_per_slot))
            if available_kwh > 0
            else 0
        )
        discharge_idx = _select_indices(candidates, count, cheapest=False)
        discharge_runs = (
            _merge_runs(_group_runs(discharge_idx), discharge_windows)
            if discharge_idx and discharge_windows
            else []
        )

    # -- bulb discharge: price > 4x day min => reserve self-consumption, export rest
    bulb_discharge_pct: dict[int, int] = {}
    if capacity_kwh > 0 and discharge_power_kw > 0:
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
            export_kwh = max(0.0, s_kwh - load_kwh)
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
                        extra_charge_note = f"Extra charge: {len(extra_charge_idx)} slots before peak {peak_price:.3f} to cover expensive window."
                elif needed_kwh <= 0:
                    extra_charge_note = f"No extra mid-price charge: battery capacity already covered before peak {peak_price:.3f}."
            elif peak_price - min((s.price for _, s in cand), default=peak_price) < 0.08:
                extra_charge_note = f"No extra mid-price charge: moderate slots before peak {peak_price:.3f} are not cheap enough after RTE/cost."
        if peak_indices and not extra_charge_runs and 'extra_charge_note' not in locals():
            extra_charge_note = f"No extra mid-price charge: no profitable slots within 8h before peak {peak_price:.3f}."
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
            peaks = [(i, p) for i, p in items if p > threshold_p and future[i].time.hour >= 13]
            if not peaks:
                continue
            first_peak_i = min(i for i, _ in peaks)
            last_peak_i = max(i for i, _ in peaks)
            protect_target = 100.0
            _hold_set2 = set(range(hold_run[0], hold_run[1] + 1)) if hold_run is not None else set()
            used_prot = set(charge_idx) | set(extra_charge_idx) | set(discharge_idx) | _hold_set2 | set(protective_charge_idx)
            soc_before = _soc_before_peak(first_peak_i, set(protective_charge_idx))
            if soc_before >= protect_target - 1e-6:
                protective_note = (
                    f"Protective charge rule triggered on {day:%Y-%m-%d} "
                    f"(peak price >2.5x avg of 24 lowest {avg_low:.3f}); predicted SOC {soc_before:.0f}% already ≥100% before peak."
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
                protective_note = (
                    f"Protective charge: price spike >2.5x avg of 24 lowest ({avg_low:.3f}) "
                    f"on {day:%Y-%m-%d}; topping to ≥100% before expensive hours (blue slots, predicted SOC {soc_before:.0f}%)."
                )
            else:
                protective_note = (
                    f"Protective charge rule triggered on {day:%Y-%m-%d} "
                    f"(peak price >2.5x avg of 24 lowest {avg_low:.3f}); "
                    f"no available slots before peak to top to 100% (predicted SOC {soc_before:.0f}%)."
                )
    protective_charge_idx = sorted(set(protective_charge_idx))
    protective_charge_runs = _group_runs(protective_charge_idx) if protective_charge_idx else []

    # -- reasoning ---------------------------------------------------------
    notes: list[str] = []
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
            if choice.morning_peak:
                notes.append(translate(lang, "plan.morning_peak_charge"))
            else:
                notes.append(
                    translate(
                        lang,
                        "plan.charge_worth_it",
                        cost=choice.cost,
                        baseline=choice.baseline,
                        saving=choice.baseline - choice.cost,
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
        flat_profile = profile.get("flat", profile) if isinstance(profile, Mapping) else profile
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
            temp_c = day_temps.get(now.date().isoformat(), profile.get("default_temp_c"))
            if temp_c is not None:
                bin_c = float(profile.get("bin_c", 1.0))
                bin_t = int(round(float(temp_c) / max(0.5, bin_c)) * max(0.5, bin_c))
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
                            f"Verbruiksprofiel {float(temp_c):.1f}°C → {bin_t}°C (bin): "
                            + ", ".join(parts)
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
    planned.sort(key=lambda item: item[1][0])

    windows: list[TouWindow] = []
    reasons: list[PlanReason] = []
    for mode, run, power_kw, percent in planned:
        stats = _run_stats(run, future, slot_minutes, power_kw)
        # A hold is a physical charge window at a trickle; only the explanation
        # and the per-day overview call it "hold".
        physical_mode = "charge" if mode in ("hold", "extra_charge", "protective_charge") else mode
        first_number = len(windows) + 1
        for window in _run_to_windows(
            run, future, slot_minutes, physical_mode, percent
        ):
            windows.append(window)
        if len(windows) < first_number:
            continue
        if mode == "hold":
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
            text = (
                f"Protective charge {stats['minutes']} min at {stats['avg_price']:.3f} avg "
                f"to reach ≥95% before price spike (>2.5x avg of 24 lowest prices of day)."
            )
        elif mode == "extra_charge":
            text = (
                f"Extra charge {stats['minutes']} min at {stats['avg_price']:.3f} avg "
                f"to cover expensive upcoming window."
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
        notes.append("Bulb rule: price >4x day low => self-consumption through bulb, export extra at peak (100%/70% cap, others load+20%).")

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
    hold_set = set()
    if hold_run is not None:
        hold_set = set(range(hold_run[0], hold_run[1] + 1))
    slot_schedule = []
    for idx, slot in enumerate(future):
        if idx in hold_set:
            mode, pct = "charge", int(DEFAULT_HOLD_WINDOW_PERCENT)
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



def build_slot_match_plan(
    prices: Sequence[PriceSlot],
    now: dt.datetime,
    *,
    soc: float,
    capacity_kwh: float = DEFAULT_CAPACITY_KWH,
    charge_power_kw: float = DEFAULT_CHARGE_KW,
    discharge_power_kw: float = DEFAULT_DISCHARGE_KW,
    target_soc: float = DEFAULT_TARGET_SOC,
    min_soc: float = DEFAULT_MIN_SOC,
    load_profile: Sequence[float] | Mapping[str, Any] | None = None,
    pv_profile: Mapping[dt.datetime, float] | None = None,
    standby_kw: float = DEFAULT_STANDBY_KW,
    rte: float = DEFAULT_RTE,
    battery_cost_per_kwh: float = DEFAULT_BATTERY_COST_PER_KWH,
    export_min_spread: float = DEFAULT_EXPORT_MIN_SPREAD,
    max_windows: int = 8,
    charge_windows: int = 2,
    discharge_windows: int = 2,
    power_percent: int = 100,
    pv_credit_kwh: float = 0.0,
    export_hours: float | None = None,
    high_price_threshold: float = 0.30,
    low_spread_buffer_enabled: bool = True,
    low_spread_buffer_threshold: float = 0.05,
    slot_minutes: int = SLOT_MINUTES,
    lang: str = DEFAULT_LANGUAGE,
    end: dt.datetime | None = None,
) -> Plan:
    """Draft greedy slot matcher (pure). Units kWh/15min.

    Goal: avoid grid import at expensive times. Charge in cheapest slots just
    enough to cover load in expensive/deficit slots, respecting SOC.
    """
    if not prices:
        return Plan(notes=[translate(lang, "plan.no_prices")], lang=lang)
    future = [slot for slot in prices if slot.time >= now and (end is None or slot.time < end)]
    if not future:
        return Plan(notes=[translate(lang, "plan.no_future_prices")], lang=lang)

    slot_hours = slot_minutes / 60.0
    max_charge = max(0.0, float(charge_power_kw)) * slot_hours
    max_discharge = max(0.0, float(discharge_power_kw)) * slot_hours
    cap = max(0.0, float(capacity_kwh))
    soc = min(100.0, max(0.0, float(soc)))
    min_soc = min(100.0, max(0.0, float(min_soc)))
    target_soc = min(100.0, max(min_soc, float(target_soc)))
    rte = min(1.0, max(0.01, float(rte)))
    soc_kwh = cap * soc / 100.0
    min_kwh = cap * min_soc / 100.0
    target_kwh = cap * target_soc / 100.0

    temp_profile = load_profile if isinstance(load_profile, Mapping) else None
    profile = None if temp_profile is not None else ([max(0.0, float(v)) for v in load_profile] if load_profile else None)

    def _load_kwh_for_slot(t: dt.datetime) -> float:
        resolved = _resolve_profile(temp_profile, t) if temp_profile is not None else profile
        end_t = t + dt.timedelta(minutes=slot_minutes)
        if resolved is not None:
            return max(0.0, _profile_load_kwh(resolved, t, end_t, slot_minutes=slot_minutes, fallback_kw=standby_kw))
        return max(0.0, float(standby_kw)) * slot_hours

    loads = []
    for slot in future:
        load = _load_kwh_for_slot(slot.time)
        pv = float(pv_profile.get(slot.time, 0.0) or 0.0) if pv_profile else 0.0
        loads.append(max(0.0, load - pv))

    buy = [float(slot.price) + max(0.0, float(battery_cost_per_kwh)) for slot in future]
    sell = [float(slot.export_price if slot.export_price is not None else slot.price) for slot in future]

    actions = ["off"] * len(future)
    powers = [0] * len(future)
    comp: list[str] = []
    charge_kwh_by_slot = [0.0] * len(future)

    spread = (max(buy) - min(buy)) if buy else 0.0
    low_spread = bool(low_spread_buffer_enabled) and spread <= float(low_spread_buffer_threshold)
    if low_spread:
        # Low price spread: keep battery full as grid-outage buffer; no arbitrage.
        buffer_target_soc = max(float(target_soc), 80.0)
        buffer_target_kwh = cap * min(100.0, buffer_target_soc) / 100.0
        need_kwh = max(0.0, buffer_target_kwh - soc_kwh)
        median_buy = sorted(buy)[len(buy) // 2] if buy else 0.0
        cheap_slots = [i for i in range(len(future)) if buy[i] <= median_buy]
        order = sorted(cheap_slots, key=lambda i: buy[i]) or sorted(range(len(future)), key=lambda i: buy[i])
        for ci in order:
            if need_kwh <= 0.001:
                break
            room = max(0.0, max_charge - loads[ci])
            take = min(need_kwh, room * rte)
            if take <= 0.001:
                continue
            charge_kwh_by_slot[ci] += take / rte
            need_kwh -= take
        for i in range(len(future)):
            if charge_kwh_by_slot[i] > 0.001:
                actions[i] = "compensate"
                powers[i] = 100 if charge_power_kw > 0 else 0
        slot_schedule = [{"time": sl.time.isoformat(), "mode": actions[i], "power": int(powers[i])} for i, sl in enumerate(future)]
        windows: list[TouWindow] = []
        reasons: list[PlanReason] = []
        i = 0
        while i < len(future):
            mode = actions[i]; power = powers[i]
            j = i
            while j + 1 < len(future) and actions[j+1] == mode and powers[j+1] == power and future[j+1].time == future[j].time + dt.timedelta(minutes=slot_minutes) and future[j+1].time.date() == future[i].time.date():
                j += 1
            if mode != "off" and power > 0:
                start_t = future[i].time
                stop_t = future[j].time + dt.timedelta(minutes=slot_minutes)
                stop_time = stop_t.time().replace(tzinfo=None)
                if stop_time == dt.time(0,0):
                    stop_time = dt.time(23,59)
                windows.append(TouWindow(start=start_t.time().replace(tzinfo=None), stop=stop_time, mode=mode, power=max(1,min(100,int(power))), days=mask_to_days(day_bit(start_t))))
                reasons.append(PlanReason(len(windows), mode, f"compensation charge 100% {start_t.strftime('%H:%M')}-{stop_time.strftime('%H:%M')} | low spread {spread:.3f}€/kWh: keep battery full"))
            i = j + 1
        notes = [f"Low spread ({spread:.3f}€/kWh <= {float(low_spread_buffer_threshold):.3f}): keep battery >=80% as buffer; no arbitrage."]
        return Plan(windows=windows, reasons=reasons, notes=notes, lang=lang, export_min_spread=export_min_spread, slot_schedule=slot_schedule)

    # Deficits: cover house load in expensive slots so battery/grid avoids high buy price.
    # Use median price as split: protect above-median slots; always respect min_soc.
    median_buy = sorted(buy)[len(buy) // 2] if buy else 0.0
    protect_price = min(median_buy, float(high_price_threshold) + max(0.0, float(battery_cost_per_kwh)))
    protect_price = median_buy  # protect expensive half
    sim_soc = soc_kwh
    deficits: list[tuple[int, float]] = []
    for i in range(len(future)):
        can_discharge = max(0.0, min(max_discharge, sim_soc - min_kwh))
        # in cheap slots, don't spend battery; keep it for expensive slots
        if buy[i] <= protect_price and sim_soc <= target_kwh:
            served = 0.0
        else:
            served = min(loads[i], can_discharge)
        sim_soc -= served
        unmet = max(0.0, loads[i] - served) if buy[i] > protect_price else 0.0
        # also deficit if below min_soc hard
        hard_unmet = max(0.0, loads[i] - min(loads[i], can_discharge))
        need = max(unmet, hard_unmet if sim_soc < min_kwh else 0.0)
        if need > 0.001:
            deficits.append((i, need))

    deliverable = [max(0.0, max_charge - loads[i]) * rte for i in range(len(future))]
    deficits_sorted = sorted(deficits, key=lambda x: (buy[x[0]], loads[x[0]]), reverse=True)
    cheap = sorted(range(len(future)), key=lambda i: buy[i])
    planned_charge_delivered = 0.0

    for di, req_kwh in deficits_sorted:
        req = req_kwh
        for pass_after in (False, True):
            for ci in cheap:
                if req <= 0.001:
                    break
                if ci == di or deliverable[ci] <= 0.001:
                    continue
                is_after = future[ci].time > future[di].time
                if (not pass_after and is_after) or (pass_after and not is_after):
                    continue
                headroom = max(0.0, target_kwh - (soc_kwh + planned_charge_delivered))
                take = min(req, deliverable[ci], headroom)
                if take <= 0.001:
                    continue
                charge_kwh_by_slot[ci] += take / rte
                deliverable[ci] -= take
                planned_charge_delivered += take
                req -= take
                comp.append(f"{future[ci].time.strftime('%H:%M')}->{future[di].time.strftime('%H:%M')} {take:.2f}kWh")

    # Precharge: fill buffer in cheap slots before expensive periods.
    # Use median price (not narrow 30%-spread band) so small spreads still
    # pre-charge before expensive hours; today+tomorrow use same horizon.
    median_buy = sorted(buy)[len(buy) // 2] if buy else 0.0
    cheap_threshold = median_buy
    cheap_block = [i for i in range(len(future)) if buy[i] <= cheap_threshold]
    buffer_target_kwh = cap * min(100.0, max(float(target_soc), 80.0)) / 100.0
    need_buf = max(0.0, buffer_target_kwh - (soc_kwh + planned_charge_delivered))
    precharge_order = sorted(cheap_block, key=lambda i: (buy[i], i)) if cheap_block else cheap
    for ci in precharge_order:
        if need_buf <= 0.001:
            break
        if deliverable[ci] <= 0.001:
            continue
        take = min(need_buf, deliverable[ci], max(0.0, buffer_target_kwh - (soc_kwh + planned_charge_delivered)))
        if take <= 0.001:
            continue
        charge_kwh_by_slot[ci] += take / rte
        deliverable[ci] -= take
        planned_charge_delivered += take
        need_buf -= take
        comp.append(f"{future[ci].time.strftime('%H:%M')}->buffer {take:.2f}kWh")

    # Repair pass: keep SOC above min through horizon (add cheap charge before dips).
    def _simulate_end_soc():
        soc_sim = soc_kwh
        for k in range(len(future)):
            # charge
            if charge_kwh_by_slot[k] > 0.001:
                soc_sim = min(cap, soc_sim + charge_kwh_by_slot[k] * rte)
            # serve load from battery in expensive slots / always when available
            can = max(0.0, min(max_discharge, soc_sim - min_kwh))
            soc_sim -= min(loads[k], can)
        return soc_sim

    for _ in range(30):
        soc_sim = soc_kwh
        deficit_at = None
        for k in range(len(future)):
            if charge_kwh_by_slot[k] > 0.001:
                soc_sim = min(cap, soc_sim + charge_kwh_by_slot[k] * rte)
            can = max(0.0, min(max_discharge, soc_sim - min_kwh))
            served = min(loads[k], can)
            soc_sim -= served
            if soc_sim < min_kwh + 0.01:
                deficit_at = k
                break
        if deficit_at is None:
            break
        # add cheapest slot before deficit_at
        best = None
        for ci in cheap:
            if ci > deficit_at or deliverable[ci] <= 0.001 or charge_kwh_by_slot[ci] > 0.001:
                continue
            best = ci
            break
        if best is None:
            break
        take = min(deliverable[best], max_charge)
        charge_kwh_by_slot[best] += take / rte
        deliverable[best] -= take
        planned_charge_delivered += take
        comp.append(f"{future[best].time.strftime('%H:%M')}->buffer {take:.2f}kWh")

    for i in range(len(future)):
        if charge_kwh_by_slot[i] > 0.001:
            actions[i] = "compensate"
            powers[i] = 100 if charge_power_kw > 0 else 0

    # No forced discharge/export in draft: let ECO/self-consumption cover expensive hours.
    # (Discharge mode can export; avoid draining battery.)
    min_buy = min(buy) if buy else 0.0
    _export_disabled = True
    if not _export_disabled:
        for i in sorted(range(len(future)), key=lambda x: sell[x], reverse=True):
            if actions[i] == "charge":
                continue
            if sell[i] < (min_buy + float(export_min_spread)):
                continue
            room = max(0.0, max_discharge - loads[i])
            if room <= 0:
                continue
            actions[i] = "discharge"
            powers[i] = 100 if discharge_power_kw > 0 else 0

    slot_schedule = [{"time": sl.time.isoformat(), "mode": actions[i], "power": int(powers[i])} for i, sl in enumerate(future)]
    windows: list[TouWindow] = []
    reasons: list[PlanReason] = []
    i = 0
    while i < len(future):
        mode = actions[i]; power = powers[i]
        j = i
        while j + 1 < len(future) and actions[j+1] == mode and powers[j+1] == power and future[j+1].time == future[j].time + dt.timedelta(minutes=slot_minutes) and future[j+1].time.date() == future[i].time.date():
            j += 1
        if mode != "off" and power > 0:
            start_t = future[i].time
            stop_t = future[j].time + dt.timedelta(minutes=slot_minutes)
            stop_time = stop_t.time().replace(tzinfo=None)
            if stop_time == dt.time(0, 0):
                stop_time = dt.time(23, 59)
            win_comps = []
            for c in comp:
                try:
                    c_start = c.split('->',1)[0]
                    hh,mm = c_start.split(':')
                    ct = start_t.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
                    if start_t <= ct <= future[j].time:
                        win_comps.append(c)
                except Exception:
                    pass
            extra = (" | comp: " + ", ".join(win_comps[:6])) if (mode == 'charge' and win_comps) else ""
            windows.append(TouWindow(start=start_t.time().replace(tzinfo=None), stop=stop_time, mode=mode, power=max(1,min(100,int(power))), days=mask_to_days(day_bit(start_t))))
            label = 'compensate' if mode == 'compensate' else mode
            reasons.append(PlanReason(len(windows), mode, f"{('compensation charge' if mode=='compensate' else ('compensation discharge' if mode=='discharge' else label))} {power}% {start_t.strftime('%H:%M')}-{stop_time.strftime('%H:%M')}{extra}"))
        i = j + 1

    notes = [f"Slot-match draft: {sum(1 for a in actions if a in ('charge','compensate'))} compensation-charge slots, {sum(1 for a in actions if a=='discharge')} discharge slots. deficits={len(deficits)}"]
    if comp:
        notes.append("Compensation: " + ", ".join(comp[:30]))
    return Plan(windows=windows, reasons=reasons, notes=notes, lang=lang, export_min_spread=export_min_spread, slot_schedule=slot_schedule)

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
    battery also covers, so it lowers the state of charge in every step. The
    result is clamped to ``[min_soc, max_soc]``. Returns ``(moment, soc)`` pairs,
    including the value at ``start``.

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
    profile: list[float] | None = (
        None
        if temp_profile is not None
        else (
            [max(0.0, float(value)) for value in load_profile]
            if load_profile
            else None
        )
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
        pv_kw = 0.0
        if pv_profile:
            key = moment.replace(minute=(moment.minute // step_minutes) * step_minutes, second=0, microsecond=0)
            # PV profile is already reliability-scaled by coordinator (fallback 0.5).
            pv_kw = max(0.0, float(pv_profile.get(key, 0.0))) / max(hours, 1e-9)
        net_load_kw = max(0.0, load_kw - pv_kw)
        surplus_pv_kw = max(0.0, pv_kw - load_kw)
        # Surplus PV charges battery (self-consumption / general mode).
        delta = (-net_load_kw + surplus_pv_kw * rte) * hours / capacity_kwh * 100.0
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
