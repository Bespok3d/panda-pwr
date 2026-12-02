# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sending one command to the Panda PWR being followed, the way its firmware takes it.

A V2 takes JSON over the open WebSocket, signed when logged in with High Security on
(v2_signed_commands.py). A stock V1 takes a form on `POST /set`, and is read once at once
afterwards, so the confirmation does not wait for the next poll. The commands themselves are built
elsewhere, from closed tables (usb_ports.py, countdown_commands.py).
"""

from __future__ import annotations

import time
from http import HTTPStatus
from typing import TYPE_CHECKING

from panda_pwr.device_http import (
    REQUEST_TIMEOUT_SECONDS,
    DeviceUnreachableError,
    get_json_object,
    post_form,
)
from panda_pwr.protocols import STOCK_V1_READINGS_PATH, stock_v1_reading_from
from panda_pwr.websocket_connection import WebSocketClosedError

if TYPE_CHECKING:
    from panda_pwr.monitor import PwrMonitor

STOCK_V1_SET_PATH = "/set"
# Every way sending a command can fail; their messages are ours, except OSError's.
SENDING_FAILURES = (OSError, DeviceUnreachableError, WebSocketClosedError)


def send_v2_command(monitor: PwrMonitor, command_text: str) -> None:
    connection = monitor.v2_connection()
    if connection is None:
        raise WebSocketClosedError("the Panda PWR is not connected")
    signer = monitor.v2_signer()
    connection.send_text(command_text if signer is None else signer.envelope(command_text))


def post_to_stock_v1_then_read(
    monitor: PwrMonitor, form: str, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS
) -> None:
    address = monitor.following_address()
    if address is None:
        raise DeviceUnreachableError("the Panda PWR is not connected")
    status = post_form(address, STOCK_V1_SET_PATH, form, timeout_seconds)
    if status != HTTPStatus.OK:
        raise DeviceUnreachableError(f"the Panda PWR answered the command with {status}")
    ele_data = get_json_object(address, STOCK_V1_READINGS_PATH, timeout_seconds)
    reading = None if ele_data is None else stock_v1_reading_from(ele_data, time.monotonic())
    if reading is not None:
        monitor.take_reading(reading)
