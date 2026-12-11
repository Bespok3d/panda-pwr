# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arming and cancelling the countdown against pretend devices: sent each model's way, counted
only once the device's readings show it, refused plainly otherwise."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import pytest
from fake_devices import pretend_community_v1, pretend_stock_v1, pretend_v2
from monitor_helpers import SWITCHING_TIMING, monitoring, settings_for, snapshot_when
from panda_pwr.countdown_commands import DelayOutOfRangeError
from panda_pwr.countdown_control import (
    CountdownRefusedError,
    arm_and_confirm,
    cancel_and_confirm,
)
from panda_pwr.countdown_target import followed_target
from panda_pwr.monitor import PwrMonitor
from panda_pwr.readings import PowerReading
from pretend_pwr import running


def reading_present(monitor: PwrMonitor) -> None:
    snapshot_when(monitor, lambda seen: seen.reading is not None)


def test_a_v2_countdown_is_armed_and_cancelled_over_its_websocket(tmp_path: Path) -> None:
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        armed = arm_and_confirm(monitor, 60, 2.0, followed_target(monitor))
        cancelled = cancel_and_confirm(monitor, 2.0)
    assert armed.counting and armed.cuts_when_done is True and armed.remaining_seconds == 60
    assert not cancelled.armed
    assert [json.loads(text) for text in device.client_texts] == [
        {"pwr_info": {"countdown_target_s": 60}},
        {"pwr_info": {"countdown_config": 0}},
    ]


def test_a_stock_v1_countdown_is_armed_by_form_and_cancelled_in_two(tmp_path: Path) -> None:
    with running(pretend_stock_v1()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        armed = arm_and_confirm(monitor, 90, 2.0, followed_target(monitor))
        cancelled = cancel_and_confirm(monitor, 2.0)
    assert armed.counting and armed.cuts_when_done is True
    assert not cancelled.armed and cancelled.cuts_when_done is False
    assert device.posted == [
        ("/set", "countdown_val=90&countdown_ctl=1&auto_poweroff=1"),
        ("/set", "countdown_ctl=0"),
        ("/set", "auto_poweroff=0"),
    ]


def test_an_arm_the_v2_does_not_show_is_refused(tmp_path: Path) -> None:
    device = pretend_v2()
    device.apply_command = lambda pwr_info, change: None
    with running(device), monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        with pytest.raises(CountdownRefusedError, match="did not confirm"):
            arm_and_confirm(monitor, 60, 0.5, followed_target(monitor))


def test_dragonpwr_has_no_countdown_and_is_sent_nothing(tmp_path: Path) -> None:
    device = pretend_community_v1()
    with running(device), monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        with pytest.raises(CountdownRefusedError, match="no countdown"):
            arm_and_confirm(monitor, 60, 0.5, followed_target(monitor))
    assert device.posted == []
    assert all(line.startswith("GET ") for line in device.request_lines)


@pytest.mark.parametrize("delay_seconds", [0, 59, 601])
def test_a_delay_outside_the_range_is_never_sent(tmp_path: Path, delay_seconds: int) -> None:
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        with pytest.raises(DelayOutOfRangeError):
            arm_and_confirm(monitor, delay_seconds, 0.5, followed_target(monitor))
    assert device.client_texts == []


def test_a_confirmation_from_another_connection_does_not_count(tmp_path: Path) -> None:
    """A reconnect while waiting (the address changed, the V2 rebooted) could bring a reading
    that matches by chance: only one from the connection the command went to counts."""
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        real_wait = monitor.store.wait_for_reading

        def reconnected_meanwhile(
            wanted: Callable[[PowerReading], bool], timeout_seconds: float
        ) -> PowerReading | None:
            found = real_wait(wanted, timeout_seconds)
            monitor.follow_generation += 1
            return found

        with patch.object(
            monitor.store, "wait_for_reading", side_effect=reconnected_meanwhile
        ), pytest.raises(CountdownRefusedError, match="connection"):
            arm_and_confirm(monitor, 60, 2.0, followed_target(monitor))
