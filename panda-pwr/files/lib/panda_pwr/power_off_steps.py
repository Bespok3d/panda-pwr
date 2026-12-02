# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One step of the power-off after a print, for each phase that reads the printer (DESIGN.md 5).

Each takes the state, the settings and what Moonraker says now, and returns the next state. A new
print ends any of them. Klipper busy (`idle_timeout`) holds the arming back rather than ending the
grace period, since end-of-print macros keep it busy for a moment; once the countdown runs, it
cancels it.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, arm_and_confirm
from panda_pwr.freshness import reading_is_current
from panda_pwr.moonraker_reads import PrinterState
from panda_pwr.power_off_endings import cancel_countdown, give_up, stop_after_unconfirmed_arm
from panda_pwr.power_off_phases import (
    PRINTING_STATES,
    Phase,
    SequenceContext,
    SequenceState,
    ends_a_print,
)
from panda_pwr.power_off_record import Outcome, PowerOffRecord, save_record
from panda_pwr.power_off_settings import PowerOffSettings

Step = Callable[[SequenceContext, SequenceState, PowerOffSettings, PrinterState], SequenceState]

PRINT_FINISHED = "The print finished."
NEW_PRINT = "A print started, so the printer stays on."
BUSY_WHILE_COUNTING = "The printer started printing or moving, so the countdown was cancelled."
STOPPED_ON_DEVICE = "The countdown was stopped on the Panda PWR itself."
ARMED = "Countdown armed: the Panda PWR switches the printer off when it ends."


def watch(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    seen = replace(state, last_print_state=printer.print_state)
    if not ends_a_print(state.last_print_state, printer.print_state, settings.also_after_failed):
        return seen
    return start_grace(seen, settings, PRINT_FINISHED)


def start_grace(state: SequenceState, settings: PowerOffSettings, why: str) -> SequenceState:
    ends_at = time.monotonic() + settings.grace_minutes * 60
    return replace(state, phase=Phase.GRACE, deadline=ends_at, note=why)


def grace(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    if printer.print_state in PRINTING_STATES:
        return give_up(context, state, NEW_PRINT)
    if time.monotonic() < (state.deadline or 0.0):
        return state
    gives_up_at = time.monotonic() + context.timing.cooling_cap_seconds
    return replace(state, phase=Phase.COOLING, deadline=gives_up_at)


def cooling(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    if printer.print_state in PRINTING_STATES:
        return give_up(context, state, NEW_PRINT)
    hottest = printer.hottest_heater()
    cool = hottest is None or hottest < settings.cool_below_c
    if cool and not printer.klipper_busy:
        return arm(context, state, settings)
    if time.monotonic() < (state.deadline or 0.0):
        return state
    minutes = context.timing.cooling_cap_seconds / 60
    return give_up(
        context, state,
        f"The heaters did not cool below {settings.cool_below_c} C, or Klipper stayed busy, within "
        f"{minutes:.0f} minutes, so the printer stays on.",
    )


def arm(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings
) -> SequenceState:
    os.sync()  # What is already written reaches the flash before the countdown starts (step 4).
    delay = settings.cut_delay_seconds
    try:
        arm_and_confirm(context.monitor, delay, context.timing.confirm_seconds)
    except CountdownRefusedError as refusal:
        stop_failed = stop_after_unconfirmed_arm(context)
        reason = f"The countdown could not be armed ({refusal}), so the printer stays on."
        return give_up(context, state, reason + stop_failed)
    armed = PowerOffRecord(Outcome.COUNTING, ARMED, time.time(), time.time(), delay)
    save_record(context.record_path, armed)
    return replace(state, phase=Phase.COUNTING, deadline=None, note=ARMED)


def counting(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    if printer.print_state in PRINTING_STATES or printer.klipper_busy:
        return cancel_countdown(context, state, BUSY_WHILE_COUNTING)
    snapshot = context.monitor.snapshot()
    countdown = None if snapshot.reading is None else snapshot.reading.countdown
    current = reading_is_current(snapshot, time.monotonic())
    if countdown is None or countdown.armed or not current:
        return state
    return give_up(context, state, STOPPED_ON_DEVICE, Outcome.CANCELLED)


PHASE_STEPS: dict[Phase, Step] = {
    Phase.WATCHING: watch,
    Phase.GRACE: grace,
    Phase.COOLING: cooling,
    Phase.COUNTING: counting,
}
