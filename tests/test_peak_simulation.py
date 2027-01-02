"""Tests for the Test today/other-day peak-price simulation."""

from __future__ import annotations

import datetime as dt

from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.optimizer import PriceSlot


def _slots_days(count=3):
    now = dt.datetime.now(dt.UTC).astimezone()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    slots = []
    for day_offset in range(count):
        for i in range(96):
            moment = day + dt.timedelta(days=day_offset, minutes=15 * i)
            price = 0.10 + i * 0.001
            slots.append(PriceSlot(time=moment, price=price, export_price=price * 0.8))
    return slots, day


def _coordinator():
    return object.__new__(GoodweTouCoordinator)


def test_peak_simulation_multiplies_selected_day_time_span():
    slots, day = _slots_days()
    out = _coordinator()._apply_peak_simulation(
        slots,
        {
            "test_peak_simulations": [
                {"day_offset": 0, "start": "18:00", "end": "22:00", "factor": 2.0}
            ]
        },
    )
    today = [s for s in out if s.time.date() == day.date()]
    other_days = [s for s in out if s.time.date() != day.date()]
    scaled = 0
    for index, slot in enumerate(today):
        original = 0.10 + index * 0.001
        in_span = dt.time(18, 0) <= slot.time.time() < dt.time(22, 0)
        assert slot.price == original * (2.0 if in_span else 1.0)
        assert slot.export_price == original * 0.8 * (2.0 if in_span else 1.0)
        scaled += int(in_span)
    assert scaled == 16  # 18:00-22:00 = 16 quarter-hour slots
    assert [s.price for s in other_days] == [
        0.10 + (i % 96) * 0.001 for i in range(192)
    ]


def test_peak_simulation_days_ahead_negative_zero_and_multiple_rules():
    slots, day = _slots_days(3)
    coord = _coordinator()
    out = coord._apply_peak_simulation(
        slots,
        {
            "test_peak_simulations": [
                {"day_offset": 2, "start": "12:00", "end": "13:00", "factor": -5.0},
                {"day_offset": 1, "start": "06:00", "end": "08:00", "factor": 0.0},
            ]
        },
    )
    day2 = (day + dt.timedelta(days=2)).date()
    day1 = (day + dt.timedelta(days=1)).date()
    for slot in out:
        if slot.time.date() == day2 and dt.time(12, 0) <= slot.time.time() < dt.time(13, 0):
            base = 0.10 + (slot.time.hour * 4 + slot.time.minute // 15) * 0.001
            assert slot.price == -5.0 * base
        elif slot.time.date() == day1 and dt.time(6, 0) <= slot.time.time() < dt.time(8, 0):
            assert slot.price == 0.0
        else:
            base = 0.10 + (slot.time.hour * 4 + slot.time.minute // 15) * 0.001
            assert slot.price == base
    # factor 1 leaves prices unchanged
    noop = coord._apply_peak_simulation(
        slots,
        {
            "test_peak_simulations": [
                {"day_offset": 0, "start": "18:00", "end": "22:00", "factor": 1.0}
            ]
        },
    )
    assert [s.price for s in noop] == [s.price for s in slots]
