# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The monitor end to end against pretend devices: the right state for each, live readings for the
families it reads, and the V2's secrets nowhere."""

from __future__ import annotations

import json
import logging
import socket
import time
from pathlib import Path

import pytest
from fake_devices import (
    FAKE_SECRETS,
    as_json,
    pretend_community_v1,
    pretend_stock_v1,
    pretend_v2,
    v2_first_message,
)
from monitor_helpers import monitoring, settings_for, snapshot_when
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.page import render_status_page
from panda_pwr.status import status_document
from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import UsbSwitchRefusedError, switch_usb_port
from pretend_frames import TEXT_OPCODE
from pretend_pwr import running


def test_a_v2_is_read_live_and_its_secrets_go_nowhere(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot = snapshot_when(
            monitor, lambda seen: seen.reading is not None and seen.reading.power_watts == 120.4
        )
    status = status_document(snapshot, time.monotonic())
    assert status["state"] == "reading"
    assert status["firmware"]["family"] == "v2"
    everything_shown = json.dumps(status) + render_status_page("0.0.0", status) + caplog.text
    everything_shown += "".join(path.read_text() for path in tmp_path.iterdir())
    assert [secret for secret in FAKE_SECRETS if secret in everything_shown] == []
    assert TEXT_OPCODE not in device.client_opcodes


def test_a_stock_v1_is_polled_for_readings(tmp_path: Path) -> None:
    with running(pretend_stock_v1()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.reading is not None)
    assert snapshot.firmware is not None
    assert snapshot.firmware.family == FirmwareFamily.STOCK_V1
    assert snapshot.reading is not None and snapshot.reading.power_watts == 59.2
    assert all(line.startswith("GET ") for line in device.request_lines)


def test_dragonpwr_is_read_from_its_own_api_and_its_placeholders_never(tmp_path: Path) -> None:
    # What 0.0.13 could not do: it named DragonPWR and read nothing.
    with running(pretend_community_v1()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
    reading = snapshot.reading
    assert reading is not None
    assert (reading.voltage_volts, reading.current_amps) == (118.0, 0.15)
    assert reading.power_watts is None and reading.energy_kwh is None
    assert not any("/update_ele_data" in line for line in device.request_lines)
    assert all(line.startswith("GET ") for line in device.request_lines)


def test_dragonpwr_on_other_hardware_is_named_and_not_read(tmp_path: Path) -> None:
    with running(pretend_community_v1(capabilities=["polling"])) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot = snapshot_when(
            monitor, lambda seen: seen.state == ConnectionState.NO_READINGS_FOR_THIS_FIRMWARE
        )
    assert snapshot.reading is None
    assert not any("/api/v2/state" in line for line in device.request_lines)


def test_no_address_and_an_unusable_address_each_say_so(tmp_path: Path) -> None:
    with monitoring(None) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.NOT_SET_UP)
    with monitoring(settings_for(tmp_path, "https://192.0.2.10")) as monitor:
        snapshot = snapshot_when(
            monitor, lambda seen: seen.state == ConnectionState.ADDRESS_UNUSABLE
        )
    assert snapshot.problem is not None


def test_nothing_at_the_address_is_unreachable_in_our_words(tmp_path: Path) -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        closed_port = unused.getsockname()[1]
    with monitoring(settings_for(tmp_path, f"127.0.0.1:{closed_port}")) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.UNREACHABLE)
    assert snapshot.problem is not None and "refused the connection" in snapshot.problem


def test_a_silent_v2_is_reconnected_for_a_fresh_reading(tmp_path: Path) -> None:
    with running(pretend_v2([("text", v2_first_message())])) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ):
        deadline = time.monotonic() + 5.0
        while device.websocket_connections < 2 and time.monotonic() < deadline:
            time.sleep(0.05)
    assert device.websocket_connections >= 2


def test_a_changed_address_is_followed_without_a_restart(tmp_path: Path) -> None:
    with running(pretend_stock_v1()) as first, running(pretend_v2()) as second:
        settings = settings_for(tmp_path, f"127.0.0.1:{first.port}")
        with monitoring(settings) as monitor:
            snapshot_when(monitor, lambda seen: seen.reading is not None)
            settings_for(tmp_path, f"127.0.0.1:{second.port}")
            snapshot = snapshot_when(
                monitor,
                lambda seen: seen.firmware is not None
                and seen.firmware.family == FirmwareFamily.V2
                and seen.reading is not None,
            )
    assert snapshot.address == f"127.0.0.1:{second.port}"


@pytest.mark.parametrize("missing", [("device_id",), ("boot_id",), ("device_id", "boot_id")])
def test_native_readings_do_not_require_switch_identity(
    tmp_path: Path, missing: tuple[str, ...]
) -> None:
    device = pretend_community_v1()
    for path in ("/api/v2/info", "/api/v2/state"):
        document = json.loads(device.answers[path].body)
        for field in missing:
            document.pop(field)
        device.answers[path] = as_json(document)
    with running(device), monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        assert snapshot.reading is not None and snapshot.reading.voltage_volts == 118.0
        with pytest.raises(UsbSwitchRefusedError):
            switch_usb_port(monitor, UsbPortName.USB_A, True)
    assert all(line.startswith("GET ") for line in device.request_lines)
