# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""WebSocket frames from the pretend device's side: unmasked out, masked in (RFC 6455)."""

from __future__ import annotations

import base64
import hashlib
import socket
import struct
import threading
from collections.abc import Callable

HANDSHAKE_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
CLOSE_OPCODE = 0x8
TEXT_OPCODE = 0x1


def accept_for(key: str) -> str:
    return base64.b64encode(hashlib.sha1((key + HANDSHAKE_GUID).encode()).digest()).decode()


def server_frame(opcode: int, payload: bytes, final: bool = True) -> bytes:
    first_byte = (0x80 if final else 0) | opcode
    if len(payload) < 126:
        return bytes([first_byte, len(payload)]) + payload
    if len(payload) < 65536:
        return bytes([first_byte, 126]) + struct.pack(">H", len(payload)) + payload
    return bytes([first_byte, 127]) + struct.pack(">Q", len(payload)) + payload


def read_exactly(connection: socket.socket, count: int) -> bytes:
    received = b""
    while len(received) < count:
        chunk = connection.recv(count - len(received))
        if not chunk:
            raise ConnectionError("closed")
        received += chunk
    return received


def client_frame(connection: socket.socket) -> tuple[int, bytes]:
    """One client frame: its opcode and unmasked payload. Every client frame must be masked."""
    first_byte, second_byte = read_exactly(connection, 2)
    assert second_byte & 0x80, "a client frame arrived unmasked"
    length = second_byte & 0x7F
    if length == 126:
        length = struct.unpack(">H", read_exactly(connection, 2))[0]
    elif length == 127:
        length = struct.unpack(">Q", read_exactly(connection, 8))[0]
    mask = read_exactly(connection, 4)
    payload = bytes(
        byte ^ mask[position % 4] for position, byte in enumerate(read_exactly(connection, length))
    )
    return int(first_byte & 0x0F), payload


def client_frames_until_closed(
    connection: socket.socket,
    stopping: threading.Event,
    opcodes: list[int],
    on_text: Callable[[str], None],
) -> None:
    """Notes the opcode of everything the client sends, hands each text message to `on_text`, until
    the client closes or the device stops."""
    connection.settimeout(0.05)
    while not stopping.is_set():
        try:
            opcode, payload = client_frame(connection)
        except TimeoutError:
            continue
        except (ConnectionError, OSError):
            break
        opcodes.append(opcode)
        if opcode == TEXT_OPCODE:
            on_text(payload.decode())
        if opcode == CLOSE_OPCODE:
            break
