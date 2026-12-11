# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the power-off does next, decided once per tick (DESIGN.md 5): a cancel not yet confirmed
first, whatever else holds; then the start-up check, which reads the plugin's own record before
the setting; then the setting and a cancel from the page, neither of which needs Moonraker; then
the phase's own step with what Moonraker says now.
"""

from __future__ import annotations

from dataclasses import replace

from panda_pwr.moonraker_reads import MoonrakerUnavailableError, read_printer_state
from panda_pwr.power_off_endings import cancel_countdown, give_up, keep_cancelling
from panda_pwr.power_off_phases import (
    ARMED_PHASES,
    CANCELLABLE_PHASES,
    Phase,
    SequenceContext,
    SequenceState,
)
from panda_pwr.power_off_record import Outcome
from panda_pwr.power_off_settings import PowerOffSettings
from panda_pwr.power_off_startup import check_at_start
from panda_pwr.power_off_steps import PHASE_STEPS

TURNED_OFF = "Power off after print was turned off in the settings."
CANCELLED_ON_PAGE = "Cancelled on the plugin's page, so the printer stays on."


def next_state(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    cancel_asked: bool,
) -> SequenceState:
    if state.phase == Phase.CANCELLING:
        return keep_cancelling(context, state)
    # Before the setting: a power-off of ours left counting is owed even with it off now.
    if state.phase == Phase.STARTING:
        return check_at_start(context, state, settings)
    if not settings.turned_on:
        return turned_off(context, state)
    decided = decided_without_the_printer(context, state, settings, cancel_asked)
    return decided if decided is not None else step_with_the_printer(context, state, settings)


def decided_without_the_printer(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    cancel_asked: bool,
) -> SequenceState | None:
    """Turned on just now, or a cancel: neither needs Moonraker."""
    if state.phase == Phase.OFF:
        return SequenceState(Phase.WATCHING)
    if cancel_asked and state.phase in CANCELLABLE_PHASES:
        return end_without_cut(context, state, CANCELLED_ON_PAGE, Outcome.CANCELLED)
    return None


def step_with_the_printer(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings
) -> SequenceState:
    try:
        printer = read_printer_state(context.moonraker_url)
    except MoonrakerUnavailableError as failure:
        return moonraker_lost(context, state, str(failure))
    return PHASE_STEPS[state.phase](context, state, settings, printer)


def turned_off(context: SequenceContext, state: SequenceState) -> SequenceState:
    if state.phase not in CANCELLABLE_PHASES:
        return replace(state, phase=Phase.OFF, deadline=None)
    ended = end_without_cut(context, state, TURNED_OFF, Outcome.CANCELLED)
    return ended if ended.phase in ARMED_PHASES else replace(ended, phase=Phase.OFF)


def moonraker_lost(context: SequenceContext, state: SequenceState, why: str) -> SequenceState:
    if state.phase not in CANCELLABLE_PHASES:
        return replace(state, last_print_state=None)
    reason = f"{why}, so the printer stays on."
    return end_without_cut(context, state, reason, Outcome.GAVE_UP)


def end_without_cut(
    context: SequenceContext, state: SequenceState, reason: str, outcome: Outcome
) -> SequenceState:
    if state.phase in ARMED_PHASES:
        return cancel_countdown(context, state, reason)
    return give_up(context, state, reason, outcome)


def after_an_error(state: SequenceState, failure: Exception) -> SequenceState:
    what = f"The power-off stopped on an error ({type(failure).__name__})"
    if state.phase in ARMED_PHASES:
        return replace(state, phase=Phase.CANCELLING, note=f"{what}: cancelling the countdown.")
    if state.phase in CANCELLABLE_PHASES:
        return replace(state, phase=Phase.WATCHING, deadline=None, note=f"{what}; staying on.")
    return replace(state, note=f"{what}. Trying again.")
