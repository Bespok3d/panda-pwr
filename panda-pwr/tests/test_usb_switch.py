# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Switching a USB port end to end against pretend devices: sent the firmware's way, counted only
once the Panda PWR confirms it, refused plainly otherwise."""

from __future__ import annotations

import http.client
import json
import threading
from http import HTTPStatus
from pathlib import Path

import pytest
from fake_devices import pretend_community_v1, pretend_stock_v1, pretend_v2
from monitor_helpers import SWITCHING_TIMING, monitoring, settings_for, snapshot_when
from panda_pwr.monitor import PwrMonitor
from panda_pwr.server import build_server
from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import UsbSwitchRefusedError, switch_usb_port, usb_port_state
from pretend_pwr import running


def reading_present(monitor: PwrMonitor) -> None:
    snapshot_when(monitor, lambda seen: seen.reading is not None)


def test_a_v2_usb_port_is_switched_over_its_websocket_and_confirmed(tmp_path: Path) -> None:
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        assert usb_port_state(monitor, UsbPortName.USB_C) is False
        assert switch_usb_port(monitor, UsbPortName.USB_C, True) is True
        assert usb_port_state(monitor, UsbPortName.USB_C) is True
    assert device.client_texts == ['{"pwr_info": {"sw_usbc": 1}}']


def test_a_v2_that_does_not_confirm_is_refused(tmp_path: Path) -> None:
    device = pretend_v2()
    device.v2_pwr_info = None
    with running(device), monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        with pytest.raises(UsbSwitchRefusedError, match="did not confirm") as refused:
            switch_usb_port(monitor, UsbPortName.USB_A, False)
    assert refused.value.http_status == HTTPStatus.GATEWAY_TIMEOUT


def test_a_stock_v1_usb_port_is_switched_by_form(tmp_path: Path) -> None:
    with running(pretend_stock_v1()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        assert switch_usb_port(monitor, UsbPortName.USB_A, True) is True
    assert device.posted == [("/set", "usb=1")]


def test_a_v1_has_no_usb_c_to_switch(tmp_path: Path) -> None:
    with running(pretend_stock_v1()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        with pytest.raises(UsbSwitchRefusedError) as refused:
            switch_usb_port(monitor, UsbPortName.USB_C, True)
    assert refused.value.http_status == HTTPStatus.CONFLICT
    assert device.posted == []


def test_nothing_is_switched_without_a_firmware_that_can_be(tmp_path: Path) -> None:
    with monitoring(None) as monitor, pytest.raises(UsbSwitchRefusedError) as not_set_up:
        switch_usb_port(monitor, UsbPortName.USB_A, True)
    assert not_set_up.value.http_status == HTTPStatus.SERVICE_UNAVAILABLE
    device = pretend_community_v1(capabilities=["polling", "power_switch"])
    with running(device), monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.reading is not None)
        with pytest.raises(UsbSwitchRefusedError) as not_yet:
            switch_usb_port(monitor, UsbPortName.USB_A, True)
    # A native device without the explicit USB capability must not receive a command.
    assert not_yet.value.http_status == HTTPStatus.SERVICE_UNAVAILABLE
    assert device.posted == []
    assert all(line.startswith("GET ") for line in device.request_lines)


def test_moonraker_s_calls_reach_the_routes(tmp_path: Path) -> None:
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor:
        reading_present(monitor)
        server = build_server("127.0.0.1", 0, monitor)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            port = server.server_address[1]
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            connection.request("POST", "/usb-a/off")
            switched = connection.getresponse()
            assert (switched.status, json.loads(switched.read())) == (
                200, {"port": "usb-a", "state": "off"}
            )
            connection.request("GET", "/usb-a")
            assert json.loads(connection.getresponse().read())["state"] == "off"
        finally:
            server.shutdown()
            server.server_close()
