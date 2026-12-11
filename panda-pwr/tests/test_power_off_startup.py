# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""At service start (DESIGN.md 5, steps 9 and 10): a countdown left running is cancelled only with
the power-off turned on, and the plugin's own interrupted power-off starts over."""

from __future__ import annotations

import time
from pathlib import Path

from fake_devices import pretend_v2
from panda_pwr.power_off_phases import Phase
from panda_pwr.power_off_record import Outcome, PowerOffRecord, load_record, save_record
from panda_pwr.power_off_startup_notes import ENDED_WHILE_AWAY, LEFT_RUNNING, RESUMED
from power_off_helpers import (
    countdown_commands_sent,
    counting_v2,
    power_off_rig,
    tick_until,
    turned_on,
)
from pretend_moonraker import PretendMoonraker

STOP = '{"pwr_info": {"countdown_config": 0}}'


def armed_record(path: Path, seconds_ago: float) -> None:
    armed_at = time.time() - seconds_ago
    save_record(path, PowerOffRecord(Outcome.COUNTING, "armed", armed_at, armed_at, 60))


def test_with_the_setting_off_a_running_countdown_is_left_alone(tmp_path: Path) -> None:
    device = counting_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), {}) as rig:
        tick_until(rig.sequence, lambda state: state.phase == Phase.OFF)
        for _ in range(5):
            rig.sequence.tick()
        assert countdown_commands_sent(device) == []


def test_with_the_setting_on_a_running_countdown_is_cancelled(tmp_path: Path) -> None:
    device = counting_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        after = tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert after.note == LEFT_RUNNING
        assert countdown_commands_sent(device) == [STOP]
        kept = load_record(rig.record)
        assert kept is not None and kept.outcome == Outcome.CANCELLED


def test_an_interrupted_power_off_starts_over_from_the_grace_period(tmp_path: Path) -> None:
    armed_record(tmp_path / "power-off.json", seconds_ago=300)
    device = counting_v2()
    settings = turned_on(POWER_OFF_GRACE_MINUTES=5)
    with power_off_rig(tmp_path, device, PretendMoonraker(), settings) as rig:
        after = tick_until(rig.sequence, lambda state: state.phase == Phase.GRACE)
        assert after.note == RESUMED
        assert countdown_commands_sent(device) == [STOP]


def test_an_old_record_is_not_resumed(tmp_path: Path) -> None:
    armed_record(tmp_path / "power-off.json", seconds_ago=2 * 3600)
    device = counting_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        after = tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert after.note == LEFT_RUNNING


def test_a_record_left_counting_with_no_countdown_is_closed(tmp_path: Path) -> None:
    armed_record(tmp_path / "power-off.json", seconds_ago=600)
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        kept = load_record(rig.record)
        assert kept is not None and kept.outcome == Outcome.ENDED
        assert kept.reason == ENDED_WHILE_AWAY and kept.armed_at is not None
