# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Readings folded into one row a minute (Mauricio's choice, 2026-11-26): the minimum, average and
maximum of voltage, current and power, the energy counter at the minute's end, and the switches.

A quantity the firmware did not measure (DragonPWR, 0.0.14) is left out of its spread, and each
spread counts its own readings, so a minute where power went missing halfway averages only the
readings that had it (Daniel's advice, 2026-11-27). A quantity with no reading at all is None.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from panda_pwr.readings import PowerReading

SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class Spread:
    lowest: float
    average: float
    highest: float
    # How many readings the spread was taken from.
    samples: int


@dataclass(frozen=True)
class MinuteRow:
    # Unix seconds at the start of the minute, UTC.
    minute_start: int
    # Every reading in the minute, whatever it measured.
    samples: int
    voltage: Spread | None
    current: Spread | None
    power: Spread | None
    energy_kwh: float | None
    main_output_on: bool
    usb_ports: dict[str, bool]


@dataclass
class Collected:
    """The values of one quantity seen so far in the minute."""

    values: list[float] = field(default_factory=list)

    def add(self, value: float | None) -> None:
        if value is not None:
            self.values.append(value)

    def spread(self) -> Spread | None:
        if not self.values:
            return None
        average = sum(self.values) / len(self.values)
        return Spread(min(self.values), average, max(self.values), len(self.values))


class MinuteRollup:
    """The minute being collected. A class: its readings change until the minute ends."""

    def __init__(self) -> None:
        self._start_over()

    def _start_over(self) -> None:
        self._minute_start: int | None = None
        self._samples = 0
        self._voltage, self._current, self._power = Collected(), Collected(), Collected()
        self._energy_kwh: float | None = None
        self._last: PowerReading | None = None

    def add(self, reading: PowerReading, unix_seconds: float) -> MinuteRow | None:
        """Takes one reading; returns the last minute's row when this one starts a new minute."""
        minute_start = int(unix_seconds) // SECONDS_PER_MINUTE * SECONDS_PER_MINUTE
        finished = self.finish() if minute_start != self._minute_start else None
        self._minute_start = minute_start
        self._samples += 1
        self._voltage.add(reading.voltage_volts)
        self._current.add(reading.current_amps)
        self._power.add(reading.power_watts)
        if reading.energy_kwh is not None:
            self._energy_kwh = reading.energy_kwh
        self._last = reading
        return finished

    def finish(self) -> MinuteRow | None:
        """The row for the minute collected so far, if any, and a clean start."""
        if self._minute_start is None or self._last is None:
            return None
        row = MinuteRow(
            minute_start=self._minute_start,
            samples=self._samples,
            voltage=self._voltage.spread(),
            current=self._current.spread(),
            power=self._power.spread(),
            energy_kwh=self._energy_kwh,
            main_output_on=self._last.main_output_on,
            usb_ports={port.label: port.switched_on for port in self._last.usb_ports},
        )
        self._start_over()
        return row


def combined_spread(earlier: Spread | None, later: Spread | None) -> Spread | None:
    if earlier is None or later is None:
        return later or earlier
    samples = earlier.samples + later.samples
    average = (earlier.average * earlier.samples + later.average * later.samples) / (samples or 1)
    lowest, highest = min(earlier.lowest, later.lowest), max(earlier.highest, later.highest)
    return Spread(lowest, average, highest, samples)


def combined_minute(earlier: MinuteRow, later: MinuteRow) -> MinuteRow:
    """One minute seen in two parts, as when the service stops and starts again within it: the
    spreads combined, the energy counter and switches as the later part last saw them."""
    return MinuteRow(
        minute_start=later.minute_start,
        samples=earlier.samples + later.samples,
        voltage=combined_spread(earlier.voltage, later.voltage),
        current=combined_spread(earlier.current, later.current),
        power=combined_spread(earlier.power, later.power),
        energy_kwh=later.energy_kwh if later.energy_kwh is not None else earlier.energy_kwh,
        main_output_on=later.main_output_on,
        usb_ports=later.usb_ports,
    )
