# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Native discovery and polling, with commands and polls sharing one lock."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from panda_pwr.device_http import get_json_object
from panda_pwr.dragonpwr import DRAGONPWR_STATE_PATH, dragonpwr_reading_from
from panda_pwr.firmware import DetectedFirmware, FirmwareFamily, community_v1_at, detect_firmware
from panda_pwr.readers import ReaderTiming, UnexpectedAnswerError
from panda_pwr.settings import PwrAddress

if TYPE_CHECKING:
    from panda_pwr.monitor import PwrMonitor


class NativeFollowState:
    def __init__(self) -> None:
        self.address: PwrAddress | None = None

    def detect(self, address: PwrAddress) -> DetectedFirmware | None:
        if self.address != address:
            self.address = None
        firmware = community_v1_at(address) if self.address == address else detect_firmware(address)
        if firmware is not None and firmware.family == FirmwareFamily.COMMUNITY_V1:
            self.address = address
        return firmware

    def follow(
        self, address: PwrAddress, firmware: DetectedFirmware,
        monitor: PwrMonitor, timing: ReaderTiming,
    ) -> None:
        identity = firmware.native_identity
        while not monitor.should_stop_following():
            with monitor.native_usb_lock:
                if monitor.should_stop_following():
                    return
                state = get_json_object(address, DRAGONPWR_STATE_PATH)
                if state is None or identity is None:
                    raise UnexpectedAnswerError("DragonPWR did not provide native state")
                if identity.device_id and identity.boot_id and not identity.matches_state(state):
                    raise UnexpectedAnswerError("DragonPWR device or boot changed")
                reading = dragonpwr_reading_from(state, time.monotonic())
                if reading is None:
                    raise UnexpectedAnswerError("DragonPWR did not provide output state")
                monitor.take_reading(reading)
            monitor.pause(timing.dragonpwr_poll_seconds)
