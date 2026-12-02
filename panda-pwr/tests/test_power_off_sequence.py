# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off after a print, step by step against a pretend V2 and Moonraker (DESIGN.md 5):
armed only after a print ended while watched, the grace period, cool and idle, and ended toward
staying on by anything in doubt."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from unittest.mock import patch

from fake_devices import pretend_v2
from panda_pwr.power_off_phases import Phase
from panda_pwr.power_off_record import Outcome, load_record
from power_off_helpers import (
    PowerOffRig,
    countdown_commands_sent,
    power_off_rig,
    tick_until,
    turned_on,
)
from pretend_moonraker import PretendMoonraker

ARM_60 = json.dumps({"pwr_info": {"countdown_target_s": 60}})
STOP = json.dumps({"pwr_info": {"countdown_config": 0}})


def watching_a_print(rig: PowerOffRig) -> None:
    rig.moonraker.print_state = "printing"
    tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
    tick_until(rig.sequence, lambda state: state.last_print_state == "printing")


def counting_after_a_print(rig: PowerOffRig) -> None:
    watching_a_print(rig)
    rig.moonraker.print_state = "complete"
    tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)


def recorded_outcome(rig: PowerOffRig) -> Outcome | None:
    kept = load_record(rig.record)
    return None if kept is None else kept.outcome


def test_a_completed_print_arms_the_countdown_once_cool_and_idle(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig, patch(
        "panda_pwr.power_off_arming.os.sync"
    ) as flushed:
        counting_after_a_print(rig)
        assert rig.device.v2_pwr_info is not None
        assert rig.device.v2_pwr_info["countdown_config"] == 1
        assert countdown_commands_sent(rig.device) == [ARM_60]
        assert recorded_outcome(rig) == Outcome.COUNTING
    flushed.assert_called_once()


def test_starting_up_into_a_completed_print_does_nothing(tmp_path: Path) -> None:
    # On the U1 `complete` stays latched until dismissed on the screen: not an end seen live.
    moonraker = PretendMoonraker(print_state="complete")
    with power_off_rig(tmp_path, pretend_v2(), moonraker, turned_on()) as rig:
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        for _ in range(10):
            rig.sequence.tick()
        assert rig.sequence.state().phase == Phase.WATCHING
        assert countdown_commands_sent(rig.device) == []


def test_a_new_print_in_the_grace_period_keeps_the_printer_on(tmp_path: Path) -> None:
    settings = turned_on(POWER_OFF_GRACE_MINUTES=1)
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), settings) as rig:
        watching_a_print(rig)
        rig.moonraker.print_state = "complete"
        tick_until(rig.sequence, lambda state: state.phase == Phase.GRACE)
        rig.moonraker.print_state = "printing"
        after = tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert after.note is not None and "print started" in after.note
        assert countdown_commands_sent(rig.device) == []
        assert recorded_outcome(rig) == Outcome.GAVE_UP


def test_hot_heaters_hold_it_back_until_it_gives_up(tmp_path: Path) -> None:
    moonraker = PretendMoonraker()
    moonraker.heaters["extruder"] = 210.0
    with power_off_rig(tmp_path, pretend_v2(), moonraker, turned_on()) as rig:
        watching_a_print(rig)
        rig.moonraker.print_state = "complete"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COOLING)
        after = tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert after.note is not None and "did not cool below 50 C" in after.note
        assert countdown_commands_sent(rig.device) == []


def test_klipper_busy_holds_the_arming_back(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        watching_a_print(rig)
        rig.moonraker.print_state = "complete"
        rig.moonraker.klipper_activity = "Printing"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COOLING)
        rig.sequence.tick()
        assert countdown_commands_sent(rig.device) == []
        rig.moonraker.klipper_activity = "Ready"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)


def test_a_cancelled_print_counts_only_when_asked(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        watching_a_print(rig)
        rig.moonraker.print_state = "cancelled"
        rig.sequence.tick()
        assert rig.sequence.state().phase == Phase.WATCHING
        rig.write_settings(**turned_on(POWER_OFF_ALSO_AFTER_FAILED="true"))
        rig.moonraker.print_state = "printing"
        rig.sequence.tick()
        rig.moonraker.print_state = "cancelled"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)


def test_the_printer_moving_cancels_a_running_countdown(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        counting_after_a_print(rig)
        rig.moonraker.klipper_activity = "Printing"
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert countdown_commands_sent(rig.device) == [ARM_60, STOP]
        assert recorded_outcome(rig) == Outcome.CANCELLED


def test_moonraker_lost_while_counting_cancels(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        counting_after_a_print(rig)
        rig.moonraker.down = True
        after = tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert after.note is not None and "stays on" in after.note
        assert countdown_commands_sent(rig.device) == [ARM_60, STOP]


def test_turning_the_setting_off_while_counting_cancels(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        counting_after_a_print(rig)
        rig.write_settings(POWER_OFF_AFTER_PRINT="false")
        tick_until(rig.sequence, lambda state: state.phase == Phase.OFF)
        assert countdown_commands_sent(rig.device) == [ARM_60, STOP]


def test_cancel_on_the_page_stops_the_countdown(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        counting_after_a_print(rig)
        loop = threading.Thread(target=rig.sequence.run, daemon=True)
        loop.start()
        try:
            after = rig.sequence.cancel_from_page(10.0)
        finally:
            rig.sequence.stop()
            loop.join(timeout=5)
        assert after.phase == Phase.WATCHING
        assert countdown_commands_sent(rig.device) == [ARM_60, STOP]


def test_an_arm_the_panda_pwr_does_not_confirm_keeps_the_printer_on(tmp_path: Path) -> None:
    device = pretend_v2()
    device.apply_command = lambda pwr_info, change: None
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        watching_a_print(rig)
        rig.moonraker.print_state = "complete"
        after = tick_until(rig.sequence, lambda state: "could not be armed" in (state.note or ""))
        assert after.phase == Phase.WATCHING
        assert recorded_outcome(rig) == Outcome.GAVE_UP
