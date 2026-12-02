# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""USB commands must not cross firmware recognition generations."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from unittest.mock import Mock, patch

from command_transition_helpers import (
    CommandPause,
    assert_new_generation,
    configured_monitor,
    native_firmware,
    run_interleaving,
    stock_firmware,
)
from fake_devices import (
    DRAGONPWR_V1_CAPABILITIES,
    STOCK_V1_ELE_DATA,
    dragonpwr_info,
    dragonpwr_state,
)
from panda_pwr import device_commands, usb_switch
from panda_pwr import native_usb_session as session
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.native_usb_session import NativeTarget, switch_native_usb
from panda_pwr.recognition_result import Recognition
from panda_pwr.settings import PwrAddress
from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import switch_usb_port


def test_native_confirmation_cannot_enter_new_generation(tmp_path: Path) -> None:
    monitor = configured_monitor(tmp_path, native_firmware())
    pause = CommandPause()
    state = dragonpwr_state(None)
    switched = {**state, "outputs": {"mains": True, "usb1": True}}
    info = dragonpwr_info(DRAGONPWR_V1_CAPABILITIES)
    original_check = session.require_same_target
    checked_once = False

    def check_then_pause(
        controller: PwrMonitor, target: NativeTarget, token: str
    ) -> None:
        nonlocal checked_once
        original_check(controller, target, token)
        if checked_once:
            pause.hold()
        checked_once = True

    recognition = Recognition(stock_firmware(), Mock())

    with (
        patch.object(
            session, "get_json_object", side_effect=[info, state, info, switched]
        ),
        patch.object(session, "post_usb1", return_value=switched) as post,
        patch.object(session, "require_same_target", side_effect=check_then_pause),
        patch("panda_pwr.monitor.recognize", return_value=recognition),
    ):
        run_interleaving(monitor, lambda: switch_native_usb(monitor, True), pause)

    post.assert_called_once()
    assert_new_generation(monitor, FirmwareFamily.STOCK_V1)


def test_stock_dispatch_cannot_cross_into_native_generation(tmp_path: Path) -> None:
    monitor = configured_monitor(tmp_path, stock_firmware())
    pause = CommandPause()
    generation = monitor.follow_generation
    original_send = usb_switch.send_to_stock_v1
    dispatches: list[tuple[int, FirmwareFamily | None, str, str]] = []

    def paused_send(
        controller: PwrMonitor, port: UsbPortName, switched_on: bool
    ) -> None:
        pause.hold()
        original_send(controller, port, switched_on)

    def record_post(address: PwrAddress, path: str, form: str, timeout_seconds: float) -> int:
        firmware = monitor.snapshot().firmware
        family = None if firmware is None else firmware.family
        dispatches.append((monitor.follow_generation, family, path, form))
        return HTTPStatus.OK

    switched = {**STOCK_V1_ELE_DATA, "usb_state": 1}

    with (
        patch.object(usb_switch, "send_to_stock_v1", side_effect=paused_send),
        patch.object(device_commands, "post_form", side_effect=record_post),
        patch.object(device_commands, "get_json_object", return_value=switched),
        patch(
            "panda_pwr.monitor.recognize",
            return_value=Recognition(native_firmware()),
        ),
        patch.object(monitor._native_follow, "follow", return_value=None),
    ):
        run_interleaving(
            monitor,
            lambda: switch_usb_port(monitor, UsbPortName.USB_A, True),
            pause,
        )

    assert dispatches == [(generation, FirmwareFamily.STOCK_V1, "/set", "usb=1")]
    assert_new_generation(monitor, FirmwareFamily.COMMUNITY_V1)
