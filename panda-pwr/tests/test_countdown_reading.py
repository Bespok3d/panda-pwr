# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Panda PWR's countdown read from each model's answer, as measured (DESIGN.md 3.1, 3.2)."""

from __future__ import annotations

import json

import pytest
from fake_devices import STOCK_V1_ELE_DATA, v2_pwr_info
from panda_pwr.protocols import stock_v1_reading_from, v2_update_from
from panda_pwr.readings import Countdown


def v2_countdown(**changes: object) -> Countdown | None:
    message = json.dumps({"pwr_info": {**v2_pwr_info(), **changes}})
    reading = v2_update_from(message, 0.0).reading
    assert reading is not None
    return reading.countdown


def test_a_v2_at_rest_has_no_countdown_armed() -> None:
    assert v2_countdown() == Countdown(False, False, False, 0.0)


@pytest.mark.parametrize(
    ("config", "armed", "counting"), [(1, True, True), (2, True, False), (3, True, False)]
)
def test_a_paused_v2_countdown_is_still_armed(config: int, armed: bool, counting: bool) -> None:
    countdown = v2_countdown(countdown_config=config, sw_auto_power_off=1, countdown_current_s=42)
    assert countdown == Countdown(armed, counting, True, 42.0)


def test_a_stock_v1_countdown_is_read_from_its_strings() -> None:
    counting = {**STOCK_V1_ELE_DATA, "countdown_state": 1, "auto_poweroff": "1", "countdown": "94"}
    reading = stock_v1_reading_from(counting, 0.0)
    assert reading is not None and reading.countdown == Countdown(True, True, True, 94.0)


def test_a_stopped_v1_with_its_flag_still_set_is_not_armed() -> None:
    # Daniel, 2026-11-27: the stop leaves `auto_poweroff` at "1" and the count back at its preset.
    stopped = {**STOCK_V1_ELE_DATA, "countdown_state": 0, "auto_poweroff": "1", "countdown": "120"}
    reading = stock_v1_reading_from(stopped, 0.0)
    assert reading is not None and reading.countdown == Countdown(False, False, True, 120.0)


def test_no_countdown_state_means_no_countdown() -> None:
    without = {key: value for key, value in v2_pwr_info().items() if key != "countdown_config"}
    reading = v2_update_from(json.dumps({"pwr_info": without}), 0.0).reading
    assert reading is not None and reading.countdown is None
