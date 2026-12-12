# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What has to hold before a countdown command goes out (countdown_control.py): the Panda PWR read
now, a firmware with a countdown this plugin knows, the command lock held, and for an arm the very
Panda PWR the record names, checked under that lock (Daniel's third review of 0.2.0).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from panda_pwr.countdown_refusal import ArmNotSentError, CountdownRefusedError, seconds_left
from panda_pwr.countdown_target import CountdownTarget, refuse_another_target
from panda_pwr.device_http import REQUEST_TIMEOUT_SECONDS
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState

COUNTDOWN_FAMILIES = frozenset({FirmwareFamily.V2, FirmwareFamily.STOCK_V1})


def countdown_family(monitor: PwrMonitor) -> FirmwareFamily:
    snapshot = monitor.snapshot()
    firmware = snapshot.firmware
    if snapshot.state != ConnectionState.READING or firmware is None:
        raise CountdownRefusedError("the Panda PWR is not being read right now")
    if firmware.family not in COUNTDOWN_FAMILIES:
        raise CountdownRefusedError("this Panda PWR's firmware has no countdown this plugin knows")
    return firmware.family


@contextmanager
def command_lock(monitor: PwrMonitor, deadline: float | None) -> Iterator[None]:
    waiting = -1.0 if deadline is None else max(0.0, seconds_left(deadline))
    if not monitor.usb_command_lock.acquire(timeout=waiting):
        raise CountdownRefusedError("another command to the Panda PWR did not finish in time")
    try:
        yield
    finally:
        monitor.usb_command_lock.release()


def family_of_target(monitor: PwrMonitor, armed_on: CountdownTarget) -> FirmwareFamily:
    """Under the command lock, before anything is sent: a refusal here means nothing went out."""
    try:
        family = countdown_family(monitor)
        refuse_another_target(monitor, armed_on, REQUEST_TIMEOUT_SECONDS)
    except CountdownRefusedError as refusal:
        raise ArmNotSentError(str(refusal)) from None
    return family
