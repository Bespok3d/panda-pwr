# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The monitor's snapshot as the JSON `/status` serves and the page is rendered from.

Built from the snapshot alone, which holds only readings, a firmware name and version, and sentences
of ours: nothing the V2's first message carried besides its readings can reach it.
"""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from panda_pwr.firmware import DetectedFirmware
from panda_pwr.freshness import reading_is_current, stale_after_seconds
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.readings import PowerReading
from panda_pwr.settings import is_web_mode

if TYPE_CHECKING:
    from panda_pwr.monitor import PwrMonitor

STATE_SUMMARIES = {
    ConnectionState.NOT_SET_UP: (
        "No Panda PWR address is set yet. Enter its IP address in this plugin's settings in the "
        "Bespok3d app."
    ),
    ConnectionState.ADDRESS_UNUSABLE: "The Panda PWR address in the settings cannot be used.",
    ConnectionState.CONNECTING: "Connecting to the Panda PWR.",
    ConnectionState.READING: "Reading the Panda PWR.",
    ConnectionState.UNREACHABLE: "The Panda PWR is not reachable. Trying again.",
    ConnectionState.NOT_RECOGNIZED: (
        "The device at that address is not a Panda PWR this plugin knows."
    ),
    ConnectionState.NO_READINGS_FOR_THIS_FIRMWARE: (
        "This firmware was recognized, but this version of the plugin cannot read it yet."
    ),
    # What to do about it is the snapshot's problem sentence (v2_high_security_access.py).
    ConnectionState.LOGIN_REQUIRED: (
        "High Security is on in the Panda PWR, so it shares nothing without a login."
    ),
    ConnectionState.LOGIN_REFUSED: "The Panda PWR did not accept the plugin's login.",
}


# Still connected, nothing new: "Reading the Panda PWR." over a stale reading contradicted itself.
STALE_WHILE_READING_SUMMARY = (
    "The Panda PWR has stopped sending readings. Checking whether it is still there."
)


def status_document(snapshot: MonitorSnapshot, now: float) -> dict[str, Any]:
    reading = reading_document(snapshot.reading, now, stale_after_seconds(snapshot.firmware))
    if reading is not None:
        # Both signals together: fresh, and for a V2 still connected (freshness.py).
        reading["current"] = reading_is_current(snapshot, now)
    return {
        "state": snapshot.state.value,
        # The connection's liveness; the reading's own `stale` is the measurement's freshness.
        "connection_live": snapshot.state == ConnectionState.READING,
        "summary": summary_for(snapshot.state, reading),
        "address": snapshot.address,
        "firmware": firmware_document(snapshot.firmware),
        "reading": reading,
        "problem": snapshot.problem,
    }


def summary_for(state: ConnectionState, reading: dict[str, Any] | None) -> str:
    if state == ConnectionState.READING and reading is not None and reading["stale"]:
        return STALE_WHILE_READING_SUMMARY
    return STATE_SUMMARIES[state]


def firmware_document(firmware: DetectedFirmware | None) -> dict[str, Any] | None:
    if firmware is None:
        return None
    return {
        "family": firmware.family.value,
        "name": firmware.name(),
        "version": firmware.version,
        "has_readings": firmware.has_readings(),
    }


def reading_document(
    reading: PowerReading | None, now: float, stale_after: float
) -> dict[str, Any] | None:
    if reading is None:
        return None
    age_seconds = max(0.0, now - reading.received_at)
    return {
        "voltage_volts": reading.voltage_volts,
        "current_amps": reading.current_amps,
        "power_watts": reading.power_watts,
        "energy_kwh": reading.energy_kwh,
        "energy_unit_confirmed": reading.energy_unit_confirmed,
        # Our sentence for each quantity the firmware did not measure (DragonPWR).
        "missing": dict(reading.missing),
        "main_output_on": reading.main_output_on,
        "usb_ports": [
            {"label": port.label, "switched_on": port.switched_on} for port in reading.usb_ports
        ],
        "age_seconds": round(age_seconds, 1),
        "stale_after_seconds": stale_after,
        "stale": age_seconds > stale_after,
    }


def monitor_status_document(monitor: PwrMonitor) -> dict[str, Any]:
    snapshot = monitor.snapshot()
    status = status_document(snapshot, time.monotonic())
    firmware = snapshot.firmware
    address = monitor.following_address()
    if firmware is not None and firmware.native_identity is not None and address is not None:
        token = monitor.native_control_token(address)
        status["native_web_mode"] = is_web_mode(token)
        status["native_token_invalid"] = token is None
    return status
