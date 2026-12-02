# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off's safety paths from Daniel's review of 0.2.0: heaters watched through the
countdown, a fresh look after the flush, and a cancel that is never forgotten until the Panda PWR
shows it stopped."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from fake_devices import pretend_v2
from panda_pwr import power_off_steps
from panda_pwr.power_off_phases import Phase
from panda_pwr.power_off_record import Outcome, PowerOffRecord, load_record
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


def print_ends(rig: PowerOffRig) -> None:
    rig.moonraker.print_state = "printing"
    tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
    tick_until(rig.sequence, lambda state: state.last_print_state == "printing")
    rig.moonraker.print_state = "complete"


def device_counting(rig: PowerOffRig) -> bool:
    return rig.device.v2_pwr_info is not None and rig.device.v2_pwr_info["countdown_config"] == 1


def test_a_heater_with_a_target_holds_the_arming_back(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        rig.moonraker.targets["heater_bed"] = 60.0
        print_ends(rig)
        tick_until(rig.sequence, lambda state: state.phase == Phase.COOLING)
        for _ in range(3):
            rig.sequence.tick()
        assert countdown_commands_sent(rig.device) == []


def test_a_heater_switched_on_during_the_countdown_cancels_it(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        print_ends(rig)
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        rig.moonraker.targets["extruder"] = 200.0
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert countdown_commands_sent(rig.device) == [ARM_60, STOP]


def test_a_print_started_during_the_flush_is_seen_before_arming(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        print_ends(rig)
        tick_until(rig.sequence, lambda state: state.phase == Phase.COOLING)

        def print_starts() -> None:
            rig.moonraker.print_state = "printing"

        with patch("panda_pwr.power_off_steps.os.sync", side_effect=print_starts):
            rig.sequence.tick()
        assert countdown_commands_sent(rig.device) == []
        assert rig.sequence.state().phase != Phase.COUNTING


def test_an_arm_and_a_cancel_both_unconfirmed_keep_cancelling(tmp_path: Path) -> None:
    device = pretend_v2()
    device.answers_commands = False
    settings = turned_on()
    with power_off_rig(tmp_path, device, PretendMoonraker(), settings) as rig:
        print_ends(rig)
        cancelling = tick_until(rig.sequence, lambda state: state.phase == Phase.CANCELLING)
        assert cancelling.note is not None and "may switch off" in cancelling.note
        rig.sequence.tick()
        assert rig.sequence.state().phase == Phase.CANCELLING
        device.answers_commands = True
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert not device_counting(rig)


def test_a_cancel_that_failed_is_not_forgotten_when_the_printer_goes_quiet(tmp_path: Path) -> None:
    device = pretend_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        print_ends(rig)
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        device.answers_commands = False
        rig.moonraker.klipper_activity = "Printing"
        tick_until(rig.sequence, lambda state: state.phase == Phase.CANCELLING)
        rig.moonraker.klipper_activity = "Ready"
        device.answers_commands = True
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert not device_counting(rig)


def test_a_record_that_cannot_be_written_after_arming_cancels(tmp_path: Path) -> None:
    real_save = power_off_steps.save_record

    def disk_full(path: Path | None, record: PowerOffRecord) -> None:
        if record.outcome == Outcome.COUNTING:
            raise OSError(28, "No space left on device")
        real_save(path, record)

    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig, patch(
        "panda_pwr.power_off_steps.save_record", side_effect=disk_full
    ):
        print_ends(rig)
        tick_until(rig.sequence, lambda state: "record" in (state.note or ""))
        tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert countdown_commands_sent(rig.device) == [ARM_60, STOP]
        kept = load_record(rig.record)
        assert kept is not None and kept.outcome == Outcome.CANCELLED
