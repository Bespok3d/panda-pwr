# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""One GET to the Panda PWR, kept only when the answer is a JSON object.

`http.client` rather than `urllib` on purpose: `urllib` follows redirects, and a stock V1 answers
paths it does not know with a 302 to its dashboard (measured 2026-11-26). A V1 on the community
firmware answers every path it does not know with 200 and its web page. So the status code alone
never decides anything here: only a 200 whose body parses as a JSON object counts. The body is
parsed rather than the Content-Type trusted, because the V1's Content-Type on its JSON answers was
never recorded, and its HTML page can never parse as a JSON object either way.
"""

from __future__ import annotations

import errno
import http.client
import json
import socket
from http import HTTPStatus
from typing import Any

from panda_pwr.settings import PwrAddress

REQUEST_TIMEOUT_SECONDS = 5.0
# The community firmware's catch-all page was 49,558 bytes; nothing we read is a tenth of that.
MAXIMUM_ANSWER_BYTES = 65536


# What a device that lost its power gives once the network forgets it (seen on 2026-11-26 as an
# OSError with no better sentence).
NO_ROUTE_ERRORS = frozenset({errno.EHOSTUNREACH, errno.ENETUNREACH, errno.EHOSTDOWN})


class DeviceUnreachableError(Exception):
    """The Panda PWR did not answer at all. The message is ours, safe to show."""


def get_json_object(
    address: PwrAddress, path: str, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS
) -> dict[str, Any] | None:
    _, document = get_json_response(address, path, timeout_seconds)
    return document


def get_json_response(
    address: PwrAddress, path: str, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS
) -> tuple[int, dict[str, Any] | None]:
    connection = http.client.HTTPConnection(address.host, address.port, timeout=timeout_seconds)
    try:
        connection.request("GET", path, headers={"Accept": "application/json"})
        response = connection.getresponse()
        body = response.read(MAXIMUM_ANSWER_BYTES)
        status = response.status
    except (OSError, http.client.HTTPException) as failure:
        raise DeviceUnreachableError(why_unreachable(address, failure)) from failure
    finally:
        connection.close()
    if status != HTTPStatus.OK:
        return status, None
    return status, json_object_in(body)


def post_form(
    address: PwrAddress, path: str, form: str, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS
) -> int:
    """POST a form to a stock V1 and return the status code: its USB port and its countdown."""
    connection = http.client.HTTPConnection(address.host, address.port, timeout=timeout_seconds)
    try:
        connection.request(
            "POST", path, body=form, headers={"Content-Type": "application/x-www-form-urlencoded"}
        )
        response = connection.getresponse()
        response.read(MAXIMUM_ANSWER_BYTES)
        return int(response.status)
    except (OSError, http.client.HTTPException) as failure:
        raise DeviceUnreachableError(why_unreachable(address, failure)) from failure
    finally:
        connection.close()


def json_object_in(body: bytes) -> dict[str, Any] | None:
    try:
        parsed = json.loads(body)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def why_unreachable(address: PwrAddress, failure: BaseException) -> str:
    """A sentence for the page. Never the device's own words: those could carry anything."""
    where = address.for_display()
    if isinstance(failure, socket.gaierror):
        return name_not_resolved(where)
    return f"{where} {failure_reason(failure)}"


def failure_reason(failure: BaseException) -> str:
    if isinstance(failure, ConnectionRefusedError):
        return "refused the connection. Is that the Panda PWR's address?"
    if isinstance(failure, TimeoutError):
        return f"did not answer within {REQUEST_TIMEOUT_SECONDS:.0f} seconds."
    if isinstance(failure, OSError) and failure.errno in NO_ROUTE_ERRORS:
        return "is not on the network right now (no route to it). Is it switched on?"
    return f"could not be reached ({type(failure).__name__})."


def name_not_resolved(where: str) -> str:
    advice = " Printers often cannot look up .local names: use its IP address."
    return f"The name {where} could not be looked up." + (advice if ".local" in where else "")
