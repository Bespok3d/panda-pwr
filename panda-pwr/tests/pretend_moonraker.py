# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A pretend Moonraker on loopback, answering `/printer/objects/query` from state a test changes:
the print's state, Klipper's activity and the heaters' temperatures and targets. Down, it answers
503, as Moonraker does while Klipper is not ready."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import unquote, urlsplit


@dataclass
class PretendMoonraker:
    print_state: str = "standby"
    klipper_activity: str = "Idle"
    heaters: dict[str, float] = field(
        default_factory=lambda: {"extruder": 24.0, "extruder1": 24.0, "heater_bed": 23.0}
    )
    # Each heater's target; one left out reads 0.
    targets: dict[str, float] = field(default_factory=dict)
    down: bool = False
    queries: list[str] = field(default_factory=list)
    url: str = ""

    def status_for(self, objects: list[str]) -> dict[str, Any]:
        everything: dict[str, Any] = {
            "heaters": {"available_heaters": list(self.heaters)},
            "print_stats": {"state": self.print_state},
            "idle_timeout": {"state": self.klipper_activity},
        }
        everything.update(
            {
                name: {"temperature": value, "target": self.targets.get(name, 0.0)}
                for name, value in self.heaters.items()
            }
        )
        return {name: everything[name] for name in objects if name in everything}


class PretendMoonrakerHandler(BaseHTTPRequestHandler):
    server: PretendMoonrakerServer

    def do_GET(self) -> None:  # noqa: N802  the name belongs to BaseHTTPRequestHandler
        moonraker = self.server.moonraker
        target = urlsplit(self.path)
        moonraker.queries.append(target.query)
        if moonraker.down or target.path != "/printer/objects/query":
            self.answer(503, {"error": {"message": "Klippy Host not connected"}})
            return
        objects = [unquote(name) for name in target.query.split("&") if name]
        self.answer(200, {"result": {"status": moonraker.status_for(objects)}})

    def answer(self, status: int, document: dict[str, Any]) -> None:
        body = json.dumps(document).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002  inherited
        return


class PretendMoonrakerServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, moonraker: PretendMoonraker) -> None:
        super().__init__(("127.0.0.1", 0), PretendMoonrakerHandler)
        self.moonraker = moonraker


@contextmanager
def moonraker_running(moonraker: PretendMoonraker) -> Iterator[PretendMoonraker]:
    server = PretendMoonrakerServer(moonraker)
    moonraker.url = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield moonraker
    finally:
        server.shutdown()
        server.server_close()
