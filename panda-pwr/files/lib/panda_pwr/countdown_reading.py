# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Panda PWR's countdown as each model reports it, read like the meter (readings.py).

The V2's `pwr_info` carries `countdown_config` (0 stopped, 1 counting, 2 and 3 paused),
`sw_auto_power_off` and `countdown_current_s` (measured 2026-11-27). A stock V1's
`/update_ele_data` carries `countdown_state` with the same meaning, `auto_poweroff` and `countdown`,
the last two as strings (measured by Daniel, 2026-11-27). Only reading here: the commands are in
countdown_commands.py.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from panda_pwr.readings import Countdown, number_in, switch_in

COUNTING = 1


@dataclass(frozen=True)
class CountdownKeys:
    state: str
    cuts_when_done: str
    remaining: str


V2_COUNTDOWN_KEYS = CountdownKeys("countdown_config", "sw_auto_power_off", "countdown_current_s")
STOCK_V1_COUNTDOWN_KEYS = CountdownKeys("countdown_state", "auto_poweroff", "countdown")


def countdown_in(source: Mapping[str, Any], keys: CountdownKeys) -> Countdown | None:
    state = number_in(source, keys.state)
    if state is None:
        return None
    return Countdown(
        armed=state != 0,
        counting=state == COUNTING,
        cuts_when_done=switch_in(source, keys.cuts_when_done),
        remaining_seconds=number_in(source, keys.remaining),
    )
