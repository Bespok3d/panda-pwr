# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The record of the latest power-off, kept in the plugin's data directory across reboots
(DESIGN.md 5, steps 7 and 10): how it ended, why, and when the countdown was armed.

`counting` means the countdown is armed, or about to be (it is written before the arm is sent), and
nothing ended it yet: found at start beside a running countdown on the same Panda PWR, it means a
power cut interrupted the power-off. Times are wall-clock
seconds, the only clock that means anything after a reboot. Written beside itself and renamed into
place, so a cut while writing leaves the old record or the new one, never half of one.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from panda_pwr.countdown_target import CountdownTarget


class Outcome(Enum):
    COUNTING = "counting"
    # The countdown had ended by the next start: the Panda PWR cut, or it was stopped on the device.
    ENDED = "ended"
    CANCELLED = "cancelled"
    GAVE_UP = "gave-up"


@dataclass(frozen=True)
class PowerOffRecord:
    outcome: Outcome
    # Our sentence: what happened, for the page.
    reason: str
    recorded_at: float
    armed_at: float | None = None
    delay_seconds: int | None = None
    # The Panda PWR it was armed on; a power-off is resumed at start only on the same one.
    target: CountdownTarget | None = None


def save_record(path: Path | None, record: PowerOffRecord) -> None:
    if path is None:
        return
    fields = {**asdict(record), "outcome": record.outcome.value}
    path.parent.mkdir(parents=True, exist_ok=True)
    beside = path.with_name(path.name + ".new")
    beside.write_text(json.dumps(fields), encoding="utf-8")
    os.replace(beside, path)


def load_record(path: Path | None) -> PowerOffRecord | None:
    if path is None:
        return None
    try:
        fields = json.loads(path.read_text(encoding="utf-8"))
        return PowerOffRecord(
            outcome=Outcome(fields["outcome"]),
            reason=str(fields["reason"]),
            recorded_at=float(fields["recorded_at"]),
            armed_at=optional_number(fields.get("armed_at")),
            delay_seconds=optional_whole(fields.get("delay_seconds")),
            target=target_in(fields.get("target")),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def optional_number(value: object) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def optional_whole(value: object) -> int | None:
    return int(value) if isinstance(value, int) else None


def target_in(fields: Any) -> CountdownTarget | None:
    if not isinstance(fields, dict):
        return None
    return CountdownTarget(
        str(fields["address"]), str(fields["family"]), str(fields.get("identity", ""))
    )

