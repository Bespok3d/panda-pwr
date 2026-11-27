# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Minute rows grouped into the asked step, as the JSON `GET /history` answers.

Energy used is summed from the counter's increases. A counter that goes down was reset (from the
Panda PWR's own page, or BIQU's app), so the value after the reset is what was used since; it is
never counted as negative use.
"""

from __future__ import annotations

from itertools import groupby
from typing import Any

from panda_pwr.history_query import HistoryQuery, iso_time
from panda_pwr.minute_rollup import MinuteRow, Spread


def energy_increase(previous: float | None, current: float) -> float:
    if previous is None:
        return 0.0
    return current - previous if current >= previous else current


def history_document(
    rows: list[MinuteRow], query: HistoryQuery, energy_unit_confirmed: bool | None = None
) -> dict[str, Any]:
    used_by_minute = energy_used_by_minute(rows)
    buckets = [
        bucket_document(query.first + index * query.step, list(bucket), used_by_minute)
        for index, bucket in groupby(rows, key=lambda row: bucket_index(row, query))
    ]
    return {
        "from": iso_time(query.first),
        "to": iso_time(query.before),
        "step_seconds": query.step,
        # False for a V1, whose energy unit is assumed to be kWh and not yet confirmed; None when
        # no firmware is recognized right now.
        "energy_unit_confirmed": energy_unit_confirmed,
        "energy_used_kwh": round(sum(used_by_minute.values()), 6),
        "rows": buckets,
    }


def bucket_index(row: MinuteRow, query: HistoryQuery) -> int:
    return (row.minute_start - query.first) // query.step


def energy_used_by_minute(rows: list[MinuteRow]) -> dict[int, float]:
    used: dict[int, float] = {}
    previous: float | None = None
    for row in rows:
        used[row.minute_start] = energy_increase(previous, row.energy_kwh)
        previous = row.energy_kwh
    return used


def bucket_document(
    bucket_start: int, rows: list[MinuteRow], used_by_minute: dict[int, float]
) -> dict[str, Any]:
    last = rows[-1]
    samples = sum(row.samples for row in rows)
    return {
        "time": iso_time(bucket_start),
        "samples": samples,
        "voltage_volts": combined([row.voltage for row in rows], rows),
        "current_amps": combined([row.current for row in rows], rows),
        "power_watts": combined([row.power for row in rows], rows),
        "energy_kwh": last.energy_kwh,
        "energy_used_kwh": round(sum(used_by_minute[row.minute_start] for row in rows), 6),
        "main_output_on": last.main_output_on,
        "usb_ports": last.usb_ports,
    }


def combined(spreads: list[Spread], rows: list[MinuteRow]) -> dict[str, float]:
    """Lowest, highest, and the average weighted by how many readings each minute held."""
    samples = sum(row.samples for row in rows) or 1
    weighted = sum(spread.average * row.samples for spread, row in zip(spreads, rows, strict=True))
    return {
        "min": min(spread.lowest for spread in spreads),
        "avg": round(weighted / samples, 4),
        "max": max(spread.highest for spread in spreads),
    }
