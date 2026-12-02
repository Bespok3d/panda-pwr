# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A V2 with High Security on (measured 2026-11-29): named, said plainly, its `/ws` never opened,
and read again once High Security is off."""

from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import pytest
from fake_devices import (
    FAKE_SECRETS,
    as_json,
    pretend_v2,
    v2_auth_status,
    v2_first_message,
    v2_push,
)
from monitor_helpers import monitoring, settings_for, snapshot_when
from panda_pwr.high_security import V2_AUTH_STATUS_PATH, v2_login_required
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.page import render_status_page
from panda_pwr.settings import PwrAddress
from panda_pwr.status import status_document
from pretend_pwr import REDIRECT_HOME, running


def test_a_v2_with_high_security_on_says_so_and_never_opens_its_websocket(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # 0.0.15 opened `/ws`, heard nothing and said the connection was dropped.
    caplog.set_level(logging.DEBUG)
    with running(pretend_v2(high_security_on=True)) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED)
    status = status_document(snapshot, time.monotonic())
    assert status["state"] == "login-required"
    assert "High Security is on" in status["summary"]
    assert status["firmware"]["family"] == "v2"
    assert status["reading"] is None and status["connection_live"] is False
    assert device.websocket_connections == 0
    assert all(line.startswith("GET ") for line in device.request_lines)
    page = render_status_page("0.0.0", status)
    assert "High Security is on" in page and 'class="problem"' in page
    everything_shown = json.dumps(status) + page + caplog.text
    assert [secret for secret in FAKE_SECRETS if secret in everything_shown] == []


def test_a_v2_is_read_again_once_high_security_is_off(tmp_path: Path) -> None:
    # The first message is a reading too (0.17 W), so READING alone came before the push about
    # one run in twenty-five. The gap makes that every run; the wait is for the pushed reading.
    first_then_push = [
        ("text", v2_first_message()), ("sleep", 0.3), ("text", v2_push(230.5, 120.4))
    ]
    device = pretend_v2(first_then_push, high_security_on=True)
    with running(device), monitoring(settings_for(tmp_path, f"127.0.0.1:{device.port}")) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED)
        device.answers[V2_AUTH_STATUS_PATH] = as_json(v2_auth_status(high_security_on=False))
        snapshot = snapshot_when(monitor, reads_the_push)
    assert snapshot.state == ConnectionState.READING


def reads_the_push(seen: MonitorSnapshot) -> bool:
    return seen.reading is not None and seen.reading.power_watts == 120.4


@pytest.mark.parametrize(
    ("auth_status", "login_required"),
    [
        (v2_auth_status(high_security_on=True), True),
        (v2_auth_status(high_security_on=False), False),
        # Logged in some other way: nothing stops the reading.
        ({**v2_auth_status(high_security_on=True), "authenticated": True}, False),
        # Flags missing or not booleans: following goes on as before.
        ({"ok": True}, False),
        ({"enabled": "true", "authenticated": False}, False),
    ],
)
def test_login_is_required_only_when_the_v2_says_so(
    auth_status: dict[str, object], login_required: bool
) -> None:
    device = pretend_v2()
    device.answers[V2_AUTH_STATUS_PATH] = as_json(auth_status)
    with running(device) as served:
        assert v2_login_required(PwrAddress("127.0.0.1", served.port)) is login_required


def test_no_auth_status_at_all_counts_as_no_login_needed() -> None:
    device = pretend_v2()
    device.answers[V2_AUTH_STATUS_PATH] = REDIRECT_HOME
    with running(device) as served:
        assert v2_login_required(PwrAddress("127.0.0.1", served.port)) is False
