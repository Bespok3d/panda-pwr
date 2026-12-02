# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arming and cancelling the Panda PWR's countdown, each counted only once the device's own
readings show it (DESIGN.md 5, steps 5, 6 and 8). Never by the count's timing.

Only the V2 and a V1 on BIQU's firmware have a countdown this plugin knows. Commands go through the
same lock as the USB switches, so the two never interleave on one connection. A confirmation
counts only from the connection the command went to: a reconnect or a new address while waiting
refuses it, as a USB switch does (Daniel's review of 0.2.0).
"""

from __future__ import annotations

import time
from collections.abc import Callable

from panda_pwr.countdown_commands import (
    STOCK_V1_CLEAR_CUT_FORM,
    STOCK_V1_STOP_FORM,
    stock_v1_arm_form,
    v2_arm_command,
    v2_stop_command,
)
from panda_pwr.device_commands import (
    SENDING_FAILURES,
    post_to_stock_v1_then_read,
    send_v2_command,
)
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.readings import Countdown, PowerReading

COUNTDOWN_FAMILIES = frozenset({FirmwareFamily.V2, FirmwareFamily.STOCK_V1})

CountdownCheck = Callable[[Countdown], bool]


class CountdownRefusedError(Exception):
    """The countdown could not be armed or cancelled. The message is ours, safe to show."""


def countdown_family(monitor: PwrMonitor) -> FirmwareFamily:
    snapshot = monitor.snapshot()
    firmware = snapshot.firmware
    if snapshot.state != ConnectionState.READING or firmware is None:
        raise CountdownRefusedError("the Panda PWR is not being read right now")
    if firmware.family not in COUNTDOWN_FAMILIES:
        raise CountdownRefusedError("this Panda PWR's firmware has no countdown this plugin knows")
    return firmware.family


def arm_and_confirm(monitor: PwrMonitor, delay_seconds: int, confirm_seconds: float) -> Countdown:
    def armed_to_cut(countdown: Countdown) -> bool:
        remaining = countdown.remaining_seconds
        within_delay = remaining is None or remaining <= delay_seconds
        return countdown.counting and countdown.cuts_when_done is True and within_delay

    with monitor.usb_command_lock:
        family = countdown_family(monitor)
        command = {
            FirmwareFamily.V2: v2_arm_command(delay_seconds),
            FirmwareFamily.STOCK_V1: stock_v1_arm_form(delay_seconds),
        }[family]
        return send_and_confirm(monitor, family, command, armed_to_cut, confirm_seconds)


def cancel_and_confirm(monitor: PwrMonitor, confirm_seconds: float) -> Countdown:
    with monitor.usb_command_lock:
        family = countdown_family(monitor)
        if family == FirmwareFamily.V2:
            return send_and_confirm(
                monitor, family, v2_stop_command(), stopped, confirm_seconds
            )
        send_and_confirm(monitor, family, STOCK_V1_STOP_FORM, stopped, confirm_seconds)
        return send_and_confirm(
            monitor, family, STOCK_V1_CLEAR_CUT_FORM, will_not_cut, confirm_seconds
        )


def stopped(countdown: Countdown) -> bool:
    return not countdown.armed


def will_not_cut(countdown: Countdown) -> bool:
    return not countdown.armed and countdown.cuts_when_done is False


def send_and_confirm(
    monitor: PwrMonitor,
    family: FirmwareFamily,
    command: str,
    wanted: CountdownCheck,
    confirm_seconds: float,
) -> Countdown:
    generation, address = monitor.follow_generation, monitor.following_address()
    sent_at = time.monotonic()
    send = send_v2_command if family == FirmwareFamily.V2 else post_to_stock_v1_then_read
    try:
        send(monitor, command)
    except SENDING_FAILURES as failure:
        raise CountdownRefusedError(f"the command could not be sent: {failure}") from failure

    def shows_it(reading: PowerReading) -> bool:
        countdown = reading.countdown
        return reading.received_at >= sent_at and countdown is not None and wanted(countdown)

    confirmed = monitor.store.wait_for_reading(shows_it, confirm_seconds)
    if monitor.follow_generation != generation or monitor.following_address() != address:
        raise CountdownRefusedError("the Panda PWR connection changed while confirming the command")
    if confirmed is None or confirmed.countdown is None:
        raise CountdownRefusedError("the Panda PWR did not confirm the countdown command")
    return confirmed.countdown
