"""Tests for the Test today / Test tomorrow peak-price simulation."""

from __future__ import annotations

import datetime as dt

from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.optimizer import PriceSlot


def _slots_today_and_tomorrow():
    now = dt.datetime.now(dt.UTC).astimezone()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    slots = []
    for day_offset in (0, 1):
        for i in range(96):
            moment = day + dt.timedelta(days=day_offset, minutes=15 * i)
            price = 0.10 + i * 0.001
            slots.append(PriceSlot(time=moment, price=price, export_price=price * 0.8))
    return slots, day


def _coordinator():
    return object.__new__(GoodweTouCoordinator)


def test_today_peak_simulation_multiplies_only_the_time_span():
    slots, day = _slots_today_and_tomorrow()
    out = _coordinator()._apply_peak_simulation(
        slots,
        {
            "test_peak_today_start": "18:00",
            "test_peak_today_end": "22:00",
            "test_peak_today_factor": 2.0,
        },
    )
    today = [s for s in out if s.time.date() == day.date()]
    tomorrow = [s for s in out if s.time.date() != day.date()]
    for index, slot in enumerate(today):
        original = 0.10 + index * 0.001
        in_span = dt.time(18, 0) <= slot.time.time() < dt.time(22, 0)
        assert slot.price == original * (2.0 if in_span else 1.0)
        assert slot.export_price == original * 0.8 * (2.0 if in_span else 1.0)
    # 18:00-22:00 is 16 quarter-hour slots.
    assert sum(
        1
        for slot in today
        if slot.price != 0.10 + (slot.time.hour * 4 + slot.time.minute // 15) * 0.001
    ) == 16
    assert [s.price for s in tomorrow] == [0.10 + i * 0.001 for i in range(96)]


def test_tomorrow_peak_simulation_and_factor_one_is_noop():
    slots, day = _slots_today_and_tomorrow()
    coord = _coordinator()
    out = coord._apply_peak_simulation(
        slots,
        {
            "test_peak_tomorrow_start": "18:00",
            "test_peak_tomorrow_end": "22:00",
            "test_peak_tomorrow_factor": 1.5,
        },
    )
    today = [s for s in out if s.time.date() == day.date()]
    tomorrow = [s for s in out if s.time.date() != day.date()]
    assert [s.price for s in today] == [0.10 + i * 0.001 for i in range(96)]
    for index, slot in enumerate(tomorrow):
        original = 0.10 + index * 0.001
        in_span = dt.time(18, 0) <= slot.time.time() < dt.time(22, 0)
        assert slot.price == original * (1.5 if in_span else 1.0)

    noop = coord._apply_peak_simulation(
        slots,
        {
            "test_peak_today_start": "18:00",
            "test_peak_today_end": "22:00",
            "test_peak_today_factor": 1.0,
        },
    )
    assert [s.price for s in noop] == [s.price for s in slots]

    invalid = coord._apply_peak_simulation(
        slots,
        {
            "test_peak_today_start": "22:00",
            "test_peak_today_end": "18:00",
            "test_peak_today_factor": 2.0,
        },
    )
    assert [s.price for s in invalid] == [s.price for s in slots]
