# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""At service start, with the power-off turned on (DESIGN.md 5, steps 9 and 10).

Both models keep a countdown across a power cut and restore their output ON (measured), so a U1
booting after an outage during a power-off would be cut mid-boot. The first reading decides: a
running countdown is cancelled; if the plugin's own record says it armed one on this same Panda PWR
less than an hour ago, the power-off was interrupted and starts again from the grace period, with a
fresh countdown later. A cancel not confirmed by the end of the wait, or a Panda PWR still not read
while a power-off of ours may be counting, stays owed in the cancelling phase (Daniel's second
review).
A record still counting beside no countdown means the countdown ended while the plugin was away.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, cancel_and_confirm
from panda_pwr.countdown_target import CountdownTarget, followed_target
from panda_pwr.freshness import reading_is_current
from panda_pwr.power_off_endings import give_up
from panda_pwr.power_off_phases import Phase, SequenceContext, SequenceState
from panda_pwr.power_off_record import Outcome, PowerOffRecord, load_record, save_record
from panda_pwr.power_off_settings import PowerOffSettings
from panda_pwr.power_off_steps import start_grace

_log = logging.getLogger("bespok3d.panda_pwr")

NOT_READ_AT_START = (
    "The Panda PWR could not be read at start, so a countdown left running on it could not be "
    "checked."
)
LEFT_RUNNING = "A countdown was running on the Panda PWR at start and was cancelled."
NOT_CANCELLED = (
    "A countdown was running on the Panda PWR at start and cancelling it is not confirmed yet: the "
    "printer may switch off. Trying again."
)
NOT_READ_OWED = (
    "The Panda PWR could not be read at start, and the last power-off may still be counting down: "
    "cancelling it as soon as the Panda PWR answers."
)
RESUMED = "Finishing a power-off a power cut interrupted."
ENDED_WHILE_AWAY = (
    "The countdown armed after the last print had ended when the plugin started again: the Panda "
    "PWR switched the printer off, or it was stopped on the device."
)


def check_at_start(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings
) -> SequenceState:
    snapshot = context.monitor.snapshot()
    waiting = time.monotonic() < (state.deadline or 0.0)
    kept = load_record(context.record_path)
    if snapshot.reading is None or not reading_is_current(snapshot, time.monotonic()):
        return state if waiting else unread_at_start(state, kept)
    countdown = snapshot.reading.countdown
    if countdown is None or not countdown.armed:
        close_record_left_counting(context, kept)
        return watching(state, None)
    return cancel_left_running(context, state, settings, kept, waiting)


def unread_at_start(state: SequenceState, kept: PowerOffRecord | None) -> SequenceState:
    """Past the wait with no reading: a power-off of ours still counting stays owed."""
    if kept is None or kept.outcome != Outcome.COUNTING:
        return watching(state, NOT_READ_AT_START)
    return replace(state, phase=Phase.CANCELLING, deadline=None, note=NOT_READ_OWED,
                   target=kept.target)


def cancel_left_running(
    context: SequenceContext,
    state: SequenceState,
    settings: PowerOffSettings,
    kept: PowerOffRecord | None,
    waiting: bool,
) -> SequenceState:
    found_on = target_if_known(context)
    try:
        cancel_and_confirm(context.monitor, context.timing.confirm_seconds)
    except CountdownRefusedError as refusal:
        not_yet = f"Cancelling a countdown left running: not confirmed yet ({refusal})."
        owed = replace(state, phase=Phase.CANCELLING, deadline=None, note=NOT_CANCELLED,
                       target=found_on)
        return replace(state, note=not_yet) if waiting else owed
    if interrupted(context, kept, found_on):
        return start_grace(state, settings, RESUMED)
    return give_up(context, state, LEFT_RUNNING, Outcome.CANCELLED)


def target_if_known(context: SequenceContext) -> CountdownTarget | None:
    try:
        return followed_target(context.monitor)
    except CountdownRefusedError:
        return None


def watching(state: SequenceState, note: str | None) -> SequenceState:
    return replace(state, phase=Phase.WATCHING, deadline=None, note=note)


def interrupted(
    context: SequenceContext, kept: PowerOffRecord | None, found_on: CountdownTarget | None
) -> bool:
    """The plugin's own power-off, armed recently, on this same Panda PWR."""
    if kept is None or kept.outcome != Outcome.COUNTING or kept.armed_at is None:
        return False
    same_device = kept.target is None or kept.target == found_on
    return same_device and time.time() - kept.armed_at < context.timing.interrupted_within_seconds


def close_record_left_counting(context: SequenceContext, kept: PowerOffRecord | None) -> None:
    if kept is None or kept.outcome != Outcome.COUNTING:
        return
    ended = replace(kept, outcome=Outcome.ENDED, reason=ENDED_WHILE_AWAY, recorded_at=time.time())
    try:
        save_record(context.record_path, ended)
    except OSError as failure:
        _log.warning("the power-off record could not be written: %s", failure)
