# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A V2's connection is kept with TCP keepalive and never a WebSocket ping, which the V2 answers by
resetting the connection (measured 2026-11-28)."""

from __future__ import annotations

import logging
import re
import socket
import time
from pathlib import Path

import pytest
from fake_devices import pretend_v2, v2_first_message, v2_push
from monitor_helpers import monitoring, settings_for, snapshot_when
from panda_pwr import readers
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.tcp_keepalive import (
    KEEPALIVE_IDLE_SECONDS,
    KEEPALIVE_INTERVAL_SECONDS,
    KEEPALIVE_PROBES,
    idle_option,
    turn_on_keepalive,
)
from pretend_pwr import running

PING_OPCODE = 0x9
SHIPPED_PACKAGE = Path(__file__).resolve().parents[1] / "files" / "lib" / "panda_pwr"


def test_keepalive_is_turned_on_with_the_measured_timings() -> None:
    with socket.socket() as connection:
        turn_on_keepalive(connection)
        assert connection.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE) != 0
        option = idle_option()
        if option is not None:
            assert connection.getsockopt(socket.IPPROTO_TCP, option) == KEEPALIVE_IDLE_SECONDS
        if hasattr(socket, "TCP_KEEPINTVL"):
            interval = connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPINTVL)
            assert interval == KEEPALIVE_INTERVAL_SECONDS
        if hasattr(socket, "TCP_KEEPCNT"):
            assert connection.getsockopt(socket.IPPROTO_TCP, socket.TCP_KEEPCNT) == KEEPALIVE_PROBES


def test_a_v2_connection_gets_keepalive(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kept_alive: list[socket.socket] = []
    monkeypatch.setattr(readers, "turn_on_keepalive", kept_alive.append)
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
    assert len(kept_alive) >= 1


def test_nothing_ever_sends_a_websocket_ping() -> None:
    sends = re.compile(r"_send_(?:control|frame)\(\s*PING_FRAME")
    offenders = [
        module.name for module in SHIPPED_PACKAGE.glob("*.py") if sends.search(module.read_text())
    ]
    assert offenders == []


def test_a_quiet_v2_is_sent_no_ping(tmp_path: Path) -> None:
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        time.sleep(1.0)
    assert PING_OPCODE not in device.client_opcodes


def test_reading_again_after_a_lost_connection_is_logged(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # 0.0.14 logged only the failures, so how long a V2 took to be read again could not be told.
    caplog.set_level(logging.INFO, logger="bespok3d.panda_pwr")
    script: list[tuple[str, object]] = [
        ("text", v2_first_message()), ("text", v2_push(230.5, 120.4)), ("close", None)
    ]
    with running(pretend_v2(script)) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}")
    ) as monitor:
        snapshot_when(monitor, lambda _seen: device.websocket_connections >= 2)
        time.sleep(0.2)
    assert caplog.text.count("reading the Panda PWR at") >= 2
