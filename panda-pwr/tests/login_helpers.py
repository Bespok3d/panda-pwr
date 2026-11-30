# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Settings with the V2 login turned on, the plugin's web server around a monitor, a form post."""

from __future__ import annotations

import hashlib
import http.client
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from fake_devices import V2_DEVICE_INFO
from panda_pwr.monitor import PwrMonitor
from panda_pwr.server import PandaPwrServer, build_server
from panda_pwr.v2_credential import SavedV2Login, save_v2_login


def login_settings_for(tmp_path: Path, port: int, turned_on: bool = True) -> Path:
    settings = tmp_path / "user_vars.json"
    values = {
        "PANDA_PWR_HOST": f"127.0.0.1:{port}",
        "V2_HIGH_SECURITY_LOGIN": str(turned_on).lower(),
    }
    settings.write_text(json.dumps(values), encoding="utf-8")
    return settings


def pretend_device_hex(device_info: dict[str, Any] = V2_DEVICE_INFO) -> str:
    return hashlib.sha256(f"{device_info['uuid']}|{device_info['mac']}".encode()).hexdigest()


def keep_login_for(
    path: Path, password: str, salt: bytes, rounds: int = 20000, device_hex: str = ""
) -> None:
    verifier = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    kept = SavedV2Login(salt.hex(), rounds, verifier.hex(), device_hex or pretend_device_hex())
    save_v2_login(path, kept)


@contextmanager
def serving(monitor: PwrMonitor) -> Iterator[PandaPwrServer]:
    server = build_server("127.0.0.1", 0, monitor)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


PAGE_HEADERS = {"X-Panda-PWR-Form": "1", "Origin": "http://127.0.0.1"}


def post_form(
    server: PandaPwrServer, path: str, form: str, page_headers: dict[str, str] | None = None
) -> tuple[int, dict[str, Any]]:
    """Sent as the page's script sends it, unless other headers are given."""
    connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
    try:
        sent = PAGE_HEADERS if page_headers is None else page_headers
        headers = {"Content-Type": "application/x-www-form-urlencoded", **sent}
        connection.request("POST", path, body=form, headers=headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()
