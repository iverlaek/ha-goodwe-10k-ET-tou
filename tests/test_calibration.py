"""Pure checks for the charge-control curve and its per-inverter file."""

from __future__ import annotations

import json

from custom_components.goodwe_tou.calibration import (
    calibration_filename,
    calibration_path,
    curve_from_samples,
    curve_value,
    default_curve,
    load_calibration,
    parse_window,
    save_calibration,
)


def test_default_curve_flattens_above_the_goodwe_cap() -> None:
    curve = default_curve(0.1, 70)
    assert curve[0] == 0.0
    assert curve[1] == 0.1
    assert curve[70] == 7.0
    assert curve[100] == 7.0
    assert curve_value(curve, 55) == 5.5
    assert curve_value(curve, 500) == 7.0


def test_measured_samples_are_interpolated() -> None:
    curve = curve_from_samples({0: 0.0, 20: 1.0, 40: 3.0}, 0.1, 70)
    assert curve[10] == 0.5
    assert curve[30] == 2.0
    assert curve[100] == 0.1 * 70


def test_filename_is_keyed_by_inverter_type_and_serial() -> None:
    assert calibration_filename("ET 10K", "123/45") == "ET_10K_123_45.json"
    assert calibration_path("/config", "ET 10K", "123/45").name.endswith(".json")


def test_file_round_trip_and_unusable_files(tmp_path) -> None:
    path = tmp_path / "curve.json"
    record = {
        "inverter_type": "ET 10K",
        "serial_number": "12345",
        "measured_at": "2026-11-30T00:00:00",
        "response_seconds": 3.5,
        "charge_kw_by_percent": default_curve(0.1, 70),
        "discharge_kw_by_percent": default_curve(0.12, 70),
        "planning": {"grid_limit_kw": 17.25},
    }
    save_calibration(path, record)
    assert json.loads(path.read_text())["serial_number"] == "12345"
    loaded = load_calibration(path)
    assert loaded is not None
    assert loaded["charge_kw_by_percent"][70] == 7.0
    assert loaded["planning"]["grid_limit_kw"] == 17.25

    path.write_text("{}")
    assert load_calibration(path) is None
    assert load_calibration(tmp_path / "missing.json") is None


def test_test_window_parser() -> None:
    assert parse_window(" 02:00 - 05:30 ") is not None
    assert parse_window("02:00-05:30")[0].hour == 2
    assert parse_window("25:00-05:30") is None
    assert parse_window("") is None
