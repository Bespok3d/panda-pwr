# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""How many days of readings to keep (`HISTORY_DAYS`), read afresh on every use like the address.

A value that cannot be used falls back to the default and says so on the page, rather than quietly
keeping something other than what the person is looking at (as Print Scheduler does).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

HISTORY_DAYS_VARIABLE = "HISTORY_DAYS"
DEFAULT_HISTORY_DAYS = 7
LONGEST_HISTORY_DAYS = 366


@dataclass(frozen=True)
class HistoryDays:
    days: int
    problem: str | None = None


def read_history_days(settings_path: Path | None) -> HistoryDays:
    typed = typed_history_days(settings_path)
    if typed is None or typed.strip() == "":
        return HistoryDays(DEFAULT_HISTORY_DAYS)
    try:
        days = int(float(typed))
    except ValueError:
        return unusable_days(typed)
    if not 0 <= days <= LONGEST_HISTORY_DAYS:
        return unusable_days(typed)
    return HistoryDays(days)


def typed_history_days(settings_path: Path | None) -> str | None:
    if settings_path is None:
        return None
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(settings, dict) or settings.get(HISTORY_DAYS_VARIABLE) is None:
        return None
    return str(settings[HISTORY_DAYS_VARIABLE])


def unusable_days(typed: str) -> HistoryDays:
    return HistoryDays(
        DEFAULT_HISTORY_DAYS,
        f"Days of history {typed!r} cannot be used: enter a whole number from 0 to "
        f"{LONGEST_HISTORY_DAYS}. Keeping {DEFAULT_HISTORY_DAYS} days meanwhile.",
    )
