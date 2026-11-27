# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""`GET /metrics`: the live reading in Prometheus' text format, for Grafana setups that scrape
Prometheus (Mauricio's choice, 2026-11-26). Prometheus keeps its own history.

A reading that is missing or stale is left out entirely, so a graph shows a gap rather than an old
value repeated; `panda_pwr_up` says which. A single quantity the firmware did not measure
(DragonPWR) is left out the same way, never published as a zero (Daniel's advice, 2026-11-27).

The energy counter is a counter: Prometheus' `rate()` and `increase()` already treat a drop as a
reset. It is published as kWh only when the firmware's unit is confirmed, and left out otherwise (a
stock V1's is not; Daniel's check, 2026-11-27).
"""

from __future__ import annotations

from panda_pwr.monitor_state import MonitorSnapshot
from panda_pwr.readings import PowerReading
from panda_pwr.status import STALE_AFTER_SECONDS

METRICS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"

GAUGES = (
    ("panda_pwr_voltage_volts", "Mains voltage at the Panda PWR.", "voltage_volts"),
    ("panda_pwr_current_amps", "Current drawn through the Panda PWR.", "current_amps"),
    ("panda_pwr_power_watts", "Power drawn through the Panda PWR.", "power_watts"),
)


def metric(name: str, kind: str, help_text: str, samples: list[str]) -> str:
    return f"# HELP {name} {help_text}\n# TYPE {name} {kind}\n" + "".join(
        f"{sample}\n" for sample in samples
    )


def metrics_text(snapshot: MonitorSnapshot, now: float) -> str:
    reading = snapshot.reading
    current = reading is not None and now - reading.received_at <= STALE_AFTER_SECONDS
    up = metric("panda_pwr_up", "gauge", "1 while current readings arrive.", [
        f"panda_pwr_up {int(current)}"
    ])
    if reading is None or not current:
        return up
    return up + reading_metrics(reading)


def reading_metrics(reading: PowerReading) -> str:
    gauges = "".join(
        metric(name, "gauge", help_text, [f"{name} {getattr(reading, field)}"])
        for name, help_text, field in GAUGES
        if getattr(reading, field) is not None
    )
    switches = metric(
        "panda_pwr_switch_on", "gauge", "1 when the output or USB port is switched on.",
        [f'panda_pwr_switch_on{{output="printer"}} {int(reading.main_output_on)}'] + [
            f'panda_pwr_switch_on{{output="{port.label}"}} {int(port.switched_on)}'
            for port in reading.usb_ports
        ],
    )
    return gauges + energy_metric(reading) + switches


def energy_metric(reading: PowerReading) -> str:
    if not reading.energy_unit_confirmed or reading.energy_kwh is None:
        return ""
    return metric(
        "panda_pwr_energy_kwh_total", "counter", "The Panda PWR's energy counter, in kWh.",
        [f"panda_pwr_energy_kwh_total {reading.energy_kwh}"],
    )
