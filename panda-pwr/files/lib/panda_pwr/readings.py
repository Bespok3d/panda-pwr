# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One reading of the Panda PWR's meter and switches, whatever firmware it came from.

The firmware families write the same quantities in different shapes: the V2 as numbers, a stock
V1 as numbers for some keys and strings for others (measured 2026-11-26). Everything is turned
into one shape here, and a value that is missing or not a number means no reading at all, rather
than a zero that looks measured. DragonPWR's native readings (dragonpwr.py) may leave single
quantities out; those stay None, with the reason kept in `missing`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

SWITCH_ON_VALUES = frozenset({"1", "true", "on"})
SWITCH_OFF_VALUES = frozenset({"0", "false", "off"})


@dataclass(frozen=True)
class UsbPort:
    label: str
    switched_on: bool


@dataclass(frozen=True)
class Countdown:
    """The Panda PWR's own countdown to cutting its main output (DESIGN.md 3.1, 3.2 and 5)."""

    # Counting or paused: left alone, it will cut. The V2's `countdown_config` or the V1's
    # `countdown_state` is not 0.
    armed: bool
    counting: bool
    # The V2's `sw_auto_power_off`, the V1's `auto_poweroff`; None when not a switch value.
    cuts_when_done: bool | None
    remaining_seconds: float | None


@dataclass(frozen=True)
class PowerReading:
    # None where the firmware did not measure it (DragonPWR can leave any of them out); never 0.
    voltage_volts: float | None
    current_amps: float | None
    power_watts: float | None
    energy_kwh: float | None
    # The V1's energy key is `ele`, and its unit was not established when this was written.
    energy_unit_confirmed: bool
    main_output_on: bool
    usb_ports: tuple[UsbPort, ...]
    # time.monotonic() when the reading arrived, for its age; never shown as a time of day.
    received_at: float
    # (quantity, why it is missing), in this plugin's own words; empty when nothing is missing.
    missing: tuple[tuple[str, str], ...] = ()
    # None where the firmware reports no countdown this plugin knows (DragonPWR).
    countdown: Countdown | None = None


def number_in(source: Mapping[str, Any], key: str) -> float | None:
    value = source.get(key)
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        return number_from_text(value)
    return None


def number_from_text(text: str) -> float | None:
    try:
        return float(text.strip())
    except ValueError:
        return None


def switch_in(source: Mapping[str, Any], key: str) -> bool | None:
    value = source.get(key)
    if isinstance(value, bool):
        return value
    spelled = str(value).strip().lower()
    if spelled in SWITCH_ON_VALUES:
        return True
    if spelled in SWITCH_OFF_VALUES:
        return False
    return None


@dataclass(frozen=True)
class ReadingKeys:
    """Which key holds which quantity, in one firmware's answer."""

    voltage: str
    current: str
    power: str
    energy: str
    main_output: str
    usb_ports: tuple[tuple[str, str], ...]
    energy_unit_confirmed: bool


def reading_from(
    source: Mapping[str, Any], keys: ReadingKeys, received_at: float
) -> PowerReading | None:
    meter_keys = (keys.voltage, keys.current, keys.power, keys.energy)
    meter = [number_in(source, key) for key in meter_keys]
    main_output = switch_in(source, keys.main_output)
    usb_states = [(label, switch_in(source, key)) for label, key in keys.usb_ports]
    if None in meter or main_output is None:
        return None
    voltage, current, power, energy = (float(value or 0.0) for value in meter)
    return PowerReading(
        voltage_volts=voltage,
        current_amps=current,
        power_watts=power,
        energy_kwh=energy,
        energy_unit_confirmed=keys.energy_unit_confirmed,
        main_output_on=main_output,
        usb_ports=tuple(UsbPort(label, state) for label, state in usb_states if state is not None),
        received_at=received_at,
    )
