# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Readings and minute rows for the history tests, and a clock a test moves by hand."""

from __future__ import annotations

from panda_pwr.minute_rollup import MinuteRow, Spread
from panda_pwr.readings import PowerReading, UsbPort

# 2026-11-26 20:00:00 UTC, the start of a minute.
EVENING = 1795723200


def reading(power: float, energy: float = 0.5, voltage: float = 230.0) -> PowerReading:
    return PowerReading(
        voltage_volts=voltage,
        current_amps=round(power / voltage, 4),
        power_watts=power,
        energy_kwh=energy,
        energy_unit_confirmed=True,
        main_output_on=True,
        usb_ports=(UsbPort("USB-A", True), UsbPort("USB-C", False)),
        received_at=0.0,
    )


def minute_row(minute_start: int, power: float, energy: float, samples: int = 6) -> MinuteRow:
    return MinuteRow(
        minute_start=minute_start,
        samples=samples,
        voltage=Spread(229.0, 230.0, 231.0, samples),
        current=Spread(0.1, 0.2, 0.3, samples),
        power=Spread(power - 1, power, power + 1, samples),
        energy_kwh=energy,
        main_output_on=True,
        usb_ports={"USB-A": True},
    )


class HandClock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now
