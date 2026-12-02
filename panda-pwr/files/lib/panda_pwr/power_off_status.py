# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off after a print as `/status` serves it and the page shows it: where it stands, in
our sentences, how long is left, whether it can be cancelled, and how the last one ended."""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any

from panda_pwr.countdown_control import COUNTDOWN_FAMILIES
from panda_pwr.power_off_phases import (
    ARMED_PHASES,
    CANCELLABLE_PHASES,
    Phase,
    SequenceState,
)
from panda_pwr.power_off_record import load_record
from panda_pwr.power_off_sequence import PowerOffSequence
from panda_pwr.power_off_settings import read_power_off_settings
from panda_pwr.readings import PowerReading

PHASE_SUMMARIES = {
    Phase.OFF: "Switching the printer off after a print is turned off in this plugin's settings.",
    Phase.STARTING: "Checking the Panda PWR for a countdown left running.",
    Phase.WATCHING: "Watching for a print to end, to switch the printer off after it.",
    Phase.GRACE: "Switching the printer off after the print, unless you cancel.",
    Phase.COOLING: "Waiting for the heaters to cool and Klipper to be idle, then switching off.",
    Phase.ARMING: "Arming the Panda PWR's countdown.",
    Phase.COUNTING: "The Panda PWR is counting down and will switch the printer off.",
    Phase.CANCELLING: (
        "Cancelling the countdown, not confirmed yet: the printer may still switch off."
    ),
}
NO_COUNTDOWN = (
    "This Panda PWR's firmware has no countdown this plugin knows, so it cannot switch the "
    "printer off."
)


def power_off_document(sequence: PowerOffSequence) -> dict[str, Any]:
    state = sequence.state()
    settings = read_power_off_settings(sequence.settings_path)
    snapshot = sequence.context.monitor.snapshot()
    firmware = snapshot.firmware
    unavailable = firmware is not None and firmware.family not in COUNTDOWN_FAMILIES
    return {
        "phase": state.phase.value,
        "summary": PHASE_SUMMARIES[state.phase],
        "seconds_left": seconds_left(state, snapshot.reading),
        "cool_below_c": settings.cool_below_c,
        "can_cancel": state.phase in CANCELLABLE_PHASES,
        "armed": state.phase in ARMED_PHASES,
        "note": state.note,
        "problems": list(settings.problems),
        "unavailable": NO_COUNTDOWN if unavailable and settings.turned_on else None,
        "last": last_power_off(sequence),
    }


def seconds_left(state: SequenceState, reading: PowerReading | None) -> float | None:
    if state.phase == Phase.GRACE and state.deadline is not None:
        return max(0.0, round(state.deadline - time.monotonic()))
    countdown = None if reading is None else reading.countdown
    if state.phase in ARMED_PHASES and countdown is not None:
        return countdown.remaining_seconds
    return None


def last_power_off(sequence: PowerOffSequence) -> dict[str, Any] | None:
    kept = load_record(sequence.context.record_path)
    if kept is None:
        return None
    return {
        "outcome": kept.outcome.value,
        "reason": kept.reason,
        "recorded_at": as_utc(kept.recorded_at),
        "armed_at": None if kept.armed_at is None else as_utc(kept.armed_at),
    }


def as_utc(wall_seconds: float) -> str:
    return datetime.fromtimestamp(wall_seconds, UTC).isoformat(timespec="seconds")
