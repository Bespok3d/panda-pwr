# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Why a countdown command did not count, and the one deadline a cancel at stop keeps to.

A deadline is a `time.monotonic()` moment, or None for "as long as each step's own limit". Every
wait and request of a cancel takes what is left of it, so a stop with two V1 commands and a slow
network still ends in time (Daniel's second review of 0.2.0).
"""

from __future__ import annotations

import math
import time


class CountdownRefusedError(Exception):
    """The countdown could not be armed or cancelled. The message is ours, safe to show."""


class ArmNotSentError(CountdownRefusedError):
    """Refused under the command lock before a byte of the arm went out: nothing can be armed."""


def seconds_left(deadline: float | None) -> float:
    return math.inf if deadline is None else deadline - time.monotonic()


def within(deadline: float | None, step_limit: float) -> float:
    """The step's own limit, cut to what is left; refused once nothing is."""
    left = seconds_left(deadline)
    if left <= 0:
        raise CountdownRefusedError("there was no time left to finish it")
    return min(step_limit, left)
