# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The stop's one deadline (Daniel's second and third reviews of 0.2.0): a stock V1's POST and the
read after it share it, each request taking what is left, and the stop returns on time even when a
cancel would take longer, because a socket timeout bounds silence and not length."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from fake_devices import pretend_stock_v1, stock_v1_takes_usb_form
from monitor_helpers import SWITCHING_TIMING, monitoring, settings_for, snapshot_when
from panda_pwr.countdown_control import CountdownRefusedError, cancel_and_confirm
from panda_pwr.power_off_phases import Phase, SequenceState
from panda_pwr.power_off_record import Outcome, load_record
from power_off_helpers import power_off_rig, print_ends, tick_until, turned_on
from pretend_moonraker import PretendMoonraker
from pretend_pwr import Answer, PretendPwr, running

SLOW_SECONDS = 1.5
BUDGET_SECONDS = 2.0


def slow_after_a_cancel(device: PretendPwr) -> None:
    """The cancel's POST answers after SLOW_SECONDS, and so does every read after it."""
    cancel_seen = {"posted": False}

    def slow_post(pretend: PretendPwr, path: str, form: str) -> None:
        if "countdown_ctl=0" in form:
            cancel_seen["posted"] = True
            time.sleep(SLOW_SECONDS)
        stock_v1_takes_usb_form(pretend, path, form)

    def slow_read(
        pretend: PretendPwr, method: str, path: str, headers: dict[str, str], body: bytes
    ) -> Answer | None:
        if method == "GET" and cancel_seen["posted"]:
            time.sleep(SLOW_SECONDS)
        return None

    device.on_post = slow_post
    device.on_request = slow_read


def test_a_slow_post_then_a_slow_read_keep_to_one_deadline(tmp_path: Path) -> None:
    """R07: a slow POST that succeeds, then a slow GET; together they would take 3 s."""
    device = pretend_stock_v1()
    with running(device), monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.reading is not None)
        slow_after_a_cancel(device)
        started = time.monotonic()
        with pytest.raises(CountdownRefusedError):
            cancel_and_confirm(monitor, 2.0, None, started + BUDGET_SECONDS)
        took = time.monotonic() - started
    assert took < BUDGET_SECONDS + 0.3, took


def test_the_stop_returns_on_time_whatever_the_cancel_takes(tmp_path: Path) -> None:
    """R07: a cancel that runs past the budget is abandoned, the record left counting."""
    def cancel_too_slowly(*arguments: Any, **options: Any) -> SequenceState:
        time.sleep(3.0)
        return SequenceState(Phase.WATCHING)

    with power_off_rig(tmp_path, pretend_stock_v1(), PretendMoonraker(), turned_on()) as rig:
        print_ends(rig)
        tick_until(rig.sequence, lambda state: state.phase == Phase.COUNTING)
        with patch("panda_pwr.power_off_sequence.cancel_countdown", side_effect=cancel_too_slowly):
            started = time.monotonic()
            rig.sequence.shutdown(1.0)
            took = time.monotonic() - started
        kept = load_record(rig.record)
    assert took < 1.3, took
    assert kept is not None and kept.outcome == Outcome.COUNTING
