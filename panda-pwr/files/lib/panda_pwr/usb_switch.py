# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading and switching one USB port, for Moonraker's power devices (DESIGN.md 4, milestone 2).

A switch is sent the way the detected firmware takes it, and then waited on: it counts only once a
reading from the Panda PWR shows the port in the new state. Anything else is refused with a
sentence of ours and an HTTP status, so Moonraker marks the device in error rather than guessing.
"""

from __future__ import annotations

import time
from http import HTTPStatus

from panda_pwr.device_http import DeviceUnreachableError, get_json_object, post_form
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.freshness import reading_is_current
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.native_usb_session import NativeUsbRefusalError, switch_native_usb
from panda_pwr.protocols import STOCK_V1_READINGS_PATH, stock_v1_reading_from
from panda_pwr.readings import PowerReading
from panda_pwr.usb_ports import (
    UsbPortName,
    can_switch,
    reading_label,
    stock_v1_usb_form,
    v2_usb_command,
)
from panda_pwr.websocket_connection import WebSocketClosedError

STOCK_V1_SWITCH_PATH = "/set"


class UsbSwitchRefusedError(Exception):
    def __init__(self, sentence: str, http_status: HTTPStatus) -> None:
        super().__init__(sentence)
        self.http_status = http_status


def port_state_in(reading: PowerReading, label: str) -> bool | None:
    return next((port.switched_on for port in reading.usb_ports if port.label == label), None)


def label_on_this_device(monitor: PwrMonitor, port: UsbPortName) -> tuple[FirmwareFamily, str]:
    firmware = monitor.snapshot().firmware
    if firmware is None or not firmware.has_readings():
        raise UsbSwitchRefusedError(
            "no Panda PWR this plugin can switch is connected", HTTPStatus.SERVICE_UNAVAILABLE
        )
    if not can_switch(firmware.family):
        raise UsbSwitchRefusedError(
            "this plugin cannot switch this firmware's USB port yet", HTTPStatus.SERVICE_UNAVAILABLE
        )
    if firmware.family == FirmwareFamily.COMMUNITY_V1:
        identity = firmware.native_identity
        if identity is None or not identity.can_switch_usb():
            raise UsbSwitchRefusedError(
                "DragonPWR USB capability or identity is unavailable",
                HTTPStatus.SERVICE_UNAVAILABLE,
            )
    label = reading_label(firmware.family, port)
    if label is None:
        raise UsbSwitchRefusedError(f"this Panda PWR has no {port.value} port", HTTPStatus.CONFLICT)
    return firmware.family, label


def usb_port_state(monitor: PwrMonitor, port: UsbPortName) -> bool:
    _, label = label_on_this_device(monitor, port)
    snapshot = monitor.snapshot()
    reading = snapshot.reading
    state = None if reading is None else port_state_in(reading, label)
    if state is None or not reading_is_current(snapshot, time.monotonic()):
        raise UsbSwitchRefusedError(
            "no current reading from the Panda PWR", HTTPStatus.SERVICE_UNAVAILABLE
        )
    return state


def switch_usb_port(monitor: PwrMonitor, port: UsbPortName, switched_on: bool) -> bool:
    with monitor.usb_command_lock:
        return dispatch_usb(monitor, port, switched_on)


def dispatch_usb(monitor: PwrMonitor, port: UsbPortName, switched_on: bool) -> bool:
    family, label = label_on_this_device(monitor, port)
    snapshot = monitor.snapshot()
    if (
        snapshot.state != ConnectionState.READING
        or not reading_is_current(snapshot, time.monotonic())
        or monitor.should_stop_following()
    ):
        raise UsbSwitchRefusedError(
            "no current reading from the Panda PWR", HTTPStatus.SERVICE_UNAVAILABLE
        )
    if family == FirmwareFamily.COMMUNITY_V1:
        try:
            return switch_native_usb(monitor, switched_on)
        except NativeUsbRefusalError as refusal:
            raise UsbSwitchRefusedError(str(refusal), refusal.status) from None
    send = {
        FirmwareFamily.V2: send_to_v2,
        FirmwareFamily.STOCK_V1: send_to_stock_v1,
    }.get(family)
    if send is None:
        raise UsbSwitchRefusedError(
            "this firmware has no enabled USB command", HTTPStatus.SERVICE_UNAVAILABLE
        )
    generation = monitor.follow_generation
    address = monitor.following_address()
    sent_at = time.monotonic()
    try:
        send(monitor, port, switched_on)
    except (OSError, DeviceUnreachableError, WebSocketClosedError) as failure:
        raise UsbSwitchRefusedError(
            f"the switch could not be sent: {failure}", HTTPStatus.BAD_GATEWAY
        ) from failure
    confirmed = monitor.store.wait_for_reading(
        lambda reading: reading.received_at >= sent_at
        and port_state_in(reading, label) == switched_on,
        monitor.timing.switch_confirm_seconds,
    )
    current = monitor.snapshot()
    if (
        monitor.follow_generation != generation
        or monitor.following_address() != address
        or current.firmware is None
        or current.firmware.family != family
        or current.state != ConnectionState.READING
        or monitor.should_stop_following()
    ):
        raise UsbSwitchRefusedError(
            "Panda PWR target changed", HTTPStatus.SERVICE_UNAVAILABLE
        )
    if confirmed is None:
        raise UsbSwitchRefusedError(
            "the Panda PWR did not confirm the switch", HTTPStatus.GATEWAY_TIMEOUT
        )
    return switched_on


def send_to_v2(monitor: PwrMonitor, port: UsbPortName, switched_on: bool) -> None:
    connection = monitor.v2_connection()
    if connection is None:
        raise WebSocketClosedError("the Panda PWR is not connected")
    command = v2_usb_command(port, switched_on)
    signer = monitor.v2_signer()
    connection.send_text(command if signer is None else signer.envelope(command))


def send_to_stock_v1(monitor: PwrMonitor, port: UsbPortName, switched_on: bool) -> None:
    """POST the form, then read once at once, so the answer does not wait for the next poll."""
    address = monitor.following_address()
    if address is None:
        raise DeviceUnreachableError("the Panda PWR is not connected")
    status = post_form(address, STOCK_V1_SWITCH_PATH, stock_v1_usb_form(port, switched_on))
    if status != HTTPStatus.OK:
        raise DeviceUnreachableError(f"the Panda PWR answered the switch with {status}")
    ele_data = get_json_object(address, STOCK_V1_READINGS_PATH)
    reading = None if ele_data is None else stock_v1_reading_from(ele_data, time.monotonic())
    if reading is not None:
        monitor.take_reading(reading)
