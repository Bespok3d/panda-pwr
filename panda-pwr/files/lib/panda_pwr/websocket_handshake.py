# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Opening a WebSocket (RFC 6455) to the Panda PWR V2, standard library only.

The V2's `/ws` takes a plain client: no Origin header and no login while its High Security switch
is off (measured 2026-11-26, from the Mac and from the U1). With it on, the handshake carries the
login's session cookie and the V2's own address as its Origin, as its page's would (measured
2026-11-30: the first message and the pushes then come as with it off).

Layer Intervalometer needs a client like this too. With a third user it moves into `lib_bespok3d`
(rule of three); until then each plugin keeps its own (DESIGN.md 10).
"""

from __future__ import annotations

import base64
import hashlib
import os
import socket

from panda_pwr.settings import PwrAddress
from panda_pwr.v2_auth_http import origin_of

# Fixed by RFC 6455: the server proves it speaks WebSocket by hashing our key with this.
HANDSHAKE_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
END_OF_HEADERS = b"\r\n\r\n"
MAXIMUM_HANDSHAKE_BYTES = 8192


class WebSocketRefusedError(Exception):
    """The device did not switch to WebSocket. The message is ours, safe to show."""


def connect_websocket(
    address: PwrAddress, path: str, timeout_seconds: float, login_cookie: str = ""
) -> tuple[socket.socket, bytes]:
    """The open socket and any frame bytes that arrived with the handshake's answer."""
    connection = socket.create_connection((address.host, address.port), timeout=timeout_seconds)
    try:
        key = base64.b64encode(os.urandom(16)).decode("ascii")
        connection.sendall(handshake_request(address, path, key, login_cookie))
        answer, early_frames = read_handshake_answer(connection)
        check_handshake_answer(answer, key)
    except BaseException:
        connection.close()
        raise
    return connection, early_frames


def handshake_request(address: PwrAddress, path: str, key: str, login_cookie: str = "") -> bytes:
    login_lines = ""
    if login_cookie:
        login_lines = f"Origin: {origin_of(address)}\r\nCookie: {login_cookie}\r\n"
    return (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: {address.for_display()}\r\n"
        f"{login_lines}"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    ).encode("ascii")


def read_handshake_answer(connection: socket.socket) -> tuple[bytes, bytes]:
    received = b""
    while END_OF_HEADERS not in received:
        if len(received) > MAXIMUM_HANDSHAKE_BYTES:
            raise WebSocketRefusedError("the Panda PWR's WebSocket answer was too long")
        chunk = connection.recv(1024)
        if not chunk:
            raise WebSocketRefusedError("the Panda PWR closed the connection during the handshake")
        received += chunk
    answer, early_frames = received.split(END_OF_HEADERS, 1)
    return answer, early_frames


def check_handshake_answer(answer: bytes, key: str) -> None:
    lines = answer.decode("latin-1").split("\r\n")
    status_code = lines[0].split(" ")[1:2]
    if status_code != ["101"]:
        raise WebSocketRefusedError("the Panda PWR did not accept a WebSocket connection")
    headers = {
        name.strip().lower(): value.strip()
        for name, _, value in (line.partition(":") for line in lines[1:])
    }
    if headers.get("sec-websocket-accept") != expected_accept(key):
        raise WebSocketRefusedError("the Panda PWR's WebSocket answer did not match the request")


def expected_accept(key: str) -> str:
    # SHA-1 because RFC 6455 says so; it proves a WebSocket answer, it protects nothing.
    digest = hashlib.sha1((key + HANDSHAKE_GUID).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")
