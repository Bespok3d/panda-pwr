# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The service told to stop during a countdown (an update, an uninstall, a daemon restart): the
countdown is cancelled while the connection is still there, and a cancel that is not confirmed
leaves the record counting, for the start-up check (Daniel's review of 0.2.0)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from fake_devices import pretend_stock_v1, pretend_v2, stock_v1_takes_usb_form
from panda_pwr.power_off_phases import Phase
from panda_pwr.power_off_record import Outcome, load_record
from panda_pwr.power_off_sequence import PowerOffSequence
from power_off_helpers import countdown_commands_sent, power_off_rig, tick_until, turned_on
from pretend_moonraker import PretendMoonraker
from pretend_pwr import PretendPwr

STOP = json.dumps({"pwr_info": {"countdown_config": 0}})


def running_in_background(sequence: PowerOffSequence) -> threading.Thread:
    loop = threading.Thread(target=sequence.run, daemon=True)
    loop.start()
    return loop


def test_stopping_the_service_during_the_countdown_cancels_it(tmp_path: Path) -> None:
    with power_off_rig(tmp_path, pretend_v2(), PretendMoonraker(), turned_on()) as rig:
        rig.moonraker.print_state = "printing"
        tick_until(rig.sequence, lambda state: state.last_print_state == "printing")
        rig.moonraker.print_state = "complete"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        loop = running_in_background(rig.sequence)
        rig.sequence.shutdown(5.0)
        loop.join(timeout=5)
        assert countdown_commands_sent(rig.device)[-1] == STOP
        kept = load_record(rig.record)
        assert kept is not None and kept.outcome == Outcome.CANCELLED


def test_an_unconfirmed_cancel_at_stop_leaves_the_record_counting(tmp_path: Path) -> None:
    device = pretend_v2()
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        rig.moonraker.print_state = "printing"
        tick_until(rig.sequence, lambda state: state.last_print_state == "printing")
        rig.moonraker.print_state = "complete"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        device.answers_commands = False
        rig.sequence.shutdown(1.0)
        kept = load_record(rig.record)
        assert kept is not None and kept.outcome == Outcome.COUNTING


def test_stopping_keeps_to_one_deadline_through_a_slow_tick_and_a_slow_v1(tmp_path: Path) -> None:
    """A tick in flight for 1 s, then a V1 that takes 1.5 s per command and needs two to cancel:
    the stop still returns within its budget, and the unconfirmed cancel stays in the record."""
    device = pretend_stock_v1()

    def slow_v1(pretend: PretendPwr, path: str, form: str) -> None:
        if "countdown_ctl=0" in form or "auto_poweroff=0" in form:
            time.sleep(1.5)
        stock_v1_takes_usb_form(pretend, path, form)

    device.on_post = slow_v1
    with power_off_rig(tmp_path, device, PretendMoonraker(), turned_on()) as rig:
        rig.moonraker.print_state = "printing"
        tick_until(rig.sequence, lambda state: state.last_print_state == "printing")
        rig.moonraker.print_state = "complete"
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        in_flight = threading.Thread(target=hold_a_tick, args=(rig.sequence, 1.0), daemon=True)
        in_flight.start()
        time.sleep(0.1)
        started = time.monotonic()
        rig.sequence.shutdown(3.0)
        took = time.monotonic() - started
        assert took < 3.5, took
        kept = load_record(rig.record)
        assert kept is not None and kept.outcome == Outcome.COUNTING


def hold_a_tick(sequence: PowerOffSequence, seconds: float) -> None:
    with sequence._tick_lock:  # noqa: SLF001  standing in for a tick that is slow on the network
        time.sleep(seconds)
