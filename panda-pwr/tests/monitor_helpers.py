# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Running a monitor against a pretend device with quick timing, and waiting for a snapshot."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import MonitorSnapshot
from panda_pwr.readers import ReaderTiming

QUICK_TIMING = ReaderTiming(
    idle_tick_seconds=0.05,
    silence_before_reconnect_seconds=0.4,
    stock_v1_poll_seconds=0.05,
    connect_timeout_seconds=1.0,
)


# For switching: a pretend V2 pushes nothing after its script, and a reconnect mid-switch would
# hand the command to a closing connection.
SWITCHING_TIMING = ReaderTiming(
    idle_tick_seconds=0.05,
    silence_before_reconnect_seconds=10.0,
    stock_v1_poll_seconds=0.05,
    connect_timeout_seconds=1.0,
    switch_confirm_seconds=1.0,
)


def settings_for(tmp_path: Path, host: str) -> Path:
    settings = tmp_path / "user_vars.json"
    settings.write_text(json.dumps({"PANDA_PWR_HOST": host}), encoding="utf-8")
    return settings


@contextmanager
def monitoring(
    settings: Path | None, timing: ReaderTiming = QUICK_TIMING, saved_login: Path | None = None
) -> Iterator[PwrMonitor]:
    monitor = PwrMonitor(settings, timing, saved_login_path=saved_login)
    loop = threading.Thread(target=monitor.run, daemon=True)
    loop.start()
    try:
        yield monitor
    finally:
        monitor.stop()
        loop.join(timeout=5)


def snapshot_when(
    monitor: PwrMonitor, condition: Callable[[MonitorSnapshot], bool]
) -> MonitorSnapshot:
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        snapshot = monitor.snapshot()
        if condition(snapshot):
            return snapshot
        time.sleep(0.02)
    raise AssertionError(f"never reached; last: {monitor.snapshot()}")
