"""Charge-control curve and the one-time inverter power test.

The GoodWe maps a Time-of-Use window's ``power`` percentage to roughly 100 W
per percent up to about 70%; above that the inverter no longer changes. A
measured sweep replaces that assumption. Everything here is pure (besides the
small JSON file) so the curve and filename rules are easy to test.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any, Mapping

#: Percentages sampled by the test. Interpolation fills the points between.
TEST_POINTS: tuple[int, ...] = (0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100)


def default_curve(kw_per_percent: float, cap_percent: int) -> list[float]:
    """The assumed kW at every window power percentage (0..100)."""
    step = max(0.0, float(kw_per_percent))
    cap = max(0, min(100, int(cap_percent)))
    return [round(min(percent, cap) * step, 4) for percent in range(101)]


def curve_value(curve: Mapping[int, float] | list[float], percent: float) -> float:
    """Look up a curve, clamping the percentage to its 0..100 range."""
    index = max(0, min(100, int(round(float(percent)))))
    return max(0.0, float(curve[index]))


def curve_from_samples(
    samples: Mapping[int, float], kw_per_percent: float, cap_percent: int
) -> list[float]:
    """Fill a full 0..100 curve from measured samples by linear interpolation."""
    curve = default_curve(kw_per_percent, cap_percent)
    points = sorted(
        (int(percent), max(0.0, float(value)))
        for percent, value in (samples or {}).items()
        if 0 <= int(percent) <= 100
    )
    if not points:
        return curve
    if points[0][0] > 0:
        points.insert(0, (0, curve[0]))
    if points[-1][0] < 100:
        points.append((100, curve[100]))
    for percent in range(101):
        for (low, low_value), (high, high_value) in zip(points, points[1:]):
            if low <= percent <= high and high > low:
                curve[percent] = round(
                    low_value + (high_value - low_value) * (percent - low) / (high - low),
                    4,
                )
                break
    return curve


def calibration_filename(inverter_type: str, serial: str) -> str:
    """A safe filename keyed by inverter type and serial number."""
    raw = f"{inverter_type or 'unknown'}_{serial or 'unknown'}"
    clean = re.sub(r"[^A-Za-z0-9._-]+", "_", raw.strip())
    return (clean or "unknown") + ".json"


def calibration_path(config_dir: str, inverter_type: str, serial: str) -> Path:
    """Where the measured curve for this inverter lives."""
    return Path(config_dir) / "goodwe_tou_calibration" / calibration_filename(
        inverter_type, serial
    )


def _curve(data: Mapping[str, Any], key: str) -> list[float] | None:
    values = data.get(key)
    if not isinstance(values, list) or len(values) != 101:
        return None
    try:
        return [max(0.0, float(value)) for value in values]
    except (TypeError, ValueError):
        return None


def load_calibration(path: Path) -> dict[str, Any] | None:
    """Read a measurement file; return ``None`` when it is missing or unusable."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    charge = _curve(data, "charge_kw_by_percent")
    discharge = _curve(data, "discharge_kw_by_percent")
    if charge is None or discharge is None:
        return None
    return {
        "inverter_type": str(data.get("inverter_type") or ""),
        "serial_number": str(data.get("serial_number") or ""),
        "measured_at": str(data.get("measured_at") or ""),
        "response_seconds": float(data.get("response_seconds") or 0.0),
        "charge_kw_by_percent": charge,
        "discharge_kw_by_percent": discharge,
        "planning": data.get("planning") if isinstance(data.get("planning"), dict) else {},
    }


def save_calibration(path: Path, data: Mapping[str, Any]) -> None:
    """Write a measurement file atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def parse_window(text: str) -> tuple[dt.time, dt.time] | None:
    """Parse the ``HH:MM-HH:MM`` test window from the config flow."""
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", text or "")
    if not match:
        return None
    values = [int(part) for part in match.groups()]
    if values[0] > 23 or values[2] > 23 or values[1] > 59 or values[3] > 59:
        return None
    return dt.time(values[0], values[1]), dt.time(values[2], values[3])
