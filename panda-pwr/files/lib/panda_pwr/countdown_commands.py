# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every countdown command this plugin sends to a Panda PWR, and the only module that builds one.

The countdown is the plugin's single path to the main output going off (DESIGN.md 2 and 5): armed
only by the power-off after a print, at a quiet moment. A test holds that no other shipped file
spells one of these commands.

V2 (measured 2026-11-27): a `countdown_target_s` alone starts the count; `countdown_config` 0 stops
it, and the V2 clears `sw_auto_power_off` itself. A stock V1 (measured by Daniel, 2026-11-27) takes
`POST /set` forms: the count, start and the cut flag in one; then stop and the flag cleared as two
requests, since the stop alone leaves the flag set.
"""

from __future__ import annotations

import json

# The V2's own page never sends less than 60 (DESIGN.md 3.2), and a delay must outlast the U1's
# boot until the service starts (DESIGN.md 5, step 10).
SHORTEST_DELAY_SECONDS = 60
LONGEST_DELAY_SECONDS = 600

STOCK_V1_STOP_FORM = "countdown_ctl=0"
STOCK_V1_CLEAR_CUT_FORM = "auto_poweroff=0"


class DelayOutOfRangeError(ValueError):
    """A delay the settings should never have let through. The message is ours."""


def checked_delay(delay_seconds: int) -> int:
    if not SHORTEST_DELAY_SECONDS <= delay_seconds <= LONGEST_DELAY_SECONDS:
        raise DelayOutOfRangeError(
            f"a countdown of {delay_seconds} s is outside {SHORTEST_DELAY_SECONDS} to "
            f"{LONGEST_DELAY_SECONDS} s"
        )
    return delay_seconds


def v2_arm_command(delay_seconds: int) -> str:
    return json.dumps({"pwr_info": {"countdown_target_s": checked_delay(delay_seconds)}})


def v2_stop_command() -> str:
    return json.dumps({"pwr_info": {"countdown_config": 0}})


def stock_v1_arm_form(delay_seconds: int) -> str:
    return f"countdown_val={checked_delay(delay_seconds)}&countdown_ctl=1&auto_poweroff=1"
