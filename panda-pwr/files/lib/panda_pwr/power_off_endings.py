# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every way a power-off ends without a cut, each recorded with its reason (DESIGN.md 5).

Before the countdown is armed, giving up only means staying on. Once it is armed, or may be, it
means cancelling it on the Panda PWR and seeing it stopped in its readings. A cancel that is not
confirmed moves to the cancelling phase, which tries again every tick, whatever else happens, until
the Panda PWR shows the countdown stopped (Daniel's review of 0.2.0). A record that cannot be
written is said on the page; it never stops the sequence.
"""

from __future__ import annotations

import logging
import time
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, cancel_and_confirm
from panda_pwr.power_off_phases import Phase, SequenceContext, SequenceState
from panda_pwr.power_off_record import Outcome, PowerOffRecord, save_record

_log = logging.getLogger("bespok3d.panda_pwr")

CANCELLED_AT_LAST = "The countdown was cancelled after all, so the printer stays on."
STILL_OWED = "The countdown has to be cancelled."


def record(context: SequenceContext, outcome: Outcome, reason: str) -> str:
    """Nothing when it was written, else a sentence to add to the page's note."""
    try:
        save_record(context.record_path, PowerOffRecord(outcome, reason, time.time()))
    except OSError as failure:
        _log.warning("the power-off record could not be written: %s", failure)
        return f" (The record of this could not be written: {failure}.)"
    return ""


def give_up(
    context: SequenceContext, state: SequenceState, reason: str, outcome: Outcome = Outcome.GAVE_UP
) -> SequenceState:
    """Nothing is armed any more: record why, and watch for the next print."""
    unsaved = record(context, outcome, reason)
    return replace(state, phase=Phase.WATCHING, deadline=None, note=reason + unsaved, target=None)


def cancel_countdown(
    context: SequenceContext, state: SequenceState, reason: str,
    outcome: Outcome = Outcome.CANCELLED, deadline: float | None = None,
) -> SequenceState:
    try:
        cancel_and_confirm(
            context.monitor, context.timing.confirm_seconds, state.target, deadline
        )
    except CountdownRefusedError as refusal:
        return still_cancelling(state, reason, refusal)
    return give_up(context, state, reason, outcome)


def still_cancelling(
    state: SequenceState, reason: str, refusal: CountdownRefusedError
) -> SequenceState:
    unconfirmed = (
        f"{reason} Cancelling the countdown is not confirmed yet ({refusal}), so the printer may "
        "switch off. Trying again."
    )
    return replace(state, phase=Phase.CANCELLING, deadline=None, note=unconfirmed)


def keep_cancelling(context: SequenceContext, state: SequenceState) -> SequenceState:
    """One more try, each tick, until the Panda PWR it was armed on shows the countdown stopped."""
    try:
        cancel_and_confirm(context.monitor, context.timing.confirm_seconds, state.target)
    except CountdownRefusedError as refusal:
        _log.info("cancelling the countdown, not confirmed yet: %s", refusal)
        return still_cancelling(state, STILL_OWED, refusal)
    return give_up(context, state, CANCELLED_AT_LAST, Outcome.CANCELLED)
