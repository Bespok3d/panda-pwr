# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the Panda PWR a countdown is owed to says about it, and nothing another one says.

A reading counts as the target's only when it is current, the Panda PWR being followed is the
target (countdown_target.py), and the connection did not change while looking: the monitor drops
its reading and moves to a new follow generation in one step, so a reading taken between two equal
generations came from the Panda PWR that was checked. "Stopped" needs a countdown that reads
stopped; a reading without one is no evidence either way (Daniel's third review of 0.2.0).
"""

from __future__ import annotations

import time
from dataclasses import dataclass

from panda_pwr.countdown_refusal import CountdownRefusedError
from panda_pwr.countdown_target import CountdownTarget, followed_target
from panda_pwr.device_http import REQUEST_TIMEOUT_SECONDS
from panda_pwr.freshness import reading_is_current
from panda_pwr.monitor import PwrMonitor
from panda_pwr.readings import Countdown


@dataclass(frozen=True)
class CountdownSeen:
    # None when the reading carries no countdown.
    countdown: Countdown | None
    # The Panda PWR read is the one the countdown is owed to.
    on_target: bool


def countdown_seen(
    monitor: PwrMonitor, target: CountdownTarget | None,
    timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
) -> CountdownSeen | None:
    """None when nothing current was read, or the connection changed while looking."""
    generation = monitor.follow_generation
    snapshot = monitor.snapshot()
    if snapshot.reading is None or not reading_is_current(snapshot, time.monotonic()):
        return None
    on_target = is_followed(monitor, target, timeout_seconds)
    if monitor.follow_generation != generation:
        return None
    return CountdownSeen(snapshot.reading.countdown, on_target)


def is_followed(
    monitor: PwrMonitor, target: CountdownTarget | None, timeout_seconds: float
) -> bool:
    """`target` None: a record from before targets were kept, owed to whichever is followed."""
    if target is None:
        return True
    try:
        return followed_target(monitor, timeout_seconds) == target
    except CountdownRefusedError:
        return False


def shows_stopped(seen: CountdownSeen | None) -> bool:
    return (
        seen is not None and seen.on_target and seen.countdown is not None
        and not seen.countdown.armed
    )


def shows_running(seen: CountdownSeen | None) -> bool:
    return seen is not None and seen.countdown is not None and seen.countdown.armed


def shows_running_on_target(seen: CountdownSeen | None) -> bool:
    return shows_running(seen) and seen is not None and seen.on_target
