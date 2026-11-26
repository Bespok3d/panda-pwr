# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A pretend Panda PWR on loopback: HTTP answers by path and, for a V2, a scripted WebSocket on /ws.

Never a real device (CLAUDE.md). It records every request line and every frame a client sends, so
a test can prove the plugin only read.
"""

from __future__ import annotations

import io
import json
import socketserver
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field

from pretend_frames import (
    CLOSE_OPCODE,
    accept_for,
    client_frames_until_closed,
    server_frame,
)


@dataclass(frozen=True)
class Answer:
    status: str = "200 OK"
    content_type: str = "application/json"
    body: bytes = b"{}"


REDIRECT_HOME = Answer("302 Found", "text/html", b"")
NOT_FOUND = Answer("404 Not Found", "text/plain", b"not found")


@dataclass
class PretendPwr:
    answers: dict[str, Answer] = field(default_factory=dict)
    # Every path not in `answers`; the community firmware answers them all with its web page.
    fallback: Answer = NOT_FOUND
    # Steps for each WebSocket connection to /ws: ("text", str), ("fragmented", str),
    # ("ping", bytes), ("raw", bytes), ("sleep", float), ("close", None). None: /ws is HTTP only.
    websocket_script: list[tuple[str, object]] | None = None
    send_first_step_with_handshake: bool = False
    # A V2's state as its commands change it; when set, each command is answered with the whole
    # `pwr_info`, as the real V2 does (measured 2026-11-26). None: commands go unanswered.
    v2_pwr_info: dict[str, object] | None = None
    # Called for each POST with (path, form body); a stock V1 changes its answers here.
    on_post: Callable[[PretendPwr, str, str], None] | None = None
    request_lines: list[str] = field(default_factory=list)
    posted: list[tuple[str, str]] = field(default_factory=list)
    client_texts: list[str] = field(default_factory=list)
    client_opcodes: list[int] = field(default_factory=list)
    websocket_connections: int = 0
    port: int = 0
    stopping: threading.Event = field(default_factory=threading.Event)


class PretendHandler(socketserver.StreamRequestHandler):
    server: PretendServer

    def handle(self) -> None:
        device = self.server.device
        request_line = self.rfile.readline().decode("latin-1").strip()
        headers = read_headers(self.rfile)
        device.request_lines.append(request_line)
        path = request_line.split(" ")[1] if " " in request_line else ""
        if path == "/ws" and device.websocket_script is not None:
            self.speak_websocket(device, headers["sec-websocket-key"])
            return
        if request_line.startswith("POST "):
            self.take_post(device, path, headers)
        answer = device.answers.get(path, device.fallback)
        self.wfile.write(
            f"HTTP/1.1 {answer.status}\r\nContent-Type: {answer.content_type}\r\n"
            f"Content-Length: {len(answer.body)}\r\nConnection: close\r\n\r\n".encode()
            + answer.body
        )

    def take_post(self, device: PretendPwr, path: str, headers: dict[str, str]) -> None:
        form = self.rfile.read(int(headers.get("content-length", "0"))).decode()
        device.posted.append((path, form))
        if device.on_post is not None:
            device.on_post(device, path, form)

    def answer_command(self, device: PretendPwr, command_text: str) -> None:
        device.client_texts.append(command_text)
        if device.v2_pwr_info is None:
            return
        device.v2_pwr_info.update(json.loads(command_text).get("pwr_info", {}))
        self.wfile.write(server_frame(0x1, json.dumps({"pwr_info": device.v2_pwr_info}).encode()))

    def speak_websocket(self, device: PretendPwr, key: str) -> None:
        device.websocket_connections += 1
        script = list(device.websocket_script or [])
        handshake = (
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept_for(key)}\r\n\r\n"
        ).encode()
        if device.send_first_step_with_handshake and script:
            handshake += frames_for(script.pop(0))
        self.wfile.write(handshake)
        for step in script:
            if step[0] == "sleep":
                time.sleep(float(str(step[1])))
                continue
            self.wfile.write(frames_for(step))
        client_frames_until_closed(
            self.connection,
            device.stopping,
            device.client_opcodes,
            lambda command_text: self.answer_command(device, command_text),
        )


def frames_for(step: tuple[str, object]) -> bytes:
    kind, content = step
    payload = content if isinstance(content, bytes) else str(content).encode()
    half = len(payload) // 2
    frames_by_kind = {
        "text": server_frame(0x1, payload),
        "fragmented": server_frame(0x1, payload[:half], final=False)
        + server_frame(0x0, payload[half:]),
        "ping": server_frame(0x9, payload),
        "close": server_frame(CLOSE_OPCODE, b""),
        "raw": payload,
    }
    return frames_by_kind[kind]


def read_headers(stream: io.BufferedIOBase) -> dict[str, str]:
    headers: dict[str, str] = {}
    while (line := stream.readline().decode("latin-1").strip()) != "":
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    return headers


class PretendServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, device: PretendPwr) -> None:
        super().__init__(("127.0.0.1", 0), PretendHandler)
        self.device = device


@contextmanager
def running(device: PretendPwr) -> Iterator[PretendPwr]:
    server = PretendServer(device)
    device.port = int(server.server_address[1])
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield device
    finally:
        device.stopping.set()
        server.shutdown()
        server.server_close()
