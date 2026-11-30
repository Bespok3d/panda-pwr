# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Bounded synchronization helpers for firmware transition regressions."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol
from unittest.mock import patch

from fake_devices import (
    DRAGONPWR_V1_CAPABILITIES,
    STOCK_V1_ELE_DATA,
    dragonpwr_info,
    dragonpwr_state,
)
from monitor_helpers import SWITCHING_TIMING, settings_for
from panda_pwr.dragonpwr import dragonpwr_identity_in, dragonpwr_reading_from
from panda_pwr.firmware import DetectedFirmware, FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.protocols import stock_v1_reading_from
from panda_pwr.settings import PwrAddress

ADDRESS = PwrAddress("192.0.2.10")
BOUND_SECONDS = 5.0


class CommandLock(Protocol):
    def acquire(self, blocking: bool = True, /) -> bool: ...

    def release(self) -> None: ...


class ObservedLock:
    """Record actual lock contention without replacing synchronization."""

    def __init__(self, inner: CommandLock) -> None:
        self.inner = inner
        self.waiting = threading.Event()

    def __enter__(self) -> ObservedLock:
        if not self.inner.acquire(False):
            self.waiting.set()
            self.inner.acquire()
        return self

    def __exit__(self, *exception: object) -> None:
        self.inner.release()


class CommandPause:
    def __init__(self) -> None:
        self.reached = threading.Event()
        self.resume = threading.Event()

    def hold(self) -> None:
        self.reached.set()
        assert self.resume.wait(BOUND_SECONDS), "command was not resumed"


def native_firmware() -> DetectedFirmware:
    identity = dragonpwr_identity_in(dragonpwr_info(DRAGONPWR_V1_CAPABILITIES))
    assert identity is not None
    return DetectedFirmware(
        FirmwareFamily.COMMUNITY_V1, identity.version, True, identity
    )


def stock_firmware() -> DetectedFirmware:
    return DetectedFirmware(FirmwareFamily.STOCK_V1, "fixture-stock")


def configured_monitor(
    tmp_path: Path, firmware: DetectedFirmware
) -> PwrMonitor:
    monitor = PwrMonitor(
        settings_for(tmp_path, ADDRESS.for_display()), SWITCHING_TIMING
    )
    monitor._following = ADDRESS
    now = time.monotonic()
    reading = (
        dragonpwr_reading_from(dragonpwr_state(None), now)
        if firmware.family == FirmwareFamily.COMMUNITY_V1
        else stock_v1_reading_from(STOCK_V1_ELE_DATA, now)
    )
    assert reading is not None
    monitor.store.replace(
        MonitorSnapshot(
            ConnectionState.READING, ADDRESS.for_display(), firmware, reading
        )
    )
    return monitor


def join_worker(thread: threading.Thread) -> None:
    if thread.ident is not None:
        thread.join(BOUND_SECONDS)
    assert not thread.is_alive(), f"possible deadlock: {thread.name}"


def run_interleaving(
    monitor: PwrMonitor, command: Callable[[], bool], pause: CommandPause
) -> None:
    observed = ObservedLock(
        getattr(monitor, "usb_command_lock", threading.RLock())
    )
    generation = monitor.follow_generation
    outcomes: list[bool] = []
    commander = threading.Thread(
        target=lambda: outcomes.append(command()), daemon=True, name="command"
    )
    transition = threading.Thread(
        target=lambda: monitor._follow(ADDRESS), daemon=True, name="transition"
    )

    with patch.object(monitor, "usb_command_lock", observed, create=True):
        commander.start()
        try:
            assert pause.reached.wait(BOUND_SECONDS)
            transition.start()
            assert observed.waiting.wait(BOUND_SECONDS), "transition did not wait"
            assert monitor.follow_generation == generation
            assert transition.is_alive()
        finally:
            pause.resume.set()
            join_worker(commander)
            join_worker(transition)

    assert outcomes == [True]
    assert monitor.follow_generation == generation + 1


def assert_new_generation(
    monitor: PwrMonitor, family: FirmwareFamily
) -> None:
    snapshot = monitor.snapshot()
    assert snapshot.firmware is not None
    assert snapshot.firmware.family == family
    assert snapshot.state == ConnectionState.CONNECTING
    assert snapshot.reading is None
