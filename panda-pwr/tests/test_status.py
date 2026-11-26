# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The status document: a reading's age, and the point where it is called stale."""

from __future__ import annotations

from panda_pwr.firmware import DetectedFirmware, FirmwareFamily
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.readings import PowerReading, UsbPort
from panda_pwr.status import STALE_AFTER_SECONDS, STATE_SUMMARIES, status_document

READING = PowerReading(
    voltage_volts=231.0,
    current_amps=0.5,
    power_watts=115.0,
    energy_kwh=0.2,
    energy_unit_confirmed=True,
    main_output_on=True,
    usb_ports=(UsbPort("USB-A", False),),
    received_at=100.0,
)
SNAPSHOT = MonitorSnapshot(
    ConnectionState.READING,
    "192.0.2.10",
    DetectedFirmware(FirmwareFamily.V2, "V1.0.0"),
    READING,
)


def test_a_fresh_reading_is_not_stale() -> None:
    reading = status_document(SNAPSHOT, now=110.0)["reading"]
    assert reading["age_seconds"] == 10.0
    assert reading["stale"] is False
    assert reading["usb_ports"] == [{"label": "USB-A", "switched_on": False}]


def test_a_reading_older_than_the_limit_is_stale() -> None:
    reading = status_document(SNAPSHOT, now=100.0 + STALE_AFTER_SECONDS + 1)["reading"]
    assert reading["stale"] is True


def test_every_state_has_a_summary() -> None:
    assert set(STATE_SUMMARIES) == set(ConnectionState)


def test_the_firmware_is_named() -> None:
    firmware = status_document(SNAPSHOT, now=100.0)["firmware"]
    assert firmware == {
        "family": "v2",
        "name": "Panda PWR V2, BIQU firmware",
        "version": "V1.0.0",
        "has_readings": True,
    }
