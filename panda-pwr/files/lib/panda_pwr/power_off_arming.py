# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Arming the Panda PWR's countdown (DESIGN.md 5, steps 4 to 6), in two ticks.

The first flushes the disks and publishes the ARMING phase with the Panda PWR it is for, before
anything is sent. The second reads the printer afresh (the flush can take a while), checks the
Panda PWR is still the same one, writes the record, and only then sends the arm, checking the
Panda PWR once more under the command lock. From the arming phase on, anything that goes wrong, an
error included, is handled as a countdown that may be armed, and cancelled on that Panda PWR; the
one exception is a refusal under the lock before a byte went out, which proves nothing is armed
(Daniel's reviews of 0.2.0).
"""

from __future__ import annotations

import os
import time
from dataclasses import replace

from panda_pwr.countdown_control import ArmNotSentError, CountdownRefusedError, arm_and_confirm
from panda_pwr.countdown_target import CountdownTarget, followed_target
from panda_pwr.moonraker_reads import PrinterState
from panda_pwr.power_off_endings import cancel_countdown, give_up
from panda_pwr.power_off_phases import PRINTING_STATES, Phase, SequenceContext, SequenceState
from panda_pwr.power_off_quiet import NEW_PRINT, quiet_enough
from panda_pwr.power_off_record import Outcome, PowerOffRecord, save_record
from panda_pwr.power_off_settings import PowerOffSettings

ARMED = "Countdown armed: the Panda PWR switches the printer off when it ends."
CHANGED = "The Panda PWR changed before arming, so nothing was armed."
NOT_SENT = "The arm was not sent, so nothing was armed"


def flush_for_arming(context: SequenceContext, state: SequenceState) -> SequenceState:
    """Flush, then publish ARMING with the target before anything is sent: the next tick reads the
    printer afresh (the flush can take a while) and only then arms."""
    os.sync()  # What is already written reaches the flash before the countdown starts (step 4).
    try:
        target = followed_target(context.monitor)
    except CountdownRefusedError as refusal:
        return give_up(context, state, f"The countdown could not be armed ({refusal}).")
    return replace(state, phase=Phase.ARMING, target=target)


def arming(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    held_back = not_ready_to_arm(context, state, settings, printer)
    if held_back is not None or state.target is None:
        return held_back or give_up(context, state, CHANGED)
    return record_then_arm(context, state, state.target, settings.cut_delay_seconds)


def not_ready_to_arm(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState | None:
    """The state to go to instead of arming, or None when the arm may be sent."""
    if printer.print_state in PRINTING_STATES:
        return give_up(context, state, NEW_PRINT)
    if not quiet_enough(printer, settings):
        return replace(state, phase=Phase.COOLING, target=None)
    if state.target is None or followed_target(context.monitor) != state.target:
        return give_up(context, state, CHANGED)
    return None


def record_then_arm(
    context: SequenceContext, state: SequenceState, target: CountdownTarget, delay_seconds: int
) -> SequenceState:
    now = time.time()
    intent = PowerOffRecord(Outcome.COUNTING, ARMED, now, now, delay_seconds, target)
    try:
        save_record(context.record_path, intent)
    except OSError as failure:
        unwritten = f"The record could not be written ({failure}), so nothing was armed."
        return give_up(context, state, unwritten)
    try:
        arm_and_confirm(
            context.monitor, delay_seconds, context.timing.confirm_seconds, target
        )
    except ArmNotSentError as refusal:
        return give_up(context, state, f"{NOT_SENT} ({refusal}).")
    except CountdownRefusedError as refusal:
        reason = f"The countdown could not be armed ({refusal}), so the printer stays on."
        return cancel_countdown(context, state, reason, Outcome.GAVE_UP)
    return replace(state, phase=Phase.COUNTING, deadline=None, note=ARMED)
