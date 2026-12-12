# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A countdown that may be armed is an obligation the plugin keeps until the Panda PWR it was armed
on shows it stopped: past the start-up wait, through an error after the arm was sent, and never
discharged by another Panda PWR saying it is stopped (Daniel's second review of 0.2.0)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fake_devices import pretend_v2, v2_takes_command
from panda_pwr import power_off_arming
from panda_pwr.power_off_phases import Phase
from power_off_helpers import (
    countdown_commands_sent,
    counting_v2,
    device_counting,
    follow,
    power_off_rig,
    print_ends,
    tick_until,
    turned_on,
)
from pretend_moonraker import PretendMoonraker
from pretend_pwr import running


def test_a_start_up_cancel_never_confirmed_stays_owed_past_the_wait(tmp_path: Path) -> None:
    device = counting_v2()
    device.answers_commands = False
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        time.sleep(rig.sequence.timing.startup_wait_seconds)
        latched = tick_until(rig.sequence, lambda state: state.phase != Phase.STARTING)
        assert latched.phase == Phase.CANCELLING
        device.answers_commands = True
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert not device_counting(device)


def test_an_error_after_the_arm_was_sent_keeps_the_obligation(tmp_path: Path) -> None:
    real_arm = power_off_arming.arm_and_confirm

    def arm_then_fail(*arguments: Any, **options: Any) -> Any:
        real_arm(*arguments, **options)
        raise RuntimeError("something after the arm went wrong")

    device = pretend_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        with patch("panda_pwr.power_off_arming.arm_and_confirm", side_effect=arm_then_fail):
            print_ends(rig)
            latched = tick_until(
                rig.sequence, lambda state: state.phase in (Phase.CANCELLING, Phase.WATCHING)
            )
        assert latched.phase == Phase.CANCELLING
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert not device_counting(device)


def test_another_panda_pwr_saying_stopped_does_not_discharge_it(tmp_path: Path) -> None:
    armed_on = pretend_v2()
    other = pretend_v2()
    with running(other), power_off_rig(
        tmp_path, armed_on, PretendMoonraker(), turned_on()
    ) as rig:
        print_ends(rig)
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        # The cancel is lost on the way: this Panda PWR keeps counting.
        armed_on.apply_command = lambda pwr_info, change: None
        armed_on.answers_commands = False
        rig.moonraker.klipper_activity = "Printing"
        tick_until(rig.sequence, lambda state: state.phase == Phase.CANCELLING)
        follow(rig, other, **turned_on())
        for _ in range(3):
            rig.sequence.tick()
        assert rig.sequence.state().phase == Phase.CANCELLING
        assert countdown_commands_sent(other) == []
        assert device_counting(armed_on)
        armed_on.apply_command = v2_takes_command
        armed_on.answers_commands = True
        follow(rig, armed_on, **turned_on())
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert not device_counting(armed_on)
