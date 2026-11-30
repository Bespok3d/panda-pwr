# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Native command orchestration with synthetic device and settings only."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from fake_devices import (
    DRAGONPWR_V1_CAPABILITIES,
    dragonpwr_info,
    dragonpwr_state,
    pretend_community_v1,
)
from monitor_helpers import SWITCHING_TIMING, monitoring, settings_for, snapshot_when
from panda_pwr.dragonpwr_usb import NativeUsbCommandError
from panda_pwr.page import render_live_fragment
from panda_pwr.settings import PwrAddress, configured_control_token, control_header_for_token
from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import UsbSwitchRefusedError, switch_usb_port, usb_port_state
from pretend_pwr import running

TOKEN = "fixture-control-token"


@pytest.mark.parametrize("token", ["", TOKEN, "web"])
def test_token_policy_and_address_binding(tmp_path: Path, token: str) -> None:
    settings = tmp_path / "user_vars.json"
    settings.write_text(json.dumps({
        "PANDA_PWR_HOST": "192.0.2.10", "DRAGONPWR_CONTROL_TOKEN": token,
    }))
    address = PwrAddress("192.0.2.10")
    assert configured_control_token(settings, address) == token
    assert control_header_for_token(token) == (token or "web")
    assert configured_control_token(settings, PwrAddress("192.0.2.11")) is None


@pytest.mark.parametrize("token", [None, False, " ", "x" * 65])
def test_invalid_setting_does_not_select_web(tmp_path: Path, token: object) -> None:
    settings = tmp_path / "user_vars.json"
    settings.write_text(json.dumps({
        "PANDA_PWR_HOST": "192.0.2.10", "DRAGONPWR_CONTROL_TOKEN": token,
    }))
    assert configured_control_token(settings, PwrAddress("192.0.2.10")) is None


@pytest.mark.parametrize("token", ["", TOKEN])
def test_native_usb_dispatch_and_confirmation(tmp_path: Path, token: str) -> None:
    with running(pretend_community_v1()) as device:
        settings = settings_for(tmp_path, f"127.0.0.1:{device.port}")
        values = json.loads(settings.read_text())
        settings.write_text(json.dumps({**values, "DRAGONPWR_CONTROL_TOKEN": token}))
        with monitoring(settings, SWITCHING_TIMING) as monitor:
            snapshot_when(monitor, lambda seen: seen.reading is not None)
            state = dragonpwr_state(None)
            switched = {**state, "outputs": {"mains": True, "usb1": True}}
            info = dragonpwr_info(DRAGONPWR_V1_CAPABILITIES)
            with patch("panda_pwr.native_usb_session.get_json_object",
                       side_effect=[info, state, info, switched]), patch(
                "panda_pwr.native_usb_session.post_usb1", return_value=switched
            ) as post:
                assert switch_usb_port(monitor, UsbPortName.USB_A, True)
                assert usb_port_state(monitor, UsbPortName.USB_A) is True
                post.assert_called_once_with(
                    PwrAddress("127.0.0.1", device.port), True, token or "web"
                )
    assert device.posted == []


@pytest.mark.parametrize("token", ["", TOKEN])
def test_native_usb_refusals(tmp_path: Path, token: str) -> None:
    with running(pretend_community_v1()) as device:
        settings = settings_for(tmp_path, f"127.0.0.1:{device.port}")
        values = json.loads(settings.read_text())
        settings.write_text(json.dumps({**values, "DRAGONPWR_CONTROL_TOKEN": token}))
        with monitoring(settings, SWITCHING_TIMING) as monitor:
            snapshot_when(monitor, lambda seen: seen.reading is not None)
            state = dragonpwr_state(None)
            switched = {**state, "outputs": {"mains": True, "usb1": True}}
            info = dragonpwr_info(DRAGONPWR_V1_CAPABILITIES)
            with patch("panda_pwr.native_usb_session.post_usb1") as post:
                with pytest.raises(UsbSwitchRefusedError):
                    switch_usb_port(monitor, UsbPortName.USB_C, True)
                post.assert_not_called()
            with patch("panda_pwr.native_usb_session.get_json_object",
                       side_effect=[info, state]), patch(
                "panda_pwr.native_usb_session.post_usb1",
                side_effect=NativeUsbCommandError("USB command authorization refused"),
            ) as post:
                with pytest.raises(UsbSwitchRefusedError, match="authorization refused") as refusal:
                    switch_usb_port(monitor, UsbPortName.USB_A, True)
                assert TOKEN not in str(refusal.value)
                post.assert_called_once()
            with patch("panda_pwr.native_usb_session.get_json_object",
                       side_effect=[info, state, info, {**switched, "boot_id": "new-boot"}]), patch(
                "panda_pwr.native_usb_session.post_usb1", return_value=switched
            ) as post:
                with pytest.raises(UsbSwitchRefusedError, match="outcome is uncertain"):
                    switch_usb_port(monitor, UsbPortName.USB_A, True)
                post.assert_called_once()
    assert device.posted == []


def test_web_warning_does_not_echo_credentials() -> None:
    status = {"summary": "Reading", "state": "reading", "native_web_mode": True}
    assert "No DragonPWR control token" in render_live_fragment(status)
    status["native_web_mode"] = False
    assert "No DragonPWR control token" not in render_live_fragment(status)
    status["native_token_invalid"] = True
    assert "control token setting is invalid" in render_live_fragment(status)
