# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The monitor's latest snapshot, shared between the loop that writes it and the web requests that
read it. A USB switch waits here for the reading that confirms it."""

from __future__ import annotations

import dataclasses
import threading
import time
from collections.abc import Callable
from typing import Any

from panda_pwr.monitor_state import MonitorSnapshot
from panda_pwr.readings import PowerReading


class SnapshotStore:
    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._snapshot = MonitorSnapshot()

    def current(self) -> MonitorSnapshot:
        with self._changed:
            return self._snapshot

    def replace(self, snapshot: MonitorSnapshot) -> None:
        with self._changed:
            self._snapshot = snapshot
            self._changed.notify_all()

    def update(self, **changes: Any) -> None:
        with self._changed:
            self._snapshot = dataclasses.replace(self._snapshot, **changes)
            self._changed.notify_all()

    def wait_for_reading(
        self, wanted: Callable[[PowerReading], bool], timeout_seconds: float
    ) -> PowerReading | None:
        """The first reading `wanted` accepts, or None once the time is up."""
        deadline = time.monotonic() + timeout_seconds
        with self._changed:
            while True:
                reading = self._snapshot.reading
                if reading is not None and wanted(reading):
                    return reading
                left = deadline - time.monotonic()
                if left <= 0:
                    return None
                self._changed.wait(left)
