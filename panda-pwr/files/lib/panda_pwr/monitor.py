# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The loop that keeps one Panda PWR followed: read the address, recognize the firmware, follow it,
and after a failure try again with a growing wait. It only ever reads (DESIGN.md 4, milestone 1).

A class because it holds state that changes for as long as the service runs: the latest snapshot
(in a SnapshotStore, which the web server's threads read while this loop writes), the address being
followed, and a V2's open connection, which a USB switch sends its command over.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from panda_pwr.firmware import detect_firmware
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.problems import failure_sentence, not_recognized_sentence, not_set_up_state
from panda_pwr.readers import FOLLOWERS, FOLLOWING_FAILURES, ReaderTiming
from panda_pwr.readings import PowerReading
from panda_pwr.settings import PwrAddress, read_address_setting
from panda_pwr.snapshot_store import SnapshotStore
from panda_pwr.websocket_connection import WebSocketConnection

_log = logging.getLogger("bespok3d.panda_pwr")

# A minute's cap kept a Panda PWR back on the network unread for 55 s (Daniel's check, 2026-11-27).
LONGEST_RETRY_WAIT_SECONDS = 15.0
SETTING_RECHECK_SECONDS = 5.0

# After a run that brought readings (a silent spell, a changed address), go again almost at once.
QUICK_RETRY_SECONDS = 0.5


def wait_before_following_again(failures_in_a_row: int) -> float:
    """0.5 s after a run with readings, then 2, 4 and 8 s, then every 15 s."""
    if failures_in_a_row == 0:
        return QUICK_RETRY_SECONDS
    return min(LONGEST_RETRY_WAIT_SECONDS, float(2 ** min(failures_in_a_row, 6)))


class PwrMonitor:
    def __init__(
        self,
        settings_path: Path | None,
        timing: ReaderTiming | None = None,
        on_reading: Callable[[PowerReading], None] | None = None,
    ) -> None:
        self._settings_path = settings_path
        self._on_reading = on_reading
        self.timing = timing or ReaderTiming()
        self.store = SnapshotStore()
        self._stopping = threading.Event()
        self._following: PwrAddress | None = None
        self._v2_connection: WebSocketConnection | None = None
        self._readings_this_time = 0

    def snapshot(self) -> MonitorSnapshot:
        return self.store.current()

    def following_address(self) -> PwrAddress | None:
        return self._following

    def v2_connection(self) -> WebSocketConnection | None:
        return self._v2_connection

    def stop(self) -> None:
        self._stopping.set()

    def run(self) -> None:
        failures_in_a_row = 0
        while not self._stopping.is_set():
            setting = read_address_setting(self._settings_path)
            if setting.address is None:
                state = not_set_up_state(setting.problem)
                self._replace(MonitorSnapshot(state, problem=setting.problem))
                self._stopping.wait(SETTING_RECHECK_SECONDS)
                continue
            got_readings = self._follow(setting.address)
            failures_in_a_row = 0 if got_readings else failures_in_a_row + 1
            self._stopping.wait(wait_before_following_again(failures_in_a_row))

    def _follow(self, address: PwrAddress) -> bool:
        """True when at least one reading arrived before following ended."""
        self._following, self._readings_this_time = address, 0
        if self.snapshot().address != address.for_display():
            self._replace(MonitorSnapshot(ConnectionState.CONNECTING, address.for_display()))
        try:
            self._recognize_and_follow(address)
        except FOLLOWING_FAILURES as failure:
            sentence = failure_sentence(address, failure)
            self._update(state=ConnectionState.UNREACHABLE, problem=sentence)
            _log.info("following the Panda PWR ended: %s", sentence)
        return self._readings_this_time > 0

    def _recognize_and_follow(self, address: PwrAddress) -> None:
        firmware = detect_firmware(address)
        if firmware is None:
            self._update(
                state=ConnectionState.NOT_RECOGNIZED,
                firmware=None,
                reading=None,
                problem=not_recognized_sentence(address),
            )
            return
        follower = FOLLOWERS.get(firmware.family) if firmware.has_readings() else None
        if follower is None:
            self._update(
                state=ConnectionState.NO_READINGS_FOR_THIS_FIRMWARE,
                firmware=firmware,
                reading=None,
                problem=None,
            )
            return
        self._update(firmware=firmware)
        follower(address, self, self.timing)

    # The ReadingSink the followers report to.

    def take_reading(self, reading: PowerReading) -> None:
        self._readings_this_time += 1
        if self._readings_this_time == 1:  # Logged once a connection reads, so recovery shows.
            _log.info("reading the Panda PWR at %s", self.snapshot().address)
        self._update(state=ConnectionState.READING, reading=reading, problem=None)
        if self._on_reading is not None:
            self._on_reading(reading)

    def take_firmware_version(self, version: str) -> None:
        firmware = self.snapshot().firmware
        if firmware is not None and firmware.version != version:
            self._update(firmware=replace(firmware, version=version))

    def take_v2_connection(self, connection: WebSocketConnection | None) -> None:
        self._v2_connection = connection

    def should_stop_following(self) -> bool:
        if self._stopping.is_set():
            return True
        return read_address_setting(self._settings_path).address != self._following

    def pause(self, seconds: float) -> None:
        self._stopping.wait(seconds)

    def _replace(self, snapshot: MonitorSnapshot) -> None:
        self.store.replace(snapshot)

    def _update(self, **changes: object) -> None:
        self.store.update(**changes)
