# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One step of the power-off after a print, for each phase that reads the printer (DESIGN.md 5).

Each takes the state, the settings and what Moonraker says now, and returns the next state. A new
print ends any of them. The printer is quiet enough to switch off when nothing prints, Klipper is
idle, no heater has a target and every heater is below the setting. Not quiet holds the arming back
rather than ending the grace period (end-of-print macros keep Klipper busy for a moment); once the
countdown runs, it cancels it. The printer is read once more after the flush, right before arming,
since the flush can take a while (Daniel's review of 0.2.0).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, arm_and_confirm
from panda_pwr.freshness import reading_is_current
from panda_pwr.moonraker_reads import MoonrakerUnavailableError, PrinterState, read_printer_state
from panda_pwr.power_off_endings import cancel_countdown, give_up
from panda_pwr.power_off_phases import (
    PRINTING_STATES,
    Phase,
    SequenceContext,
    SequenceState,
    ends_a_print,
)
from panda_pwr.power_off_record import Outcome, PowerOffRecord, save_record
from panda_pwr.power_off_settings import PowerOffSettings, read_power_off_settings

Step = Callable[[SequenceContext, SequenceState, PowerOffSettings, PrinterState], SequenceState]

PRINT_FINISHED = "The print finished."
NEW_PRINT = "A print started, so the printer stays on."
BUSY_WHILE_COUNTING = (
    "The printer started printing, moving or heating, so the countdown was cancelled."
)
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


def quiet_enough(printer: PrinterState, settings: PowerOffSettings) -> bool:
    return (
        printer.print_state not in PRINTING_STATES
        and not printer.klipper_busy
        and not printer.heater_targeted()
        and printer.hottest_heater() < settings.cool_below_c
    )


def cooling(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    if printer.print_state in PRINTING_STATES:
        return give_up(context, state, NEW_PRINT)
    if quiet_enough(printer, settings):
        return flush_then_arm(context, state)
    if time.monotonic() < (state.deadline or 0.0):
        return state
    minutes = context.timing.cooling_cap_seconds / 60
    return give_up(
        context, state,
        f"The heaters did not cool below {settings.cool_below_c} C, or the printer did not go "
        f"quiet, within {minutes:.0f} minutes, so the printer stays on.",
    )


def flush_then_arm(context: SequenceContext, state: SequenceState) -> SequenceState:
    os.sync()  # What is already written reaches the flash before the countdown starts (step 4).
    settings = read_power_off_settings(context.settings_path)
    try:
        printer = read_printer_state(context.moonraker_url)
    except MoonrakerUnavailableError as failure:
        return give_up(context, state, f"{failure}, so the printer stays on.")
    if printer.print_state in PRINTING_STATES:
        return give_up(context, state, NEW_PRINT)
    if not settings.turned_on or not quiet_enough(printer, settings):
        return state
    return arm(context, state, settings.cut_delay_seconds)


def arm(context: SequenceContext, state: SequenceState, delay_seconds: int) -> SequenceState:
    try:
        arm_and_confirm(context.monitor, delay_seconds, context.timing.confirm_seconds)
    except CountdownRefusedError as refusal:
        reason = f"The countdown could not be armed ({refusal}), so the printer stays on."
        return cancel_countdown(context, state, reason, Outcome.GAVE_UP)
    armed_at = time.time()
    try:
        save_record(
            context.record_path,
            PowerOffRecord(Outcome.COUNTING, ARMED, armed_at, armed_at, delay_seconds),
        )
    except OSError as failure:
        reason = f"The countdown was armed, but its record could not be written ({failure})."
        return cancel_countdown(context, state, reason + " So it was cancelled.")
    return replace(state, phase=Phase.COUNTING, deadline=None, note=ARMED)


def counting(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    printer: PrinterState,
) -> SequenceState:
    if not quiet_enough(printer, settings):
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
