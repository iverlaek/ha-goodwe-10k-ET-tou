"""Manual (M/M1) schedules must survive reboot and startup price updates."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace

import pytest

from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.i18n import translate
from custom_components.goodwe_tou.registers import TouWindow


class _Store:
    def __init__(self, initial=None):
        self.saved = initial

    async def async_load(self):
        return self.saved

    async def async_save(self, data):
        self.saved = dict(data)

    def async_delay_save(self, callback, delay):
        self.saved = dict(callback())


def _coordinator(now=None, *, mode="permanent"):
    coord = object.__new__(GoodweTouCoordinator)
    coord._plan = {}
    coord.data = {}
    coord._slot_schedule = [{"time": "2026-12-31T15:00:00+01:00", "mode": "off", "power": 0}]
    coord.planner_manual_mode = mode
    coord._plan_store = _Store()
    coord._t = lambda key, **kwargs: translate("nl", key, **kwargs)
    coord._publish = lambda data: None
    coord._record_training_snapshot = lambda kind: None
    coord._record = lambda *args, **kwargs: None
    coord._async_refresh_tibber_prices = _noop_async
    return coord


async def _noop_async():
    return None


def _window(start, stop, days, power=-1):
    return TouWindow.from_signed_power(
        start=dt.time(*start), stop=dt.time(*stop), signed_power=power, days=days
    )


def test_seed_plan_from_inverter_restores_manual_windows_after_reboot(monkeypatch):
    coord = _coordinator()
    # Simulate a stale auto-plan in the store after reboot.
    coord._plan = {
        "windows": [{"start": "21:00", "stop": "23:59", "power": -100, "days": "thu"}],
        "tomorrow": {"windows": [{"start": "10:15", "stop": "11:45", "power": -100, "days": "fri"}]},
        "slot_schedule": [{"time": "x"}],
        "planner_manual_mode": "permanent",
    }
    win1 = _window((16, 0), (18, 0), "thu", -100)
    win2 = _window((22, 30), (23, 59), "thu", -1)
    win3 = _window((0, 0), (10, 15), "fri", -1)
    coord.data = {"windows": {1: win1, 2: win2, 3: win3, 4: _window((0, 0), (0, 0), "none", 0)}}
    fixed_now = dt.datetime(2026, 12, 31, 15, 54, tzinfo=dt.timezone(dt.timedelta(hours=1)))

    class _FixedDateTime(dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed_now

    monkeypatch.setattr("custom_components.goodwe_tou.coordinator.dt.datetime", _FixedDateTime)
    coord.seed_plan_from_inverter()

    today = [(w["start"], w["stop"], w["power"]) for w in coord._plan["windows"]]
    assert today == [("16:00", "18:00", -100), ("22:30", "23:59", -1)]
    tomorrow = [(w["start"], w["stop"], w["power"]) for w in coord._plan["tomorrow"]["windows"]]
    assert tomorrow == [("00:00", "10:15", -1)]
    assert coord._plan["slot_schedule"] == []
    # The plan store is rewritten so the next reboot starts from manual data.
    assert coord._plan_store.saved["windows"] == coord._plan["windows"]


@pytest.mark.asyncio
async def test_recalculate_costs_does_not_overwrite_manual_schedule():
    coord = _coordinator()
    coord._plan = {"windows": [{"start": "16:00", "stop": "18:00", "power": -100, "days": "thu"}]}
    coord._plan_cheapest_hours = lambda: (_ for _ in ()).throw(AssertionError("must not plan"))

    result = await coord.async_recalculate_costs(force=True)

    assert result is None
    assert coord._plan["windows"] == [
        {"start": "16:00", "stop": "18:00", "power": -100, "days": "thu"}
    ]


@pytest.mark.asyncio
async def test_price_update_skips_recalculate_in_manual_mode():
    coord = _coordinator()
    coord._published_tomorrow_price_sig = None
    coord._actual_tomorrow_price_signature = lambda: "2026-12-31=0.30"
    called = []
    coord.async_auto_replan = lambda: called.append("auto")
    coord.async_recalculate_costs = lambda **kw: called.append("recalc")

    await coord.async_check_price_update()

    assert called == []


@pytest.mark.asyncio
async def test_load_plan_keeps_manual_mode_when_auto_flag_missing():
    coord = _coordinator()
    coord.auto_replan_enabled = True
    coord.planner_manual_resume_at = None
    coord._plan_store = _Store(
        {
            "planner_manual_mode": "permanent",
            "windows": [{"start": "16:00", "stop": "18:00", "power": -100, "days": "thu"}],
            "tomorrow": {"windows": [{"start": "00:00", "stop": "10:15", "power": -1, "days": "fri"}]},
            "slot_schedule": [{"time": "stale"}],
        }
    )

    await coord.async_load_plan()

    assert coord.planner_manual_mode == "permanent"
    assert coord.auto_replan_enabled is False
    assert coord._slot_schedule == []
