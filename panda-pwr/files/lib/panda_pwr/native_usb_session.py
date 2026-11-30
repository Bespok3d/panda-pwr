# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Serialize native USB requests and check their controller and boot before and after dispatch."""

from __future__ import annotations

import time
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any

from panda_pwr.device_http import DeviceUnreachableError, get_json_object
from panda_pwr.dragonpwr import (
    DRAGONPWR_INFO_PATH,
    DRAGONPWR_STATE_PATH,
    DragonPwrIdentity,
    dragonpwr_identity_in,
    dragonpwr_reading_from,
)
from panda_pwr.dragonpwr_usb import NativeUsbCommandError, post_usb1
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.freshness import reading_is_current
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.settings import PwrAddress, control_header_for_token


class NativeUsbRefusalError(Exception):
    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.SERVICE_UNAVAILABLE):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class NativeTarget:
    address: PwrAddress
    identity: DragonPwrIdentity
    generation: int


def current_target(monitor: PwrMonitor) -> NativeTarget:
    snapshot = monitor.snapshot()
    firmware = snapshot.firmware
    address = monitor.following_address()
    if firmware is None or firmware.family != FirmwareFamily.COMMUNITY_V1 or address is None:
        raise NativeUsbRefusalError("no current DragonPWR controller")
    identity = firmware.native_identity
    if identity is None or not identity.can_switch_usb():
        raise NativeUsbRefusalError("DragonPWR USB capability or identity is unavailable")
    if (
        snapshot.state != ConnectionState.READING
        or not reading_is_current(snapshot, time.monotonic())
        or monitor.should_stop_following()
    ):
        raise NativeUsbRefusalError("no current DragonPWR state")
    if snapshot.address != address.for_display():
        raise NativeUsbRefusalError("DragonPWR target changed")
    return NativeTarget(address, identity, monitor.follow_generation)


def checked_state(target: NativeTarget) -> dict[str, Any]:
    info = get_json_object(target.address, DRAGONPWR_INFO_PATH)
    identity = None if info is None else dragonpwr_identity_in(info)
    if identity != target.identity:
        raise NativeUsbRefusalError("DragonPWR identity or capability changed")
    state = get_json_object(target.address, DRAGONPWR_STATE_PATH)
    if state is None or not target.identity.matches_state(state):
        raise NativeUsbRefusalError("DragonPWR device or boot changed")
    outputs = state.get("outputs")
    if not isinstance(outputs, dict) or not isinstance(outputs.get("mains"), bool):
        raise NativeUsbRefusalError("DragonPWR V1 output state is unavailable")
    if not isinstance(outputs.get("usb1"), bool):
        raise NativeUsbRefusalError("DragonPWR USB state is unavailable")
    return state


def require_same_target(monitor: PwrMonitor, target: NativeTarget, token: str) -> None:
    if current_target(monitor) != target or monitor.native_control_token(target.address) != token:
        raise NativeUsbRefusalError("DragonPWR target or settings changed")


def confirm_command(
    monitor: PwrMonitor, target: NativeTarget, token: str, switched_on: bool,
) -> bool:
    reply = post_usb1(target.address, switched_on, control_header_for_token(token))
    if not target.identity.matches_state(reply):
        raise NativeUsbRefusalError("DragonPWR command outcome is uncertain")
    confirmed = checked_state(target)
    require_same_target(monitor, target, token)
    outputs = reply.get("outputs")
    reading = dragonpwr_reading_from(confirmed, time.monotonic())
    reply_usb = outputs.get("usb1") if isinstance(outputs, dict) else None
    if not isinstance(reply_usb, bool) or reply_usb != switched_on:
        raise NativeUsbRefusalError("DragonPWR did not confirm the switch")
    confirmed_usb = confirmed["outputs"]["usb1"]
    if reading is None or not isinstance(confirmed_usb, bool) or confirmed_usb != switched_on:
        raise NativeUsbRefusalError("DragonPWR did not confirm the switch")
    monitor.take_reading(reading)
    return switched_on


def switch_native_usb(monitor: PwrMonitor, switched_on: bool) -> bool:
    with monitor.usb_command_lock, monitor.native_usb_lock:
        target = current_target(monitor)
        token = monitor.native_control_token(target.address)
        if token is None:
            raise NativeUsbRefusalError("DragonPWR control token or settings are invalid")
        try:
            checked_state(target)
            require_same_target(monitor, target, token)
        except DeviceUnreachableError:
            raise NativeUsbRefusalError("DragonPWR state is unavailable") from None
        try:
            return confirm_command(monitor, target, token, switched_on)
        except NativeUsbCommandError as failure:
            raise NativeUsbRefusalError(str(failure), HTTPStatus.BAD_GATEWAY) from None
        except (DeviceUnreachableError, NativeUsbRefusalError):
            raise NativeUsbRefusalError(
                "DragonPWR command outcome is uncertain", HTTPStatus.BAD_GATEWAY
            ) from None
