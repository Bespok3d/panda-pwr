# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""At service start (DESIGN.md 5, steps 9 and 10).

Both models keep a countdown across a power cut and restore their output ON (measured), so a U1
booting after an outage during a power-off would be cut mid-boot. The plugin's own record comes
first, before the setting: a power-off of ours still counting is an obligation whether the setting
is on or off now (Daniel's third review). Only the Panda PWR it was armed on settles it
(countdown_evidence.py): stopped there closes the record; running there is cancelled there, and
with the setting on and the record less than an hour old the power-off starts again from the grace
period. Not read, or another Panda PWR followed, keeps it owed in the cancelling phase once the
wait is over. With no record of ours, a running countdown is cancelled only with the setting on;
with it off one set on the device's own page is left alone.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, cancel_and_confirm
from panda_pwr.countdown_evidence import (
    countdown_seen,
    shows_running,
    shows_running_on_target,
    shows_stopped,
)
from panda_pwr.countdown_target import CountdownTarget, followed_target
from panda_pwr.power_off_endings import give_up
from panda_pwr.power_off_phases import Phase, SequenceContext, SequenceState
from panda_pwr.power_off_record import Outcome, PowerOffRecord, load_record, save_record
from panda_pwr.power_off_settings import PowerOffSettings
from panda_pwr.power_off_startup_notes import (
    ENDED_WHILE_AWAY,
    LEFT_RUNNING,
    NOT_CANCELLED,
    NOT_ON_TARGET,
    NOT_READ_AT_START,
    NOT_READ_OWED,
    OURS_TURNED_OFF,
    RESUMED,
)
from panda_pwr.power_off_steps import start_grace

_log = logging.getLogger("bespok3d.panda_pwr")

def check_at_start(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings
) -> SequenceState:
    owed = record_still_counting(load_record(context.record_path))
    waiting = time.monotonic() < (state.deadline or 0.0)
    if owed is not None:
        return settle_what_is_owed(context, state, settings, owed, waiting)
    if not settings.turned_on:
        return replace(state, phase=Phase.OFF, deadline=None)
    return check_followed_at_start(context, state, settings, waiting)


def check_followed_at_start(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings, waiting: bool
) -> SequenceState:
    """No power-off of ours is owed: a countdown running on the followed Panda PWR is cancelled."""
    seen = countdown_seen(context.monitor, None)
    if seen is None:
        return state if waiting else watching(state, NOT_READ_AT_START)
    if not shows_running(seen):
        return watching(state, None)
    return cancel_left_running(context, state, settings, None, waiting)


def record_still_counting(kept: PowerOffRecord | None) -> PowerOffRecord | None:
    return kept if kept is not None and kept.outcome == Outcome.COUNTING else None


def settle_what_is_owed(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    owed: PowerOffRecord, waiting: bool,
) -> SequenceState:
    seen = countdown_seen(context.monitor, owed.target)
    if shows_stopped(seen):
        close_record_left_counting(context, owed)
        return watching(state, None)
    if shows_running_on_target(seen):
        return cancel_left_running(context, state, settings, owed, waiting)
    if waiting:
        return state
    return still_owed(state, owed, NOT_READ_OWED if seen is None else NOT_ON_TARGET)


def still_owed(state: SequenceState, owed: PowerOffRecord, why: str) -> SequenceState:
    return replace(state, phase=Phase.CANCELLING, deadline=None, note=why, target=owed.target)


def cancel_left_running(
    context: SequenceContext,
    state: SequenceState,
    settings: PowerOffSettings,
    owed: PowerOffRecord | None,
    waiting: bool,
) -> SequenceState:
    found_on = owed.target if owed is not None else target_if_known(context)
    try:
        cancel_and_confirm(context.monitor, context.timing.confirm_seconds, found_on)
    except CountdownRefusedError as refusal:
        not_yet = f"Cancelling a countdown left running: not confirmed yet ({refusal})."
        owed_now = replace(state, phase=Phase.CANCELLING, deadline=None, note=NOT_CANCELLED,
                           target=found_on)
        return replace(state, note=not_yet) if waiting else owed_now
    return after_cancelling_at_start(context, state, settings, owed)


def after_cancelling_at_start(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    owed: PowerOffRecord | None,
) -> SequenceState:
    """Ours, recent and the setting on: a power cut interrupted it, so it starts over."""
    if owed is not None and settings.turned_on and recent(context, owed):
        return start_grace(state, settings, RESUMED)
    reason = OURS_TURNED_OFF if owed is not None and not settings.turned_on else LEFT_RUNNING
    return give_up(context, state, reason, Outcome.CANCELLED)


def target_if_known(context: SequenceContext) -> CountdownTarget | None:
    try:
        return followed_target(context.monitor)
    except CountdownRefusedError:
        return None


def watching(state: SequenceState, note: str | None) -> SequenceState:
    return replace(state, phase=Phase.WATCHING, deadline=None, note=note)


def recent(context: SequenceContext, owed: PowerOffRecord) -> bool:
    """Armed recently enough that a running countdown means a power cut interrupted it."""
    if owed.armed_at is None:
        return False
    return time.time() - owed.armed_at < context.timing.interrupted_within_seconds


def close_record_left_counting(context: SequenceContext, kept: PowerOffRecord) -> None:
    ended = replace(kept, outcome=Outcome.ENDED, reason=ENDED_WHILE_AWAY, recorded_at=time.time())
    try:
        save_record(context.record_path, ended)
    except OSError as failure:
        _log.warning("the power-off record could not be written: %s", failure)
