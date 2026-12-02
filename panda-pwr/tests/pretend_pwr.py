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
    # Extra header lines, each ending in CRLF (a login's Set-Cookie).
    headers: str = ""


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
    # Applies one command's partial `pwr_info` to `v2_pwr_info`, as the V2 does (its countdown,
    # fake_devices.py). None: the change is copied in as it is.
    apply_command: Callable[[dict[str, object], dict[str, object]], None] | None = None
    # False: a V2 command is applied but its answer never sent, as when the answer is lost.
    answers_commands: bool = True
    # Called for each POST with (path, form body); a stock V1 changes its answers here.
    on_post: Callable[[PretendPwr, str, str], None] | None = None
    # Called for every request with (method, path, headers, body); an answer replaces the usual one.
    # A V2 with High Security on answers its login here (pretend_v2_login.py).
    on_request: Callable[[PretendPwr, str, str, dict[str, str], bytes], Answer | None] | None = None
    # When set, /ws speaks only to a handshake carrying this cookie; any other is upgraded and
    # closed, as a V2 with High Security on does (measured 2026-11-30).
    websocket_cookie: str | None = None
    request_headers: list[dict[str, str]] = field(default_factory=list)
    # When set, each command is passed through it first; None back means the V2 ignores it (a V2
    # logged in with High Security on takes only signed commands, pretend_v2_login.py).
    unwrap_command: Callable[[str], str | None] | None = None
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
        device.request_headers.append(headers)
        method, _, rest = request_line.partition(" ")
        path = rest.split(" ")[0]
        if path == "/ws" and device.websocket_script is not None:
            self.open_websocket(device, headers)
            return
        body = self.rfile.read(int(headers.get("content-length", "0"))) if method == "POST" else b""
        if method == "POST":
            self.take_post(device, path, body.decode())
        hooked = None
        if device.on_request is not None:
            hooked = device.on_request(device, method, path, headers, body)
        answer = hooked or device.answers.get(path, device.fallback)
        self.wfile.write(
            f"HTTP/1.1 {answer.status}\r\nContent-Type: {answer.content_type}\r\n{answer.headers}"
            f"Content-Length: {len(answer.body)}\r\nConnection: close\r\n\r\n".encode()
            + answer.body
        )

    def open_websocket(self, device: PretendPwr, headers: dict[str, str]) -> None:
        if device.websocket_cookie is None or headers.get("cookie") == device.websocket_cookie:
            self.speak_websocket(device, headers["sec-websocket-key"])
            return
        self.wfile.write(
            "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept_for(headers['sec-websocket-key'])}\r\n\r\n".encode()
            + frames_for(("close", None))
        )

    def take_post(self, device: PretendPwr, path: str, form: str) -> None:
        device.posted.append((path, form))
        if device.on_post is not None:
            device.on_post(device, path, form)

    def answer_command(self, device: PretendPwr, command_text: str) -> None:
        device.client_texts.append(command_text)
        if device.unwrap_command is not None:
            unwrapped = device.unwrap_command(command_text)
            if unwrapped is None:
                return
            command_text = unwrapped
        if device.v2_pwr_info is None:
            return
        change = json.loads(command_text).get("pwr_info", {})
        if device.apply_command is None:
            device.v2_pwr_info.update(change)
        else:
            device.apply_command(device.v2_pwr_info, change)
        if not device.answers_commands:
            return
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
