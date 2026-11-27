# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Minute rows grouped into the asked step, as the JSON `GET /history` answers.

Energy used is summed from the counter's increases. A counter that goes down was reset (from the
Panda PWR's own page, or BIQU's app), so the value after the reset is what was used since; it is
never counted as negative use. Average power comes from the counter too (`average_power.py`), except
on a V1 whose energy unit is not confirmed, which keeps the readings' average.
"""

from __future__ import annotations

from itertools import groupby
from typing import Any

from panda_pwr.average_power import (
    CountedInterval,
    counted_intervals,
    counted_watts,
    energy_increase,
    window_around,
)
from panda_pwr.history_query import HistoryQuery, iso_time
from panda_pwr.minute_rollup import MinuteRow, Spread

AVERAGE_FROM_COUNTER = "energy counter"
AVERAGE_FROM_READINGS = "readings"


def history_document(
    rows: list[MinuteRow], query: HistoryQuery, energy_unit_confirmed: bool | None = None
) -> dict[str, Any]:
    used_by_minute = energy_used_by_minute(rows)
    # Only a V1 says False; None (nothing recognized right now) keeps the counter, as the rows kept
    # so far were read while a Panda PWR was recognized.
    intervals = counted_intervals(rows) if energy_unit_confirmed is not False else []
    buckets = [
        bucket_document(query, index, list(bucket), used_by_minute, intervals)
        for index, bucket in groupby(rows, key=lambda row: bucket_index(row, query))
    ]
    readings_average = combined([row.power for row in rows], rows)["avg"] if rows else None
    period_average = counted_watts(intervals, query.first, query.before)
    return {
        "from": iso_time(query.first),
        "to": iso_time(query.before),
        "step_seconds": query.step,
        # False for a V1, whose energy unit is assumed to be kWh and not yet confirmed; None when
        # no firmware is recognized right now.
        "energy_unit_confirmed": energy_unit_confirmed,
        "energy_used_kwh": round(sum(used_by_minute.values()), 6),
        "average_power_from": AVERAGE_FROM_COUNTER if intervals else AVERAGE_FROM_READINGS,
        "average_power_watts": rounded(period_average if intervals else readings_average),
        "rows": buckets,
    }


def rounded(watts: float | None) -> float | None:
    return None if watts is None else round(watts, 4)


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
    query: HistoryQuery,
    index: int,
    rows: list[MinuteRow],
    used_by_minute: dict[int, float],
    intervals: list[CountedInterval],
) -> dict[str, Any]:
    bucket_start = query.first + index * query.step
    last = rows[-1]
    samples = sum(row.samples for row in rows)
    return {
        "time": iso_time(bucket_start),
        "samples": samples,
        "voltage_volts": combined([row.voltage for row in rows], rows),
        "current_amps": combined([row.current for row in rows], rows),
        "power_watts": power_spread(bucket_start, query.step, rows, intervals),
        "energy_kwh": last.energy_kwh,
        "energy_used_kwh": round(sum(used_by_minute[row.minute_start] for row in rows), 6),
        "main_output_on": last.main_output_on,
        "usb_ports": last.usb_ports,
    }


def power_spread(
    bucket_start: int, step: int, rows: list[MinuteRow], intervals: list[CountedInterval]
) -> dict[str, float]:
    """The readings' lowest and highest; the average from the counter when it counted anything in
    the window, else the readings' average (a lone minute, or a V1)."""
    spread = combined([row.power for row in rows], rows)
    watts = counted_watts(intervals, *window_around(bucket_start, step))
    return spread if watts is None else {**spread, "avg": round(watts, 4)}


def combined(spreads: list[Spread], rows: list[MinuteRow]) -> dict[str, float]:
    """Lowest, highest, and the average weighted by how many readings each minute held."""
    samples = sum(row.samples for row in rows) or 1
    weighted = sum(spread.average * row.samples for spread, row in zip(spreads, rows, strict=True))
    return {
        "min": min(spread.lowest for spread in spreads),
        "avg": round(weighted / samples, 4),
        "max": max(spread.highest for spread in spreads),
    }
