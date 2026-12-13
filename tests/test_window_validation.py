"""Safety checks for window validation and the new translated notes."""

from __future__ import annotations

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.goodwe_tou.coordinator import GoodweTouCoordinator
from custom_components.goodwe_tou.i18n import translate


class _Translator:
    def _t(self, key: str, **params: object) -> str:
        return translate("en", key, **params)


def _check(windows: list[dict]) -> None:
    GoodweTouCoordinator._check_window_overlap(_Translator(), windows)


def test_overlapping_windows_are_rejected() -> None:
    with pytest.raises(HomeAssistantError, match="Overlapping windows"):
        _check(
            [
                {"start": "01:00:00", "stop": "03:00:00", "power": -10, "days": "all"},
                {"start": "02:00:00", "stop": "04:00:00", "power": -10, "days": "all"},
            ]
        )


def test_touching_and_disjoint_days_are_allowed() -> None:
    _check(
        [
            {"start": "01:00:00", "stop": "03:00:00", "power": -10, "days": "all"},
            {"start": "03:00:00", "stop": "05:00:00", "power": 10, "days": "all"},
        ]
    )
    _check(
        [
            {"start": "01:00:00", "stop": "03:00:00", "power": -10, "days": "mon"},
            {"start": "02:00:00", "stop": "04:00:00", "power": -10, "days": "tue"},
        ]
    )


def test_empty_windows_do_not_count_as_overlaps() -> None:
    _check(
        [
            {"start": "01:00:00", "stop": "03:00:00", "power": 0, "days": "all"},
            {"start": "02:00:00", "stop": "04:00:00", "power": 0, "days": "all"},
        ]
    )


@pytest.mark.parametrize("lang", ["nl", "en"])
def test_new_notes_are_translated(lang: str) -> None:
    for key in ("plan.prices_available", "plan.prices_unavailable", "error.overlap"):
        value = translate(lang, key, a=1, b=2, day="mon")
        assert value != key
        assert "{" not in value
