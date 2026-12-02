# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""At service start, with the power-off turned on (DESIGN.md 5, steps 9 and 10).

Both models keep a countdown across a power cut and restore their output ON (measured), so a U1
booting after an outage during a power-off would be cut mid-boot. The first reading decides: a
running countdown is cancelled; if the plugin's own record says it armed one less than an hour ago,
the power-off was interrupted and starts again from the grace period, with a fresh countdown later.
A record still counting beside no countdown means the countdown ended while the plugin was away.
"""

from __future__ import annotations

import time
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, cancel_and_confirm
from panda_pwr.freshness import reading_is_current
from panda_pwr.power_off_endings import give_up
from panda_pwr.power_off_phases import Phase, SequenceContext, SequenceState
from panda_pwr.power_off_record import Outcome, PowerOffRecord, load_record, save_record
from panda_pwr.power_off_settings import PowerOffSettings
from panda_pwr.power_off_steps import start_grace

NOT_READ_AT_START = (
    "The Panda PWR could not be read at start, so a countdown left running on it could not be "
    "checked."
)
LEFT_RUNNING = "A countdown was running on the Panda PWR at start and was cancelled."
NOT_CANCELLED = (
    "A countdown was running on the Panda PWR at start and cancelling it was not confirmed: the "
    "printer may switch off."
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
    if snapshot.reading is None or not reading_is_current(snapshot, time.monotonic()):
        return state if waiting else watching(state, NOT_READ_AT_START)
    countdown = snapshot.reading.countdown
    kept = load_record(context.record_path)
    if countdown is None or not countdown.armed:
        close_record_left_counting(context, kept)
        return watching(state, None)
    return cancel_left_running(context, state, settings, kept, waiting)


def cancel_left_running(
    context: SequenceContext,
    state: SequenceState,
    settings: PowerOffSettings,
    kept: PowerOffRecord | None,
    waiting: bool,
) -> SequenceState:
    try:
        cancel_and_confirm(context.monitor, context.timing.confirm_seconds)
    except CountdownRefusedError as refusal:
        not_yet = f"Cancelling a countdown left running: not confirmed yet ({refusal})."
        return replace(state, note=not_yet) if waiting else watching(state, NOT_CANCELLED)
    if interrupted(context, kept):
        return start_grace(state, settings, RESUMED)
    return give_up(context, state, LEFT_RUNNING, Outcome.CANCELLED)


def watching(state: SequenceState, note: str | None) -> SequenceState:
    return replace(state, phase=Phase.WATCHING, deadline=None, note=note)


def interrupted(context: SequenceContext, kept: PowerOffRecord | None) -> bool:
    if kept is None or kept.outcome != Outcome.COUNTING or kept.armed_at is None:
        return False
    return time.time() - kept.armed_at < context.timing.interrupted_within_seconds


def close_record_left_counting(context: SequenceContext, kept: PowerOffRecord | None) -> None:
    if kept is None or kept.outcome != Outcome.COUNTING:
        return
    ended = replace(kept, outcome=Outcome.ENDED, reason=ENDED_WHILE_AWAY, recorded_at=time.time())
    save_record(context.record_path, ended)
