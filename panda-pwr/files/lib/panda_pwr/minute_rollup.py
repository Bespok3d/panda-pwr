# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Readings folded into one row a minute (Mauricio's choice, 2026-11-26): the minimum, average and
maximum of voltage, current and power, the energy counter at the minute's end, and the switches."""

from __future__ import annotations

from dataclasses import dataclass, field

from panda_pwr.readings import PowerReading

SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class Spread:
    lowest: float
    average: float
    highest: float


@dataclass(frozen=True)
class MinuteRow:
    # Unix seconds at the start of the minute, UTC.
    minute_start: int
    samples: int
    voltage: Spread
    current: Spread
    power: Spread
    energy_kwh: float
    main_output_on: bool
    usb_ports: dict[str, bool]


@dataclass
class Collected:
    """The values of one quantity seen so far in the minute."""

    values: list[float] = field(default_factory=list)

    def spread(self) -> Spread:
        return Spread(min(self.values), sum(self.values) / len(self.values), max(self.values))


class MinuteRollup:
    """The minute being collected. A class: its readings change until the minute ends."""

    def __init__(self) -> None:
        self._minute_start: int | None = None
        self._voltage = Collected()
        self._current = Collected()
        self._power = Collected()
        self._last: PowerReading | None = None

    def _start_over(self) -> None:
        self._minute_start = None
        self._voltage, self._current, self._power = Collected(), Collected(), Collected()
        self._last = None

    def add(self, reading: PowerReading, unix_seconds: float) -> MinuteRow | None:
        """Takes one reading; returns the last minute's row when this one starts a new minute."""
        minute_start = int(unix_seconds) // SECONDS_PER_MINUTE * SECONDS_PER_MINUTE
        finished = self.finish() if minute_start != self._minute_start else None
        self._minute_start = minute_start
        self._voltage.values.append(reading.voltage_volts)
        self._current.values.append(reading.current_amps)
        self._power.values.append(reading.power_watts)
        self._last = reading
        return finished

    def finish(self) -> MinuteRow | None:
        """The row for the minute collected so far, if any, and a clean start."""
        if self._minute_start is None or self._last is None:
            return None
        row = MinuteRow(
            minute_start=self._minute_start,
            samples=len(self._power.values),
            voltage=self._voltage.spread(),
            current=self._current.spread(),
            power=self._power.spread(),
            energy_kwh=self._last.energy_kwh,
            main_output_on=self._last.main_output_on,
            usb_ports={port.label: port.switched_on for port in self._last.usb_ports},
        )
        self._start_over()
        return row


def combined_spread(
    earlier: Spread, earlier_samples: int, later: Spread, later_samples: int
) -> Spread:
    samples = earlier_samples + later_samples or 1
    average = (earlier.average * earlier_samples + later.average * later_samples) / samples
    return Spread(min(earlier.lowest, later.lowest), average, max(earlier.highest, later.highest))


def combined_minute(earlier: MinuteRow, later: MinuteRow) -> MinuteRow:
    """One minute seen in two parts, as when the service stops and starts again within it: the
    spreads combined, the energy counter and switches as the later part last saw them."""
    return MinuteRow(
        minute_start=later.minute_start,
        samples=earlier.samples + later.samples,
        voltage=combined_spread(earlier.voltage, earlier.samples, later.voltage, later.samples),
        current=combined_spread(earlier.current, earlier.samples, later.current, later.samples),
        power=combined_spread(earlier.power, earlier.samples, later.power, later.samples),
        energy_kwh=later.energy_kwh,
        main_output_on=later.main_output_on,
        usb_ports=later.usb_ports,
    )
