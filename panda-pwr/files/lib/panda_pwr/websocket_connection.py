# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading text messages from an open WebSocket, and sending the odd one.

The only message ever sent is a USB switch command built in `usb_ports.py`; everything else it
sends is a control frame (a pong, a close). Sends are serialized by a lock, because a command comes
from a web request's thread while the reader's thread may be answering a ping.

A frame is taken out of the buffer only once all of it has arrived. That makes a socket timeout
safe at any point: nothing half-read is lost, and the caller can use the timeout as an idle tick
(to notice a stop or a changed setting) and simply ask again.
"""

from __future__ import annotations

import os
import socket
import struct
import threading
from dataclasses import dataclass

CONTINUATION_FRAME = 0x0
TEXT_FRAME = 0x1
CLOSE_FRAME = 0x8
PING_FRAME = 0x9
PONG_FRAME = 0xA
FINAL_FRAGMENT_BIT = 0x80
MASKED_BIT = 0x80
OPCODE_BITS = 0x0F
LENGTH_BITS = 0x7F
BASE_HEADER_BYTES = 2
# A length code of 126 or 127 means the real length follows in 2 or 8 bytes.
EXTENDED_LENGTH_FORMATS = {126: ">H", 127: ">Q"}
MASK_BYTES = 4
LONGEST_CONTROL_PAYLOAD = 125
# A signed command (v2_signed_commands.py) is about 150 bytes, past the one-byte length; nothing
# sent comes near this cap.
LONGEST_COMMAND = 4096
TWO_BYTE_LENGTH = 126
# The V2's first message, its largest, is a few kilobytes; anything near this is not a Panda PWR.
MAXIMUM_MESSAGE_BYTES = 1 << 20


class WebSocketClosedError(Exception):
    """The connection ended or broke the protocol. The message is ours, safe to show."""


@dataclass(frozen=True)
class Frame:
    final: bool
    opcode: int
    payload: bytes


def frame_header_size(buffer: bytes) -> tuple[int, int] | None:
    """(header size, payload size) once the buffer holds the whole header, else None."""
    if len(buffer) < BASE_HEADER_BYTES:
        return None
    length_code = buffer[1] & LENGTH_BITS
    length_format = EXTENDED_LENGTH_FORMATS.get(length_code)
    extra = struct.calcsize(length_format) if length_format else 0
    header_size = BASE_HEADER_BYTES + extra + (MASK_BYTES if buffer[1] & MASKED_BIT else 0)
    if len(buffer) < BASE_HEADER_BYTES + extra:
        return None
    if length_format is None:
        return header_size, length_code
    extended_length = buffer[BASE_HEADER_BYTES : BASE_HEADER_BYTES + extra]
    return header_size, int(struct.unpack(length_format, extended_length)[0])


def unmasked(payload: bytes, mask: bytes) -> bytes:
    return bytes(byte ^ mask[position % MASK_BYTES] for position, byte in enumerate(payload))


def masked_length(size: int) -> bytes:
    """The length field of a masked frame: in the second byte up to 125, else in two more."""
    if size <= LONGEST_CONTROL_PAYLOAD:
        return bytes([MASKED_BIT | size])
    return bytes([MASKED_BIT | TWO_BYTE_LENGTH]) + struct.pack(">H", size)


class WebSocketConnection:
    """One open connection and the bytes received but not yet made into frames."""

    def __init__(self, connection: socket.socket, early_bytes: bytes = b"") -> None:
        self._socket = connection
        self._buffer = bytearray(early_bytes)
        self._sending = threading.Lock()

    def send_text(self, message_text: str) -> None:
        self._send_frame(TEXT_FRAME, message_text.encode("utf-8"))

    def next_text_message(self) -> str:
        """The next whole text message.

        Raises TimeoutError when nothing arrived in time, WebSocketClosedError when it is over.
        """
        fragments = bytearray()
        while True:
            frame = self._next_frame()
            if frame.opcode in (TEXT_FRAME, CONTINUATION_FRAME):
                fragments += frame.payload
            elif frame.opcode == PING_FRAME:
                self._send_control(PONG_FRAME, frame.payload)
            elif frame.opcode == CLOSE_FRAME:
                raise WebSocketClosedError("the Panda PWR closed the connection")
            if len(fragments) > MAXIMUM_MESSAGE_BYTES:
                raise WebSocketClosedError("the Panda PWR sent a message far larger than expected")
            if frame.final and frame.opcode in (TEXT_FRAME, CONTINUATION_FRAME):
                return fragments.decode("utf-8", errors="replace")

    def close(self) -> None:
        try:
            self._send_control(CLOSE_FRAME, b"")
        except OSError:
            pass
        self._socket.close()

    def _next_frame(self) -> Frame:
        while (frame := self._frame_from_buffer()) is None:
            self._receive_more()
        return frame

    def _receive_more(self) -> None:
        chunk = self._socket.recv(65536)
        if not chunk:
            raise WebSocketClosedError("the connection to the Panda PWR was dropped")
        self._buffer += chunk

    def _frame_from_buffer(self) -> Frame | None:
        sizes = frame_header_size(bytes(self._buffer[:14]))
        if sizes is None:
            return None
        header_size, payload_size = sizes
        if payload_size > MAXIMUM_MESSAGE_BYTES:
            raise WebSocketClosedError("the Panda PWR announced a message far larger than expected")
        if len(self._buffer) < header_size + payload_size:
            return None
        first_byte, second_byte = self._buffer[0], self._buffer[1]
        payload = bytes(self._buffer[header_size : header_size + payload_size])
        if second_byte & MASKED_BIT:
            payload = unmasked(payload, bytes(self._buffer[header_size - MASK_BYTES : header_size]))
        del self._buffer[: header_size + payload_size]
        return Frame(bool(first_byte & FINAL_FRAGMENT_BIT), first_byte & OPCODE_BITS, payload)

    def _send_control(self, opcode: int, payload: bytes) -> None:
        self._send_frame(opcode, payload[:LONGEST_CONTROL_PAYLOAD])

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        """A client must mask every frame it sends (RFC 6455 5.3). Commands are short."""
        if len(payload) > LONGEST_COMMAND:
            raise WebSocketClosedError("a message this long is never sent to the Panda PWR")
        mask = os.urandom(MASK_BYTES)
        header = bytes([FINAL_FRAGMENT_BIT | opcode]) + masked_length(len(payload))
        with self._sending:
            self._socket.sendall(header + mask + unmasked(payload, mask))
