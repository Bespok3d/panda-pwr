# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off's settings (DESIGN.md 7), read afresh on every use like the address.

Off by default. A number that cannot be used falls back to its default and says so on the page,
as the days of history do, rather than quietly doing something other than what the person set.
The daemon writes a toggle as the text `true` or `false`.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from panda_pwr.countdown_commands import LONGEST_DELAY_SECONDS, SHORTEST_DELAY_SECONDS
from panda_pwr.settings import read_settings_document

TURNED_ON_VARIABLE = "POWER_OFF_AFTER_PRINT"
ALSO_AFTER_FAILED_VARIABLE = "POWER_OFF_ALSO_AFTER_FAILED"


@dataclass(frozen=True)
class NumberSetting:
    variable: str
    label: str
    default: int
    lowest: int
    highest: int


GRACE_MINUTES = NumberSetting("POWER_OFF_GRACE_MINUTES", "Minutes before switching off", 5, 0, 60)
COOL_BELOW_C = NumberSetting("POWER_OFF_COOL_BELOW_C", "Cool below", 50, 30, 80)
CUT_DELAY_SECONDS = NumberSetting(
    "POWER_OFF_CUT_DELAY_SECONDS", "Countdown on the Panda PWR", 60,
    SHORTEST_DELAY_SECONDS, LONGEST_DELAY_SECONDS,
)


NUMBER_SETTINGS = (GRACE_MINUTES, COOL_BELOW_C, CUT_DELAY_SECONDS)


@dataclass(frozen=True)
class PowerOffSettings:
    turned_on: bool = False
    also_after_failed: bool = False
    grace_minutes: int = GRACE_MINUTES.default
    cool_below_c: int = COOL_BELOW_C.default
    cut_delay_seconds: int = CUT_DELAY_SECONDS.default
    # Our sentences for each value that could not be used.
    problems: tuple[str, ...] = ()


def read_power_off_settings(settings_path: Path | None) -> PowerOffSettings:
    document = read_settings_document(settings_path) or {}
    numbers = [number_in(document, setting) for setting in NUMBER_SETTINGS]
    problems = tuple(problem for _, problem in numbers if problem is not None)
    (grace, _), (cool_below, _), (cut_delay, _) = numbers
    return PowerOffSettings(
        turned_on=toggle_in(document, TURNED_ON_VARIABLE),
        also_after_failed=toggle_in(document, ALSO_AFTER_FAILED_VARIABLE),
        grace_minutes=grace,
        cool_below_c=cool_below,
        cut_delay_seconds=cut_delay,
        problems=problems,
    )


def toggle_in(document: dict[str, Any], variable: str) -> bool:
    return str(document.get(variable, "")).strip().lower() == "true"


def number_in(document: dict[str, Any], setting: NumberSetting) -> tuple[int, str | None]:
    typed = document.get(setting.variable)
    if typed is None or str(typed).strip() == "":
        return setting.default, None
    value = whole_number(str(typed))
    if value is not None and setting.lowest <= value <= setting.highest:
        return value, None
    return setting.default, (
        f"{setting.label} {str(typed)!r} cannot be used: enter a whole number from "
        f"{setting.lowest} to {setting.highest}. Using {setting.default} meanwhile."
    )


def whole_number(typed: str) -> int | None:
    try:
        return int(float(typed))
    except (ValueError, OverflowError):
        return None
