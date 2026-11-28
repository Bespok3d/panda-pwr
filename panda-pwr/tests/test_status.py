# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The status document: a reading's age, the point where it is called stale for each family, and
the connection's liveness kept apart from it (Daniel, 2026-11-28)."""

from __future__ import annotations

from dataclasses import replace

from panda_pwr.firmware import DetectedFirmware, FirmwareFamily
from panda_pwr.freshness import POLLED_STALE_AFTER_SECONDS, V2_STALE_AFTER_SECONDS
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.readers import ReaderTiming
from panda_pwr.readings import PowerReading, UsbPort
from panda_pwr.status import (
    STALE_WHILE_READING_SUMMARY,
    STATE_SUMMARIES,
    status_document,
)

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
    reading = status_document(SNAPSHOT, now=100.0 + V2_STALE_AFTER_SECONDS + 1)["reading"]
    assert reading["stale"] is True


# An idle V2 pushes only on a change and was quiet for up to 56 s (measured 2026-11-28); 0.0.14
# called its readings stale after 30 s and dropped the connection every few minutes for nothing.
LONGEST_MEASURED_V2_QUIET_SECONDS = 56.0


def test_a_quiet_v2_keeps_its_last_value_current_past_its_longest_measured_silence() -> None:
    quiet_until = 100.0 + LONGEST_MEASURED_V2_QUIET_SECONDS + 5
    reading = status_document(SNAPSHOT, now=quiet_until)["reading"]
    assert reading["stale"] is False
    assert reading["stale_after_seconds"] == V2_STALE_AFTER_SECONDS


def test_a_lost_polled_firmwares_fresh_reading_stays_current_until_30_seconds() -> None:
    # Unchanged from 0.0.14 for a V1: its age already says when the asking stopped.
    lost_v1 = replace(
        SNAPSHOT,
        state=ConnectionState.UNREACHABLE,
        firmware=DetectedFirmware(FirmwareFamily.STOCK_V1, "1.0"),
    )
    assert status_document(lost_v1, now=110.0)["reading"]["current"] is True


def test_a_polled_firmware_still_turns_stale_after_30_seconds() -> None:
    stock_v1 = replace(SNAPSHOT, firmware=DetectedFirmware(FirmwareFamily.STOCK_V1, "1.0"))
    reading = status_document(stock_v1, now=100.0 + POLLED_STALE_AFTER_SECONDS + 1)["reading"]
    assert reading["stale"] is True


def test_liveness_and_freshness_are_reported_apart() -> None:
    lost_with_a_fresh_reading = replace(SNAPSHOT, state=ConnectionState.UNREACHABLE)
    live_with_a_stale_reading = status_document(SNAPSHOT, now=100.0 + V2_STALE_AFTER_SECONDS + 1)
    lost = status_document(lost_with_a_fresh_reading, now=101.0)
    assert (lost["connection_live"], lost["reading"]["stale"]) == (False, False)
    assert lost["reading"]["current"] is False
    assert live_with_a_stale_reading["connection_live"] is True
    assert live_with_a_stale_reading["reading"]["stale"] is True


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


def test_a_stale_reading_is_not_summed_up_as_reading() -> None:
    # Seen on 2026-11-26: the V2 off mains, "Reading the Panda PWR." above 55-second-old readings.
    fresh = status_document(SNAPSHOT, now=110.0)
    stale = status_document(SNAPSHOT, now=100.0 + V2_STALE_AFTER_SECONDS + 1)
    assert fresh["summary"] == STATE_SUMMARIES[ConnectionState.READING]
    assert stale["summary"] == STALE_WHILE_READING_SUMMARY


def test_a_silent_v2_is_given_up_on_by_the_time_its_reading_is_stale() -> None:
    assert ReaderTiming().silence_before_reconnect_seconds <= V2_STALE_AFTER_SECONDS


def test_a_quiet_v2_is_not_given_up_on_within_its_longest_measured_silence() -> None:
    assert ReaderTiming().silence_before_reconnect_seconds > 2 * LONGEST_MEASURED_V2_QUIET_SECONDS
