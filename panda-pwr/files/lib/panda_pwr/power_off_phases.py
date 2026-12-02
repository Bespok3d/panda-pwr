# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Where the power-off after a print stands (DESIGN.md 5), as plain data, and what it needs to act.

One phase at a time: off in the settings, checking the Panda PWR at start (steps 9 and 10),
watching for a print to end (step 1), the grace period (2), waiting for the heaters and Klipper to
go quiet (3 and 4), the Panda PWR's countdown running (5 to 7), and a cancel not yet confirmed (8).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from panda_pwr.countdown_target import CountdownTarget
from panda_pwr.monitor import PwrMonitor


class Phase(Enum):
    OFF = "off"
    STARTING = "starting"
    WATCHING = "watching"
    GRACE = "grace"
    COOLING = "cooling"
    # Quiet and flushed: published before the arm is sent, so whatever happens from the first byte
    # on (an error included) is handled as a countdown that may be armed (Daniel's second review).
    ARMING = "arming"
    COUNTING = "counting"
    # A cancel of an armed, or possibly armed, countdown not confirmed yet: retried every tick until
    # the Panda PWR's readings show it stopped, whatever else happens (Daniel's review of 0.2.0).
    CANCELLING = "cancelling"


CANCELLABLE_PHASES = frozenset({Phase.GRACE, Phase.COOLING, Phase.ARMING, Phase.COUNTING})
# Phases in which the Panda PWR may be counting down to a cut.
ARMED_PHASES = frozenset({Phase.ARMING, Phase.COUNTING, Phase.CANCELLING})
# Leaving one of these, the print state seen next is the start of a print's end (step 1).
PRINTING_STATES = frozenset({"printing", "paused"})
FAILED_STATES = frozenset({"cancelled", "error"})
COMPLETE_STATE = "complete"


@dataclass(frozen=True)
class SequenceState:
    phase: Phase
    # The print state seen on the last read, None after a read failed: only an end seen while
    # watching counts (step 1).
    last_print_state: str | None = None
    # time.monotonic() when the grace period ends, the cooling gives up, or the start-up check stops
    # waiting for a reading.
    deadline: float | None = None
    # The last thing that happened, our sentence, for the page.
    note: str | None = None
    # The Panda PWR the countdown is armed on, or about to be; None when nothing is armed.
    target: CountdownTarget | None = None


@dataclass(frozen=True)
class PowerOffTiming:
    tick_seconds: float = 2.0
    cooling_cap_seconds: float = 1800.0
    startup_wait_seconds: float = 90.0
    confirm_seconds: float = 10.0
    # A record still counting and armed this recently, beside a running countdown at start, is a
    # power-off a power cut interrupted (step 10).
    interrupted_within_seconds: float = 3600.0


@dataclass(frozen=True)
class SequenceContext:
    monitor: PwrMonitor
    settings_path: Path | None
    record_path: Path | None
    moonraker_url: str
    timing: PowerOffTiming


def ends_a_print(previous: str | None, current: str, also_after_failed: bool) -> bool:
    if previous not in PRINTING_STATES:
        return False
    return current == COMPLETE_STATE or (also_after_failed and current in FAILED_STATES)
