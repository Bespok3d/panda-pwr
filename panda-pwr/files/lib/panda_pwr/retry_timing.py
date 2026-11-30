# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""How long the monitor waits before following the Panda PWR again."""

from __future__ import annotations

# A minute's cap kept a Panda PWR back on the network unread for 55 s (Daniel's check, 2026-11-27).
LONGEST_RETRY_WAIT_SECONDS = 15.0
SETTING_RECHECK_SECONDS = 5.0

# After a run that brought readings (a silent spell, a changed address), go again almost at once.
QUICK_RETRY_SECONDS = 0.5


def wait_before_following_again(failures_in_a_row: int) -> float:
    """0.5 s after a run with readings, then 2, 4 and 8 s, then every 15 s."""
    if failures_in_a_row == 0:
        return QUICK_RETRY_SECONDS
    return min(LONGEST_RETRY_WAIT_SECONDS, float(2 ** min(failures_in_a_row, 6)))
