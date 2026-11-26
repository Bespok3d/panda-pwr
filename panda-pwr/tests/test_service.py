# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The running service: routes, keep-alive, and a clean stop on the daemon's signal."""

from __future__ import annotations

import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from panda_pwr.monitor import PwrMonitor
from panda_pwr.server import build_server
from panda_pwr.service_identity import SERVICE_NAME, SERVICE_VERSION

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
ENTRY_POINT = PLUGIN_ROOT / "files" / "bin" / "panda-pwr.py"
STOP_DEADLINE_SECONDS = 10.0


@pytest.fixture
def running_server() -> Iterator[ThreadingHTTPServer]:
    # A monitor with no settings: it says "not set up" and talks to nothing.
    server = build_server("127.0.0.1", 0, PwrMonitor(None))
    serving = threading.Thread(target=server.serve_forever, daemon=True)
    serving.start()
    yield server
    server.shutdown()
    server.server_close()


def connection_to(server: ThreadingHTTPServer) -> http.client.HTTPConnection:
    return http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)


def test_health_answers_with_the_name_and_version(running_server: ThreadingHTTPServer) -> None:
    connection = connection_to(running_server)
    connection.request("GET", "/health")
    response = connection.getresponse()
    assert response.status == 200
    assert response.getheader("Cache-Control") == "no-store"
    assert json.loads(response.read()) == {
        "service": SERVICE_NAME,
        "version": SERVICE_VERSION,
        "status": "ok",
    }


def test_the_page_is_served_whatever_query_string_rides_along(
    running_server: ThreadingHTTPServer,
) -> None:
    # Fluidd and Mainsail add cache-busting parameters; the route matches the path alone.
    connection = connection_to(running_server)
    connection.request("GET", "/?cache_bust=12345")
    response = connection.getresponse()
    assert response.status == 200
    assert response.getheader("Content-Type", "").startswith("text/html")
    assert f"Version {SERVICE_VERSION} is installed" in response.read().decode("utf-8")


def test_status_reports_the_monitor_s_state_as_json(running_server: ThreadingHTTPServer) -> None:
    connection = connection_to(running_server)
    connection.request("GET", "/status")
    response = connection.getresponse()
    assert response.status == 200
    status = json.loads(response.read())
    assert status["state"] == "not-set-up"
    assert status["reading"] is None


def test_an_unknown_path_is_not_found(running_server: ThreadingHTTPServer) -> None:
    connection = connection_to(running_server)
    connection.request("GET", "/health/extra")
    response = connection.getresponse()
    assert response.status == 404
    response.read()


def test_a_post_body_does_not_poison_the_next_request_on_the_connection(
    running_server: ThreadingHTTPServer,
) -> None:
    # Keep-alive: an unread body would be parsed as the start of the next request.
    connection = connection_to(running_server)
    connection.request(
        "POST", "/anything", body=b"{}", headers={"Content-Type": "application/json"}
    )
    refused = connection.getresponse()
    assert refused.status == 404
    refused.read()
    connection.request("GET", "/health")
    assert connection.getresponse().status == 200


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def wait_for_health(port: int) -> None:
    deadline = time.monotonic() + STOP_DEADLINE_SECONDS
    while time.monotonic() < deadline:
        try:
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=1)
            connection.request("GET", "/health")
            if connection.getresponse().status == 200:
                return
        except OSError:
            time.sleep(0.1)
    raise AssertionError("the service never answered its health check")


def test_a_termination_signal_stops_the_service_cleanly() -> None:
    # The daemon supervises the service and stops it with SIGTERM; exit 0 means a clean stop.
    port = free_loopback_port()
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    service = subprocess.Popen(
        [sys.executable, "-u", str(ENTRY_POINT), "--port", str(port)],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=environment,
    )
    try:
        wait_for_health(port)
        service.send_signal(signal.SIGTERM)
        assert service.wait(timeout=STOP_DEADLINE_SECONDS) == 0
    finally:
        if service.poll() is None:
            service.kill()
            service.wait()
        if service.stdout is not None:
            service.stdout.close()
