# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Minute rows grouped into the asked step, as the JSON `GET /history` answers.

Energy used is summed from the counter's increases. A counter that goes down was reset (from the
Panda PWR's own page, or BIQU's app), so the value after the reset is what was used since; it is
never counted as negative use. Average power comes from the counter too (`average_power.py`), except
on a V1 whose energy unit is not confirmed, which keeps the readings' average; average current
follows it.

A quantity the firmware did not measure is null, never 0: a step's spread when none of its minutes
had it, and the energy used when no minute had a counter value (DragonPWR counts no energy yet).
"""

from __future__ import annotations

from itertools import groupby
from typing import Any

from panda_pwr.average_power import (
    CountedInterval,
    counted_averages,
    counted_intervals,
    counted_watts,
    energy_increase,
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
        bucket_document(query, index, list(bucket), used_by_minute, (intervals, rows))
        for index, bucket in groupby(rows, key=lambda row: bucket_index(row, query))
    ]
    readings_power = combined([row.power for row in rows])
    period_average = counted_watts(intervals, query.first, query.before)
    return {
        "from": iso_time(query.first),
        "to": iso_time(query.before),
        "step_seconds": query.step,
        # False for a V1, whose energy unit is assumed to be kWh and not yet confirmed; None when
        # no firmware is recognized right now.
        "energy_unit_confirmed": energy_unit_confirmed,
        "energy_used_kwh": summed(list(used_by_minute.values())),
        # Average power and current both (named average_power_from in 0.0.11).
        "averages_from": AVERAGE_FROM_COUNTER if intervals else AVERAGE_FROM_READINGS,
        "average_power_watts": rounded(
            period_average if intervals else average_of(readings_power)
        ),
        "rows": buckets,
    }


def average_of(spread: dict[str, float] | None) -> float | None:
    return None if spread is None else spread["avg"]


def rounded(watts: float | None) -> float | None:
    return None if watts is None else round(watts, 4)


def summed(energies: list[float | None]) -> float | None:
    counted = [energy for energy in energies if energy is not None]
    return round(sum(counted), 6) if counted else None


def bucket_index(row: MinuteRow, query: HistoryQuery) -> int:
    return (row.minute_start - query.first) // query.step


def energy_used_by_minute(rows: list[MinuteRow]) -> dict[int, float | None]:
    used: dict[int, float | None] = {}
    previous: float | None = None
    for row in rows:
        used[row.minute_start] = None
        if row.energy_kwh is not None:
            used[row.minute_start] = energy_increase(previous, row.energy_kwh)
            previous = row.energy_kwh
    return used


def bucket_document(
    query: HistoryQuery,
    index: int,
    rows: list[MinuteRow],
    used_by_minute: dict[int, float | None],
    counted: tuple[list[CountedInterval], list[MinuteRow]],
) -> dict[str, Any]:
    bucket_start = query.first + index * query.step
    averages = counted_averages(*counted, bucket_start, query.step)
    last = rows[-1]
    energies = [row.energy_kwh for row in rows if row.energy_kwh is not None]
    return {
        "time": iso_time(bucket_start),
        "samples": sum(row.samples for row in rows),
        "voltage_volts": combined([row.voltage for row in rows]),
        "current_amps": with_average(combined([row.current for row in rows]), averages.amps),
        "power_watts": with_average(combined([row.power for row in rows]), averages.watts),
        "energy_kwh": energies[-1] if energies else None,
        "energy_used_kwh": summed([used_by_minute[row.minute_start] for row in rows]),
        "main_output_on": last.main_output_on,
        "usb_ports": last.usb_ports,
    }


def with_average(spread: dict[str, float] | None, counted: float | None) -> dict[str, float] | None:
    """The readings' lowest and highest; the average from the counter when it counted anything in
    the window, else the readings' average (a lone minute, or a V1)."""
    if spread is None or counted is None:
        return spread
    return {**spread, "avg": round(counted, 4)}


def combined(spreads: list[Spread | None]) -> dict[str, float] | None:
    """Lowest, highest, and the average weighted by how many readings each spread holds."""
    present = [spread for spread in spreads if spread is not None]
    samples = sum(spread.samples for spread in present)
    if not present or samples == 0:
        return None
    weighted = sum(spread.average * spread.samples for spread in present)
    return {
        "min": min(spread.lowest for spread in present),
        "avg": round(weighted / samples, 4),
        "max": max(spread.highest for spread in present),
    }
