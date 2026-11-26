# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The loop that keeps one Panda PWR followed: read the address, recognize the firmware, follow it,
and after a failure try again with a growing wait. It only ever reads (DESIGN.md 4, milestone 1).

A class because it holds state that changes for as long as the service runs: the latest snapshot,
behind a lock, since the web server's threads read it while this loop writes it.
"""

from __future__ import annotations

import dataclasses
import logging
import threading
from pathlib import Path
from typing import Any

from panda_pwr.firmware import DetectedFirmware, FirmwareFamily, detect_firmware
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.problems import failure_sentence, not_recognized_sentence, not_set_up_state
from panda_pwr.readers import FOLLOWING_FAILURES, ReaderTiming, follow_stock_v1, follow_v2
from panda_pwr.readings import PowerReading
from panda_pwr.settings import PwrAddress, read_address_setting

_log = logging.getLogger("bespok3d.panda_pwr")

FOLLOWERS = {FirmwareFamily.V2: follow_v2, FirmwareFamily.STOCK_V1: follow_stock_v1}
LONGEST_RETRY_WAIT_SECONDS = 60.0
SETTING_RECHECK_SECONDS = 5.0


# After a run that brought readings (a silent spell, a changed address), go again almost at once.
QUICK_RETRY_SECONDS = 0.5


def wait_before_following_again(failures_in_a_row: int) -> float:
    """0.5 s after a run with readings, then 2, 4, 8 and so on up to a minute."""
    if failures_in_a_row == 0:
        return QUICK_RETRY_SECONDS
    return min(LONGEST_RETRY_WAIT_SECONDS, float(2 ** min(failures_in_a_row, 6)))


class PwrMonitor:
    def __init__(self, settings_path: Path | None, timing: ReaderTiming | None = None) -> None:
        self._settings_path = settings_path
        self._timing = timing or ReaderTiming()
        self._lock = threading.Lock()
        self._snapshot = MonitorSnapshot()
        self._stopping = threading.Event()
        self._following: PwrAddress | None = None
        self._readings_this_time = 0

    def snapshot(self) -> MonitorSnapshot:
        with self._lock:
            return self._snapshot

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
        follower = FOLLOWERS.get(firmware.family)
        if follower is None:
            self._update(
                state=ConnectionState.NO_READINGS_FOR_THIS_FIRMWARE,
                firmware=firmware,
                reading=None,
                problem=None,
            )
            return
        self._update(firmware=firmware)
        follower(address, self, self._timing)

    # The ReadingSink the followers report to.

    def take_reading(self, reading: PowerReading) -> None:
        self._readings_this_time += 1
        self._update(state=ConnectionState.READING, reading=reading, problem=None)

    def take_firmware_version(self, version: str) -> None:
        firmware = self.snapshot().firmware
        if firmware is not None and firmware.version != version:
            self._update(firmware=DetectedFirmware(firmware.family, version))

    def should_stop_following(self) -> bool:
        if self._stopping.is_set():
            return True
        return read_address_setting(self._settings_path).address != self._following

    def pause(self, seconds: float) -> None:
        self._stopping.wait(seconds)

    def _replace(self, snapshot: MonitorSnapshot) -> None:
        with self._lock:
            self._snapshot = snapshot

    def _update(self, **changes: Any) -> None:
        with self._lock:
            self._snapshot = dataclasses.replace(self._snapshot, **changes)
