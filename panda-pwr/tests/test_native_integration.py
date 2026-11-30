# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Native transport and upstream recognition together, using loopback devices only."""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from pathlib import Path

import pytest
from fake_devices import as_json, pretend_community_v1, pretend_stock_v1
from monitor_helpers import SWITCHING_TIMING, monitoring, settings_for, snapshot_when
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.page import render_status_page
from panda_pwr.status import monitor_status_document
from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import UsbSwitchRefusedError, switch_usb_port
from pretend_pwr import Answer, PretendPwr, running

FAST_NATIVE = replace(SWITCHING_TIMING, dragonpwr_poll_seconds=0.02)
TOKEN = "fixture-native-token"


def native_commands(outcome: str = "accepted") -> PretendPwr:
    device = pretend_community_v1()

    def answer_command(
        controller: PretendPwr, method: str, path: str, headers: dict[str, str], body: bytes
    ) -> Answer | None:
        if method != "POST":
            return None
        assert path == "/api/v2/command"
        command = json.loads(body)
        assert set(command) == {"output", "on"} and command["output"] == "usb1"
        assert type(command["on"]) is bool
        assert headers["content-type"] == "application/json"
        if outcome == "refused":
            return Answer("403 Forbidden")
        state = json.loads(controller.answers["/api/v2/state"].body)
        if outcome != "unconfirmed":
            state["outputs"]["usb1"] = command["on"]
            controller.answers["/api/v2/state"] = as_json(state)
        if outcome == "other-boot":
            state["boot_id"] = "fixture-other-boot"
        return as_json(state)

    device.on_request = answer_command
    return device


@pytest.mark.parametrize("token", ["", "web", TOKEN])
def test_native_transport_confirms_once_and_preserves_status_privacy(
    tmp_path: Path, token: str
) -> None:
    with running(native_commands()) as device:
        settings = settings_for(tmp_path, f"127.0.0.1:{device.port}")
        document = json.loads(settings.read_text())
        settings.write_text(json.dumps({**document, "DRAGONPWR_CONTROL_TOKEN": token}))
        with monitoring(settings, FAST_NATIVE) as monitor:
            snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
            for switched_on in (True, False):
                assert switch_usb_port(monitor, UsbPortName.USB_A, switched_on) is switched_on
                reading = monitor.snapshot().reading
                assert reading is not None and reading.usb_ports[0].switched_on is switched_on
            with pytest.raises(UsbSwitchRefusedError) as refusal:
                switch_usb_port(monitor, UsbPortName.USB_C, True)
            assert refusal.value.http_status == 409
            status = monitor_status_document(monitor)
            assert status["native_web_mode"] is (token in ("", "web"))
            assert TOKEN not in json.dumps(status) + render_status_page("0.0.20", status)
    assert len(device.posted) == 2
    assert [json.loads(body)["on"] for _, body in device.posted] == [True, False]
    command_headers = [header for header in device.request_headers if "x-dragon-auth" in header]
    assert [header["x-dragon-auth"] for header in command_headers] == [token or "web"] * 2


@pytest.mark.parametrize("outcome", ["refused", "other-boot", "unconfirmed"])
def test_native_failure_is_not_replayed_or_sent_through_stock_transport(
    tmp_path: Path, outcome: str
) -> None:
    with running(native_commands(outcome)) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), FAST_NATIVE
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        with pytest.raises(UsbSwitchRefusedError) as refusal:
            switch_usb_port(monitor, UsbPortName.USB_A, True)
        assert refusal.value.http_status == 502
    assert len(device.posted) == 1 and device.posted[0][0] == "/api/v2/command"


def assert_native_boot_rediscovery(monitor: PwrMonitor, device: PretendPwr) -> None:
    generation = monitor.follow_generation
    with monitor.native_usb_lock:
        for path in ("/api/v2/info", "/api/v2/state"):
            document = json.loads(device.answers[path].body)
            document["boot_id"] = "fixture-rebooted"
            device.answers[path] = as_json(document)
    snapshot_when(monitor, lambda seen: monitor.follow_generation > generation
                  and seen.state == ConnectionState.READING
                  and seen.firmware is not None
                  and seen.firmware.native_identity is not None
                  and seen.firmware.native_identity.boot_id == "fixture-rebooted")


def test_native_lock_and_boot_rediscovery(tmp_path: Path) -> None:
    state_requested = threading.Event()
    controller = pretend_community_v1()

    def observe_request(
        device: PretendPwr, method: str, path: str, headers: dict[str, str], body: bytes
    ) -> None:
        if path == "/api/v2/state":
            state_requested.set()

    controller.on_request = observe_request
    with running(controller) as device:
        monitor = PwrMonitor(settings_for(tmp_path, f"127.0.0.1:{device.port}"), FAST_NATIVE)
        monitor.native_usb_lock.acquire()
        loop = threading.Thread(target=monitor.run, daemon=True)
        loop.start()
        try:
            try:
                snapshot_when(monitor, lambda seen: seen.firmware is not None)
                assert not state_requested.wait(0.1)
            finally:
                monitor.native_usb_lock.release()
            snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
            assert_native_boot_rediscovery(monitor, device)
        finally:
            monitor.stop()
            loop.join(timeout=5)
    assert sum("/device-info" in request for request in device.request_lines) == 1


def test_native_to_stock_replacement_without_restart(tmp_path: Path) -> None:
    replacement = pretend_stock_v1()
    with running(pretend_community_v1()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), FAST_NATIVE
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        generation = monitor.follow_generation
        with monitor.native_usb_lock:
            device.answers = replacement.answers
            device.fallback = replacement.fallback
            device.on_post = replacement.on_post
        snapshot = snapshot_when(
            monitor,
            lambda seen: seen.firmware is not None
            and seen.firmware.family == FirmwareFamily.STOCK_V1
            and seen.state == ConnectionState.READING
            and seen.reading is not None
            and seen.reading.power_watts == 59.2,
        )
        assert monitor.follow_generation > generation
        assert snapshot.reading is not None
        assert not device.posted
        assert switch_usb_port(monitor, UsbPortName.USB_A, True)
    assert device.posted == [("/set", "usb=1")]


def test_stock_command_requires_its_own_reading(tmp_path: Path) -> None:
    from panda_pwr.firmware import DetectedFirmware
    from panda_pwr.monitor_state import MonitorSnapshot

    with running(pretend_stock_v1()) as device:
        settings = settings_for(tmp_path, f"127.0.0.1:{device.port}")
        monitor = PwrMonitor(settings, FAST_NATIVE)
        monitor.store.replace(
            MonitorSnapshot(
                ConnectionState.CONNECTING,
                f"127.0.0.1:{device.port}",
                DetectedFirmware(FirmwareFamily.STOCK_V1),
            )
        )
        with pytest.raises(UsbSwitchRefusedError) as refusal:
            switch_usb_port(monitor, UsbPortName.USB_A, True)
        assert refusal.value.http_status == 503
    assert not device.posted
