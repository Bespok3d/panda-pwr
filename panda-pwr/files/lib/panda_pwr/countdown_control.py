# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arming and cancelling the Panda PWR's countdown, each counted only once the device's own
readings show it (DESIGN.md 5, steps 5, 6 and 8). Never by the count's timing.

Only the V2 and a V1 on BIQU's firmware have a countdown this plugin knows. Commands go through the
same lock as the USB switches, so the two never interleave on one connection. A confirmation
counts only from the connection the command went to (a reconnect or a new address while waiting
refuses it, as a USB switch does), and a cancel only on the Panda PWR the countdown was armed on
(countdown_target.py). Every wait and request keeps to the caller's deadline, if it gives one
(Daniel's reviews of 0.2.0).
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
from panda_pwr.countdown_preconditions import (
    COUNTDOWN_FAMILIES,
    command_lock,
    countdown_family,
    family_of_target,
)
from panda_pwr.countdown_refusal import ArmNotSentError, CountdownRefusedError, within
from panda_pwr.countdown_target import CountdownTarget, refuse_another_target
from panda_pwr.device_commands import (
    SENDING_FAILURES,
    post_to_stock_v1_then_read,
    send_v2_command,
)
from panda_pwr.device_http import REQUEST_TIMEOUT_SECONDS
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.readings import Countdown, PowerReading

__all__ = [
    "COUNTDOWN_FAMILIES",
    "ArmNotSentError",
    "CountdownRefusedError",
    "arm_and_confirm",
    "cancel_and_confirm",
]

CountdownCheck = Callable[[Countdown], bool]


def arm_and_confirm(
    monitor: PwrMonitor, delay_seconds: int, confirm_seconds: float, armed_on: CountdownTarget
) -> Countdown:
    """Arms only `armed_on`, checked under the command lock just before sending, so an address
    change after the record was written can never arm another Panda PWR (Daniel's third review)."""
    def armed_to_cut(countdown: Countdown) -> bool:
        remaining = countdown.remaining_seconds
        within_delay = remaining is None or remaining <= delay_seconds
        return countdown.counting and countdown.cuts_when_done is True and within_delay

    with command_lock(monitor, None):
        family = family_of_target(monitor, armed_on)
        command = {
            FirmwareFamily.V2: v2_arm_command(delay_seconds),
            FirmwareFamily.STOCK_V1: stock_v1_arm_form(delay_seconds),
        }[family]
        return send_and_confirm(monitor, family, command, armed_to_cut, (confirm_seconds, None))


def cancel_and_confirm(
    monitor: PwrMonitor,
    confirm_seconds: float,
    armed_on: CountdownTarget | None = None,
    deadline: float | None = None,
) -> Countdown:
    """`armed_on`: the Panda PWR the countdown belongs to, None for whichever is followed (the
    start-up check). `deadline`: when everything must be done, None for each step's own limit."""
    limits = (confirm_seconds, deadline)
    with command_lock(monitor, deadline):
        family = countdown_family(monitor)
        refuse_another_target(monitor, armed_on, within(deadline, REQUEST_TIMEOUT_SECONDS))
        if family == FirmwareFamily.V2:
            return send_and_confirm(monitor, family, v2_stop_command(), stopped, limits)
        send_and_confirm(monitor, family, STOCK_V1_STOP_FORM, stopped, limits)
        return send_and_confirm(monitor, family, STOCK_V1_CLEAR_CUT_FORM, will_not_cut, limits)


def stopped(countdown: Countdown) -> bool:
    return not countdown.armed


def will_not_cut(countdown: Countdown) -> bool:
    return not countdown.armed and countdown.cuts_when_done is False


def send_and_confirm(
    monitor: PwrMonitor,
    family: FirmwareFamily,
    command: str,
    wanted: CountdownCheck,
    limits: tuple[float, float | None],
) -> Countdown:
    confirm_seconds, deadline = limits
    generation, address = monitor.follow_generation, monitor.following_address()
    sent_at = time.monotonic()
    try:
        if family == FirmwareFamily.V2:
            send_v2_command(monitor, command)
        else:
            post_to_stock_v1_then_read(monitor, command, deadline)
    except SENDING_FAILURES as failure:
        raise CountdownRefusedError(f"the command could not be sent: {failure}") from failure

    def shows_it(reading: PowerReading) -> bool:
        countdown = reading.countdown
        return reading.received_at >= sent_at and countdown is not None and wanted(countdown)

    confirmed = monitor.store.wait_for_reading(shows_it, within(deadline, confirm_seconds))
    if monitor.follow_generation != generation or monitor.following_address() != address:
        raise CountdownRefusedError("the Panda PWR connection changed while confirming the command")
    if confirmed is None or confirmed.countdown is None:
        raise CountdownRefusedError("the Panda PWR did not confirm the countdown command")
    return confirmed.countdown
