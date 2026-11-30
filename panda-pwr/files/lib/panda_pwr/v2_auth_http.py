# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The two requests of the V2's login, sent the way its own page sends them.

The V2 checks the Origin of a login (`origin_invalid`, read in its firmware), so each request names
the V2's own address as its Origin, as a browser on its page would. Answers are kept only as the
fields the login needs; the challenge's answer and the login's answer carry nothing else of use.
"""

from __future__ import annotations

import http.client
import json
from dataclasses import dataclass
from typing import Any

from panda_pwr.device_http import (
    MAXIMUM_ANSWER_BYTES,
    REQUEST_TIMEOUT_SECONDS,
    DeviceUnreachableError,
    json_object_in,
    why_unreachable,
)
from panda_pwr.settings import DEFAULT_HTTP_PORT, PwrAddress

CHALLENGE_PATH = "/auth/web_challenge"
LOGIN_PATH = "/login"
SESSION_COOKIE_NAME = "PWRSESSION"


@dataclass(frozen=True)
class DeviceAnswer:
    status: int
    document: dict[str, Any]
    # `name=value` of the session cookie the answer set, or "" when it set none.
    session_cookie: str = ""


def origin_of(address: PwrAddress) -> str:
    if address.port == DEFAULT_HTTP_PORT:
        return f"http://{address.host}"
    return f"http://{address.host}:{address.port}"


def ask_v2(address: PwrAddress, path: str, body: dict[str, str] | None = None) -> DeviceAnswer:
    """GET without a body, POST with one. Raises DeviceUnreachableError when nothing answers."""
    headers = {"Accept": "application/json", "Origin": origin_of(address)}
    payload = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(body)
    connection = http.client.HTTPConnection(
        address.host, address.port, timeout=REQUEST_TIMEOUT_SECONDS
    )
    try:
        connection.request("GET" if body is None else "POST", path, body=payload, headers=headers)
        response = connection.getresponse()
        raw = response.read(MAXIMUM_ANSWER_BYTES)
        cookie = session_cookie_in(response.getheader("Set-Cookie", ""))
        status = response.status
    except (OSError, http.client.HTTPException) as failure:
        raise DeviceUnreachableError(why_unreachable(address, failure)) from failure
    finally:
        connection.close()
    return DeviceAnswer(status, json_object_in(raw) or {}, cookie)


def session_cookie_in(set_cookie: str) -> str:
    name_and_value = set_cookie.split(";", 1)[0].strip()
    if not name_and_value.startswith(SESSION_COOKIE_NAME + "="):
        return ""
    return name_and_value
