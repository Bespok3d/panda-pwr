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

from panda_pwr.firmware import FirmwareFamily
from panda_pwr.followers import FOLLOWING_FAILURES
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.native_follow import NativeFollowState
from panda_pwr.problems import failure_sentence, not_set_up_state
from panda_pwr.readers import ReaderTiming
from panda_pwr.readings import PowerReading
from panda_pwr.recognition import Recognition, recognize
from panda_pwr.retry_timing import SETTING_RECHECK_SECONDS, wait_before_following_again
from panda_pwr.settings import (
    PwrAddress,
    configured_control_token,
    read_address_setting,
)
from panda_pwr.snapshot_store import SnapshotStore
from panda_pwr.v2_login_setting import V2LoginFiles
from panda_pwr.v2_signed_commands import V2CommandSigner
from panda_pwr.websocket_connection import WebSocketConnection

_log = logging.getLogger("bespok3d.panda_pwr")

class PwrMonitor:
    def __init__(
        self,
        settings_path: Path | None,
        timing: ReaderTiming | None = None,
        on_reading: Callable[[PowerReading], None] | None = None,
        saved_login_path: Path | None = None,
    ) -> None:
        self._settings_path = settings_path
        self.login_files = V2LoginFiles(settings_path, saved_login_path)
        self._on_reading = on_reading
        self.timing = timing or ReaderTiming()
        self.store = SnapshotStore()
        self.usb_command_lock = threading.RLock()
        # Deliberately non-reentrant: each native operation acquires it once.
        self.native_usb_lock = threading.Lock()
        self.follow_generation = 0
        self._native_follow = NativeFollowState()
        self._stopping = threading.Event()
        # Set to follow the Panda PWR again at once (a login kept or forgotten on the page).
        self._follow_again = threading.Event()
        self._following: PwrAddress | None = None
        self._v2_connection: WebSocketConnection | None = None
        self._v2_signer: V2CommandSigner | None = None
        self._readings_this_time = 0

    def snapshot(self) -> MonitorSnapshot:
        return self.store.current()

    def following_address(self) -> PwrAddress | None:
        return self._following

    def native_control_token(self, address: PwrAddress) -> str | None:
        if self._following != address or self._stopping.is_set():
            return None
        return configured_control_token(self._settings_path, address)

    def v2_connection(self) -> WebSocketConnection | None:
        return self._v2_connection

    def v2_signer(self) -> V2CommandSigner | None:
        return self._v2_signer

    def stop(self) -> None:
        self._stopping.set()
        self._follow_again.set()

    def follow_again(self, sentence: str) -> None:
        """Drop the current connection and start over now, saying why on the page meanwhile."""
        with self.usb_command_lock:
            self._update(state=ConnectionState.CONNECTING, reading=None, problem=sentence)
            self._follow_again.set()

    def run(self) -> None:
        failures_in_a_row = 0
        while not self._stopping.is_set():
            setting = read_address_setting(self._settings_path)
            if setting.address is None:
                state = not_set_up_state(setting.problem)
                with self.usb_command_lock:
                    self._replace(MonitorSnapshot(state, problem=setting.problem))
                self._follow_again.wait(SETTING_RECHECK_SECONDS)
                continue
            got_readings = self._follow(setting.address)
            failures_in_a_row = 0 if got_readings else failures_in_a_row + 1
            if self._follow_again.wait(wait_before_following_again(failures_in_a_row)):
                failures_in_a_row = 0
            self._follow_again.clear()

    def _follow(self, address: PwrAddress) -> bool:
        """True when at least one reading arrived before following ended."""
        with self.usb_command_lock:
            self.follow_generation += 1
            self._following, self._readings_this_time = address, 0
            if self.snapshot().address != address.for_display():
                self._replace(MonitorSnapshot(ConnectionState.CONNECTING, address.for_display()))
            else:
                self._update(state=ConnectionState.CONNECTING, reading=None)
        try:
            self._recognize_and_follow(address)
        except FOLLOWING_FAILURES as failure:
            sentence = failure_sentence(address, failure)
            with self.usb_command_lock:
                self._update(state=ConnectionState.UNREACHABLE, problem=sentence)
            _log.info("following the Panda PWR ended: %s", sentence)
        return self._readings_this_time > 0

    def _recognize_and_follow(self, address: PwrAddress) -> None:
        recognition = recognize(address, self.login_files, self._native_follow.detect)
        firmware = recognition.firmware
        with self.usb_command_lock:
            self._publish_recognition(recognition)
        if (firmware is not None and firmware.family == FirmwareFamily.COMMUNITY_V1
                and firmware.has_readings()):
            self._native_follow.follow(address, firmware, self, self.timing)
            return
        if recognition.follower is not None:
            recognition.follower(address, self, self.timing)

    def _publish_recognition(self, recognition: Recognition) -> None:
        firmware = recognition.firmware
        if (firmware is not None and firmware.family == FirmwareFamily.COMMUNITY_V1
                and firmware.has_readings()) or recognition.follower is not None:
            self._update(firmware=firmware, state=ConnectionState.CONNECTING, reading=None)
            return
        self._show_not_followed(recognition)

    def _show_not_followed(self, recognition: Recognition) -> None:
        state = recognition.blocked_state or ConnectionState.NOT_RECOGNIZED
        if self.snapshot().state != state:  # Once on entering it, not on every retry.
            _log.info("not following the Panda PWR at %s: %s", self.snapshot().address, state.value)
        self._update(
            state=state, firmware=recognition.firmware, reading=None, problem=recognition.problem
        )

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

    def take_v2_connection(
        self, connection: WebSocketConnection | None, signer: V2CommandSigner | None
    ) -> None:
        self._v2_connection, self._v2_signer = connection, signer

    def should_stop_following(self) -> bool:
        if self._follow_again.is_set():
            return True
        return read_address_setting(self._settings_path).address != self._following

    def pause(self, seconds: float) -> None:
        self._follow_again.wait(seconds)

    def _replace(self, snapshot: MonitorSnapshot) -> None:
        self.store.replace(snapshot)

    def _update(self, **changes: object) -> None:
        self.store.update(**changes)
