# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every way a power-off ends without a cut, each recorded with its reason (DESIGN.md 5).

Before the countdown is armed, giving up only means staying on. Once it is armed, it means
cancelling it on the Panda PWR and seeing it stopped in its readings; a cancel that is not
confirmed keeps the phase, so the next tick tries again, and the page says the printer may still
switch off.
"""

from __future__ import annotations

import time
from dataclasses import replace

from panda_pwr.countdown_control import CountdownRefusedError, cancel_and_confirm
from panda_pwr.power_off_phases import Phase, SequenceContext, SequenceState
from panda_pwr.power_off_record import Outcome, PowerOffRecord, save_record


def record(context: SequenceContext, outcome: Outcome, reason: str) -> None:
    save_record(context.record_path, PowerOffRecord(outcome, reason, time.time()))


def give_up(
    context: SequenceContext, state: SequenceState, reason: str, outcome: Outcome = Outcome.GAVE_UP
) -> SequenceState:
    """Nothing was armed: record why, and watch for the next print."""
    record(context, outcome, reason)
    return replace(state, phase=Phase.WATCHING, deadline=None, note=reason)


def cancel_countdown(
    context: SequenceContext, state: SequenceState, reason: str
) -> SequenceState:
    try:
        cancel_and_confirm(context.monitor, context.timing.confirm_seconds)
    except CountdownRefusedError as refusal:
        unconfirmed = (
            f"{reason} Cancelling the countdown was not confirmed ({refusal}), so the printer "
            "may still switch off. Trying again."
        )
        return replace(state, note=unconfirmed)
    return give_up(context, state, reason, Outcome.CANCELLED)


def stop_after_unconfirmed_arm(context: SequenceContext) -> str:
    """Whatever the Panda PWR did with an arm it did not confirm, stop it. A sentence to add when
    the stop was not confirmed either, else nothing."""
    try:
        cancel_and_confirm(context.monitor, context.timing.confirm_seconds)
    except CountdownRefusedError as refusal:
        return f" Stopping it was not confirmed either ({refusal}): the printer may switch off."
    return ""
