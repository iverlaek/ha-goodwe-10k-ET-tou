"""Quarter-hour consumption profiles built from recorder history.

The planner needs a realistic house-load prediction per 15-minute slot. This
module builds that profile from historical load statistics and buckets it by
outside temperature, so a cold day uses averages from similar cold days.

Everything here is pure (no Home Assistant imports) so it is easy to test.
Times must already be in local timezone.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Sequence

#: Quarter hours in a day.
QUARTERS = 96
#: The slot length the price horizon (and therefore the profile) is built on.
DEFAULT_SLOT_MINUTES = 15

#: One point of a power series: the local moment and the power in watt.
Point = tuple[dt.datetime, float | None]
#: A temperature sample: local moment and temperature in °C.
TempPoint = tuple[dt.datetime, float | None]

#: Temperature bin width in °C for the temperature-aware profile.
TEMP_BIN_C: float = 1.0


def quarter_index(moment: dt.datetime, slot_minutes: int = DEFAULT_SLOT_MINUTES) -> int:
    """The 0-based quarter-of-day (0 = 00:00, 95 = 23:45) for ``moment``."""
    return (moment.hour * 60 + moment.minute) // max(1, int(slot_minutes))


def average_by_quarter(
    points: Iterable[Point],
    *,
    slot_minutes: int = DEFAULT_SLOT_MINUTES,
    quarters: int = QUARTERS,
) -> list[float]:
    """Average power (W) per quarter-of-day over every day in ``points``."""
    step = max(1, int(slot_minutes))
    sums = [0.0] * quarters
    counts = [0] * quarters
    for moment, value in points:
        if moment is None or value is None:
            continue
        index = quarter_index(moment, step)
        if 0 <= index < quarters:
            sums[index] += float(value)
            counts[index] += 1
    return [
        round(sums[i] / counts[i], 4) if counts[i] else 0.0 for i in range(quarters)
    ]


def _bin_temp(temp_c: float, bin_c: float = TEMP_BIN_C) -> int:
    """Round a temperature to the nearest degree/bin."""
    width = max(0.5, float(bin_c))
    return int(round(float(temp_c) / width) * width)


def _day_mean_temps(
    temp_points: Iterable[TempPoint],
) -> dict[dt.date, float]:
    """Mean outdoor temperature per local calendar day."""
    sums: dict[dt.date, float] = {}
    counts: dict[dt.date, int] = {}
    for moment, value in temp_points:
        if moment is None or value is None:
            continue
        day = moment.date()
        sums[day] = sums.get(day, 0.0) + float(value)
        counts[day] = counts.get(day, 0) + 1
    return {day: sums[day] / counts[day] for day in sums if counts.get(day)}


def average_by_quarter_and_temp(
    points: Iterable[Point],
    temp_points: Iterable[TempPoint],
    *,
    slot_minutes: int = DEFAULT_SLOT_MINUTES,
    quarters: int = QUARTERS,
    bin_c: float = TEMP_BIN_C,
) -> tuple[dict[str, list[float]], dict[str, int], dict[str, list[str]]]:
    """Average power (W) per quarter-of-day, grouped by outdoor temperature bin.

    Days are binned by their mean outdoor temperature. Each bin contains the
    96-slot average over days falling in that bin. Bins with no data are omitted.
    Returns ``(bins, day_counts, day_dates)`` where day_dates are yy.mm.dd per bin.
    """
    day_temps = _day_mean_temps(temp_points)
    if not day_temps:
        return {}, {}, {}

    step = max(1, int(slot_minutes))
    bins: dict[int, list[float]] = {}
    bin_counts: dict[int, list[int]] = {}
    bin_days: dict[int, dict] = {}  # date -> mean temp
    for moment, value in points:
        if moment is None or value is None:
            continue
        day = moment.date()
        day_temp = day_temps.get(day)
        if day_temp is None:
            continue
        b = _bin_temp(day_temp, bin_c)
        if b not in bins:
            bins[b] = [0.0] * quarters
            bin_counts[b] = [0] * quarters
            bin_days[b] = {}
        bin_days[b][day] = float(day_temp)
        index = quarter_index(moment, step)
        if 0 <= index < quarters:
            bins[b][index] += float(value)
            bin_counts[b][index] += 1

    result: dict[str, list[float]] = {}
    day_counts: dict[str, int] = {}
    day_dates: dict[str, list[str]] = {}
    for b, sums in bins.items():
        counts = bin_counts[b]
        key = str(b)
        result[key] = [
            round(sums[i] / counts[i], 4) if counts[i] else 0.0
            for i in range(quarters)
        ]
        days = sorted(bin_days.get(b, {}).items(), key=lambda x: x[0])
        day_counts[key] = len(days)
        day_dates[key] = [f"{d.strftime('%y.%m.%d')},{t:.1f}" for d, t in days]
    return result, day_counts, day_dates


def profile_for_temp(
    temp_bins: dict[str, list[float]] | None,
    flat: Sequence[float],
    temp_c: float | None,
    *,
    bin_c: float = TEMP_BIN_C,
) -> list[float]:
    """Pick the 96-slot profile for ``temp_c``, interpolating between bins.

    Falls back to ``flat`` when no temperature bins or temperature is available.
    """
    if not temp_bins or temp_c is None:
        return [float(v) for v in flat]

    available: list[tuple[int, list[float]]] = []
    for key, values in temp_bins.items():
        try:
            available.append((int(key), [float(v) for v in values]))
        except (TypeError, ValueError):
            continue
    if not available:
        return [float(v) for v in flat]
    available.sort(key=lambda item: item[0])

    t = float(temp_c)
    # Exact or out-of-range: clamp to nearest bin.
    if t <= available[0][0]:
        return list(available[0][1])
    if t >= available[-1][0]:
        return list(available[-1][1])

    for (t0, v0), (t1, v1) in zip(available, available[1:]):
        if t0 <= t <= t1:
            if t1 == t0:
                return list(v0)
            ratio = (t - t0) / (t1 - t0)
            return [
                round(v0[i] + (v1[i] - v0[i]) * ratio, 4)
                for i in range(min(len(v0), len(v1)))
            ]
    return [float(v) for v in flat]


def split_grid(
    points: Iterable[Point], *, invert: bool = False
) -> tuple[list[Point], list[Point]]:
    """Split a signed grid-power series into import and export series.

    The GoodWe meter reports a **negative** value while the house draws from the
    grid, so ``invert=False`` keeps that convention: the import series is
    ``max(0, -value)`` and the export series is ``max(0, value)``. Pass
    ``invert=True`` for a meter that reports the other way round.
    """
    imports: list[Point] = []
    exports: list[Point] = []
    for moment, value in points:
        if value is None:
            continue
        draw = float(value) if invert else -float(value)
        imports.append((moment, max(0.0, draw)))
        exports.append((moment, max(0.0, -draw)))
    return imports, exports


def daily_kwh(
    profile: Sequence[float], *, slot_minutes: int = DEFAULT_SLOT_MINUTES
) -> float:
    """The energy (kWh) a profile moves in one full day (sum of the 96 quarters)."""
    hours = max(1, int(slot_minutes)) / 60.0
    return round(sum(float(value) for value in profile) * hours, 3)


def load_kwh(
    profile: Sequence[float],
    start: dt.datetime,
    end: dt.datetime,
    *,
    slot_minutes: int = DEFAULT_SLOT_MINUTES,
    fallback_kw: float = 0.0,
) -> float:
    """Energy (kWh) the profile draws between ``start`` and ``end``.

    Walks the range quarter by quarter in local time, so a partial quarter counts
    for the fraction that is covered. A quarter the profile does not cover (an
    out-of-range index) falls back to ``fallback_kw`` (the configured standby), so
    a short profile never silently drops the house load to zero. A zero *inside*
    the profile is a real zero, not a gap.
    """
    if end <= start:
        return 0.0
    step = max(1, int(slot_minutes))
    total = 0.0
    cursor = start
    while cursor < end:
        index = quarter_index(cursor, step)
        quarter_start = cursor.replace(
            minute=(cursor.minute // step) * step, second=0, microsecond=0
        )
        quarter_end = quarter_start + dt.timedelta(minutes=step)
        segment_end = min(end, quarter_end)
        hours = (segment_end - cursor).total_seconds() / 3600.0
        value = profile[index] if 0 <= index < len(profile) else None
        kw = float(value) if value is not None else float(fallback_kw)
        total += kw * hours
        cursor = segment_end
    return total


def average_kw(
    profile: Sequence[float],
    start: dt.datetime,
    end: dt.datetime,
    *,
    slot_minutes: int = DEFAULT_SLOT_MINUTES,
    fallback_kw: float = 0.0,
) -> float:
    """Average power (kW) the profile draws between ``start`` and ``end``."""
    hours = (end - start).total_seconds() / 3600.0
    if hours <= 0:
        return float(fallback_kw)
    return load_kwh(
        profile, start, end, slot_minutes=slot_minutes, fallback_kw=fallback_kw
    ) / hours


def average_by_hour(
    points: Iterable[Point],
) -> list[float]:
    """Average power (W) per hour-of-day over every day in ``points``."""
    sums = [0.0] * 24
    counts = [0] * 24
    for moment, value in points:
        if moment is None or value is None:
            continue
        h = int(moment.hour)
        if 0 <= h < 24:
            sums[h] += float(value)
            counts[h] += 1
    return [round(sums[i] / counts[i], 4) if counts[i] else 0.0 for i in range(24)]


def hourly_to_quarters(hourly_kw: Sequence[float]) -> list[float]:
    """Expand 24 hourly kW values to 96 quarter-hour values."""
    out: list[float] = []
    for h in range(24):
        val = float(hourly_kw[h]) if h < len(hourly_kw) else 0.0
        out.extend([round(val, 4)] * 4)
    return out


def average_by_hour_and_temp(
    points: Iterable[Point],
    temp_points: Iterable[TempPoint],
    *,
    bin_c: float = TEMP_BIN_C,
) -> dict[str, list[float]]:
    """Average power (W) per hour-of-day, grouped by outdoor temperature bin."""
    day_temps = _day_mean_temps(temp_points)
    if not day_temps:
        return {}
    bins: dict[int, list[float]] = {}
    bin_counts: dict[int, list[int]] = {}
    for moment, value in points:
        if moment is None or value is None:
            continue
        day_temp = day_temps.get(moment.date())
        if day_temp is None:
            continue
        b = _bin_temp(day_temp, bin_c)
        if b not in bins:
            bins[b] = [0.0] * 24
            bin_counts[b] = [0] * 24
        h = int(moment.hour)
        if 0 <= h < 24:
            bins[b][h] += float(value)
            bin_counts[b][h] += 1
    result: dict[str, list[float]] = {}
    for b, sums in bins.items():
        counts = bin_counts[b]
        result[str(b)] = [
            round(sums[i] / counts[i], 4) if counts[i] else 0.0 for i in range(24)
        ]
    return result


def covered_days(points: Iterable[Point]) -> int:
    """How many distinct local calendar days the points span."""
    days = set()
    for moment, value in points:
        if moment is None or value is None:
            continue
        days.add(moment.date())
    return len(days)
