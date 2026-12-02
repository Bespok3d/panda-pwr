# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Routing for the plugin's own web interface.

Routes are matched against the path alone, exactly, with the query string discarded first.
Fluidd and Mainsail append cache-busting parameters, so a match against the raw request target
404s in a way that looks like something else.

The POST routes switch a USB port (`usb_routes.py`, since 0.0.4), keep or forget a V2's
High Security login (`v2_login_routes.py`, since 0.0.19) and cancel a power-off under way
(`power_off_routes.py`, since 0.2.0). A POST body is read before anything else:
this server keeps connections alive, and a body left in the socket would be parsed as the start of
the next request. It is held for the route (`posted_body`) and never logged.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

from panda_pwr.history_recorder import HistoryRecorder
from panda_pwr.history_routes import HISTORY_GET_ROUTES
from panda_pwr.monitor import PwrMonitor
from panda_pwr.page import render_live_fragment, render_status_page
from panda_pwr.page_assets import ASSET_ROUTES
from panda_pwr.power_off_routes import POWER_OFF_POST_ROUTES
from panda_pwr.power_off_sequence import PowerOffSequence
from panda_pwr.service_identity import SERVICE_NAME, SERVICE_VERSION
from panda_pwr.service_status import service_status
from panda_pwr.usb_routes import USB_GET_ROUTES, USB_POST_ROUTES
from panda_pwr.v2_login_routes import V2_LOGIN_POST_ROUTES

_log = logging.getLogger("bespok3d.panda_pwr")

HTML_CONTENT_TYPE = "text/html; charset=utf-8"
JSON_CONTENT_TYPE = "application/json"
# Nothing this service accepts today is larger. Anything bigger is read and dropped, not stored.
MAXIMUM_BODY_BYTES = 4096


class PandaPwrServer(ThreadingHTTPServer):
    """The web server, holding the monitor whose snapshot every page and status is built from."""

    def __init__(
        self,
        bind_address: tuple[str, int],
        monitor: PwrMonitor,
        recorder: HistoryRecorder | None = None,
        power_off: PowerOffSequence | None = None,
    ) -> None:
        super().__init__(bind_address, PandaPwrRequestHandler)
        self.monitor = monitor
        self.recorder = recorder
        self.power_off = power_off


class PandaPwrRequestHandler(BaseHTTPRequestHandler):
    """Dispatches a request to the route registered for its exact path."""

    server: PandaPwrServer

    posted_body = b""

    server_version = f"{SERVICE_NAME}/{SERVICE_VERSION}"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def do_GET(self) -> None:  # noqa: N802  the name belongs to BaseHTTPRequestHandler
        self._dispatch(GET_ROUTES)

    def do_POST(self) -> None:  # noqa: N802  the name belongs to BaseHTTPRequestHandler
        self.posted_body = self._read_the_body()
        self._dispatch(POST_ROUTES)

    def _read_the_body(self) -> bytes:
        announced_length = int(self.headers.get("Content-Length", "0") or 0)
        if announced_length <= 0:
            return b""
        return self.rfile.read(min(announced_length, MAXIMUM_BODY_BYTES))

    def _dispatch(self, routes: dict[str, Route]) -> None:
        requested_path = urlsplit(self.path).path
        route = routes.get(requested_path)
        if route is None:
            self.respond_json(
                HTTPStatus.NOT_FOUND, {"error": "no such path", "path": requested_path}
            )
            return
        route(self)

    def respond_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        self._respond(status, JSON_CONTENT_TYPE, json.dumps(payload).encode("utf-8"))

    def current_status(self) -> dict[str, Any]:
        server = self.server
        return service_status(server.monitor, server.recorder, server.power_off)

    def respond_text(self, content_type: str, text: str) -> None:
        self._respond(HTTPStatus.OK, content_type, text.encode("utf-8"))

    def respond_html(self, page: str) -> None:
        self._respond(HTTPStatus.OK, HTML_CONTENT_TYPE, page.encode("utf-8"))

    def _respond(self, status: HTTPStatus, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002  signature is inherited
        _log.debug("%s %s", self.address_string(), format % args)


Route = Callable[[PandaPwrRequestHandler], None]


def serve_status_page(handler: PandaPwrRequestHandler) -> None:
    handler.respond_html(render_status_page(SERVICE_VERSION, handler.current_status()))


def serve_live_fragment(handler: PandaPwrRequestHandler) -> None:
    """The live part of the page, which its script fetches again every few seconds."""
    handler.respond_html(render_live_fragment(handler.current_status()))


def serve_status(handler: PandaPwrRequestHandler) -> None:
    """What the page shows, as JSON: state, firmware found, latest reading and its age."""
    handler.respond_json(HTTPStatus.OK, handler.current_status())


def serve_health(handler: PandaPwrRequestHandler) -> None:
    """Liveness and version only, so it answers even when everything around it is broken."""
    handler.respond_json(
        HTTPStatus.OK, {"service": SERVICE_NAME, "version": SERVICE_VERSION, "status": "ok"}
    )


GET_ROUTES: dict[str, Route] = {
    "/": serve_status_page,
    "/health": serve_health,
    "/status": serve_status,
    **USB_GET_ROUTES,
    **HISTORY_GET_ROUTES,
    **ASSET_ROUTES,
    "/live": serve_live_fragment,
}

POST_ROUTES: dict[str, Route] = {
    **USB_POST_ROUTES,
    **V2_LOGIN_POST_ROUTES,
    **POWER_OFF_POST_ROUTES,
}


def build_server(
    bind_address: str,
    port: int,
    monitor: PwrMonitor,
    recorder: HistoryRecorder | None = None,
    power_off: PowerOffSequence | None = None,
) -> PandaPwrServer:
    server = PandaPwrServer((bind_address, port), monitor, recorder, power_off)
    server.daemon_threads = True
    return server
