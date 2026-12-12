# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A countdown belongs to the Panda PWR it was armed on, on every path: while counting, at start
(with the setting on or off) and at the moment the arm is sent. Another Panda PWR reading
"stopped" never closes what is owed to the first, and nothing is ever armed on a Panda PWR the
plugin was not about to arm (Daniel's third review of 0.2.0)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fake_devices import pretend_v2
from panda_pwr import power_off_arming
from panda_pwr.countdown_target import CountdownTarget, followed_target
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.power_off_arming import NOT_SENT
from panda_pwr.power_off_phases import Phase, SequenceState
from panda_pwr.power_off_record import Outcome, PowerOffRecord, load_record, save_record
from panda_pwr.power_off_startup_notes import NOT_ON_TARGET, OURS_TURNED_OFF
from power_off_helpers import (
    PowerOffRig,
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
from pretend_pwr import PretendPwr, running


def owed_on(record: Path, target: CountdownTarget) -> None:
    armed_at = time.time() - 300
    save_record(record, PowerOffRecord(Outcome.COUNTING, "armed", armed_at, armed_at, 60, target))


def target_at(device: PretendPwr) -> CountdownTarget:
    return CountdownTarget(f"127.0.0.1:{device.port}", FirmwareFamily.V2.value, "owed-identity")


def record_outcome(rig: PowerOffRig) -> Outcome | None:
    kept = load_record(rig.record)
    return None if kept is None else kept.outcome


def test_counting_ignores_another_panda_pwr_reading_stopped(tmp_path: Path) -> None:
    """R05: from COUNTING, with no cancel first, the address moves to a stopped Panda PWR."""
    armed_on, other = pretend_v2(), pretend_v2()
    with running(other), power_off_rig(
        tmp_path, armed_on, PretendMoonraker(), turned_on()
    ) as rig:
        print_ends(rig)
        counting = tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        follow(rig, other, **turned_on())
        for _ in range(5):
            rig.sequence.tick()
        assert rig.sequence.state().phase == Phase.COUNTING
        assert rig.sequence.state().target == counting.target
        assert record_outcome(rig) == Outcome.COUNTING
        assert countdown_commands_sent(other) == []
        assert device_counting(armed_on)


def test_a_restart_does_not_close_what_is_owed_on_another_panda_pwr(tmp_path: Path) -> None:
    """R06: A armed in the record, B followed and stopped at start; then A followed again."""
    armed_on, followed = counting_v2(), pretend_v2()
    with running(armed_on):
        owed_on(tmp_path / "power-off.json", target_at(armed_on))
        with power_off_rig(tmp_path, followed, PretendMoonraker(), turned_on()) as rig:
            time.sleep(rig.sequence.timing.startup_wait_seconds)
            owed = tick_until(rig.sequence, lambda state: state.phase != Phase.STARTING)
            assert owed.phase == Phase.CANCELLING and owed.note == NOT_ON_TARGET
            assert owed.target == target_at(armed_on)
            assert record_outcome(rig) == Outcome.COUNTING
            assert countdown_commands_sent(followed) == []


def test_a_restart_with_the_setting_off_still_cancels_our_countdown(tmp_path: Path) -> None:
    """R06: the setting off, our record still counting, the countdown running on that Panda PWR."""
    device = counting_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), {}) as rig:
        owed_on(rig.record, followed_target(rig.monitor))
        ended = tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
        assert ended.note == OURS_TURNED_OFF
        assert not device_counting(device)
        assert record_outcome(rig) == Outcome.CANCELLED
        tick_until(rig.sequence, lambda state: state.phase == Phase.OFF)


def test_a_restart_with_the_setting_off_keeps_an_obligation_it_cannot_settle(
    tmp_path: Path,
) -> None:
    """R06: the setting off and the record owed to a Panda PWR not followed: not dropped to OFF."""
    armed_on, followed = counting_v2(), pretend_v2()
    with running(armed_on):
        owed_on(tmp_path / "power-off.json", target_at(armed_on))
        with power_off_rig(tmp_path, followed, PretendMoonraker(), {}) as rig:
            time.sleep(rig.sequence.timing.startup_wait_seconds)
            owed = tick_until(rig.sequence, lambda state: state.phase != Phase.STARTING)
            assert owed.phase == Phase.CANCELLING
            assert record_outcome(rig) == Outcome.COUNTING


def arming_settled(state: SequenceState) -> bool:
    refused = state.note is not None and state.note.startswith(NOT_SENT)
    return refused or state.phase in (Phase.COUNTING, Phase.CANCELLING)


def test_an_address_change_after_the_record_arms_nothing(tmp_path: Path) -> None:
    """R08: the address moves between writing the record and taking the command lock."""
    armed_on, other = pretend_v2(), pretend_v2()
    real_save = power_off_arming.save_record

    with running(other), power_off_rig(
        tmp_path, armed_on, PretendMoonraker(), turned_on()
    ) as rig:

        def save_then_move(*arguments: Any, **options: Any) -> None:
            real_save(*arguments, **options)
            follow(rig, other, **turned_on())

        print_ends(rig)
        with patch("panda_pwr.power_off_arming.save_record", side_effect=save_then_move):
            after = tick_until(rig.sequence, arming_settled)
        assert countdown_commands_sent(other) == []
        assert countdown_commands_sent(armed_on) == []
        assert after.phase == Phase.WATCHING and (after.note or "").startswith(NOT_SENT)
        assert record_outcome(rig) == Outcome.GAVE_UP
