# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Average power from the Panda PWR's own energy counter: the energy it counted over a span, divided
by the span's length.

Why not the average of the readings: on a P1S printing a Benchy (2026-11-27, Mauricio's V2) the
readings' average said 72 W where the counter said 100 W, 29% low, while the bed heater pulsed; on a
steady load the two agree. The counter is the device's own integration, so it is the one trusted.

The counter moves in steps (0.000215 kWh on the V2, 12.9 W over one minute), so a step shorter than
15 minutes takes its average over the 15 minutes around it (Mauricio's choice, 2026-11-27). A minute
that follows a gap is left out: its increase covers the gap, not the minute. A V1 keeps the
readings' average while its energy unit is not confirmed.

Average current has the same bias (it is read at the same moments as the power) but no counter of
its own. It is the counter's average power times the readings' amps per watt over the same window:
I = P / (V x power factor), with V x power factor taken from the readings. That assumes whatever
skews the readings skews current and power alike, as both are read at the same moments; not measured
(Mauricio asked for current fixed too, 2026-11-27).
"""

from __future__ import annotations

from dataclasses import dataclass

from panda_pwr.minute_rollup import MinuteRow

SHORTEST_WINDOW_SECONDS = 900
LONGEST_COUNTED_INTERVAL_SECONDS = 120
JOULES_PER_KWH = 3_600_000


@dataclass(frozen=True)
class CountedInterval:
    """What the counter rose by from the minute before up to the end of this minute."""

    minute_start: int
    seconds: int
    energy_kwh: float


def energy_increase(previous: float | None, current: float) -> float:
    """A counter that goes down was reset: its new value is what was used since. Never negative."""
    if previous is None:
        return 0.0
    return current - previous if current >= previous else current


def counted_intervals(rows: list[MinuteRow]) -> list[CountedInterval]:
    """Pairs of minutes both with a counter value (DragonPWR has none yet) and close together."""
    counted = [row for row in rows if row.energy_kwh is not None]
    return [
        CountedInterval(
            later.minute_start,
            later.minute_start - earlier.minute_start,
            energy_increase(earlier.energy_kwh, later.energy_kwh),
        )
        for earlier, later in zip(counted, counted[1:], strict=False)
        if later.energy_kwh is not None
        and later.minute_start - earlier.minute_start <= LONGEST_COUNTED_INTERVAL_SECONDS
    ]


def counted_watts(intervals: list[CountedInterval], first: int, before: int) -> float | None:
    inside = [interval for interval in intervals if first <= interval.minute_start < before]
    seconds = sum(interval.seconds for interval in inside)
    if seconds == 0:
        return None
    return sum(interval.energy_kwh for interval in inside) * JOULES_PER_KWH / seconds


def window_around(step_start: int, step: int) -> tuple[int, int]:
    """The step itself, or the 15 minutes centred on it when the step is shorter."""
    if step >= SHORTEST_WINDOW_SECONDS:
        return step_start, step_start + step
    centre = step_start + step // 2
    half = SHORTEST_WINDOW_SECONDS // 2
    return centre - half, centre + half


@dataclass(frozen=True)
class CountedAverages:
    """A step's average power and current from the counter, or None where it counted nothing."""

    watts: float | None
    amps: float | None


def readings_amps_per_watt(rows: list[MinuteRow], first: int, before: int) -> float | None:
    """Each minute weighs the same, so a busy minute's many readings do not outvote a quiet one."""
    inside = [
        (row.power.average, row.current.average)
        for row in rows
        if first <= row.minute_start < before and row.power is not None and row.current is not None
    ]
    watts = sum(power for power, _ in inside)
    if watts <= 0:
        return None
    return sum(current for _, current in inside) / watts


def counted_averages(
    intervals: list[CountedInterval], rows: list[MinuteRow], step_start: int, step: int
) -> CountedAverages:
    first, before = window_around(step_start, step)
    watts = counted_watts(intervals, first, before)
    amps_per_watt = readings_amps_per_watt(rows, first, before)
    if watts is None or amps_per_watt is None:
        return CountedAverages(watts, None)
    return CountedAverages(watts, watts * amps_per_watt)
