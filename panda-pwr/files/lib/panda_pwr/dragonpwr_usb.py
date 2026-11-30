# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Native USB-only transport with bounded responses and no automatic retry."""

from __future__ import annotations

import http.client
import json
from http import HTTPStatus
from typing import Any

from panda_pwr.device_http import MAXIMUM_ANSWER_BYTES, REQUEST_TIMEOUT_SECONDS, json_object_in
from panda_pwr.native_validation import MAX_TOKEN_LENGTH, printable_nonspace
from panda_pwr.settings import PwrAddress

COMMAND_PATH = "/api/v2/command"


class NativeUsbCommandError(Exception):
    """A fixed, credential-free refusal or uncertain command outcome."""


def valid_control_header(token: str) -> bool:
    return printable_nonspace(token, MAX_TOKEN_LENGTH)


def post_usb1(address: PwrAddress, switched_on: bool, token: str) -> dict[str, Any]:
    """Send exactly one USB1 command. The caller must establish authorization and identity."""
    if not valid_control_header(token) or not isinstance(switched_on, bool):
        raise NativeUsbCommandError("invalid USB command credentials or state")
    connection = http.client.HTTPConnection(
        address.host, address.port, timeout=REQUEST_TIMEOUT_SECONDS
    )
    try:
        connection.request(
            "POST", COMMAND_PATH,
            body=json.dumps({"output": "usb1", "on": switched_on}),
            headers={"Content-Type": "application/json", "X-Dragon-Auth": token},
        )
        response = connection.getresponse()
        body = response.read(MAXIMUM_ANSWER_BYTES + 1)
        status = response.status
    except (OSError, http.client.HTTPException, ValueError):
        raise NativeUsbCommandError("USB command outcome is uncertain") from None
    finally:
        connection.close()
    if status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        raise NativeUsbCommandError("USB command authorization refused")
    if status != HTTPStatus.OK or len(body) > MAXIMUM_ANSWER_BYTES:
        raise NativeUsbCommandError("USB command outcome is uncertain")
    answer = json_object_in(body)
    if answer is None:
        raise NativeUsbCommandError("USB command outcome is uncertain")
    return answer
