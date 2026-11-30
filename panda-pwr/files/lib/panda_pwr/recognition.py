# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Before following a Panda PWR: which firmware answers, and whether it can be read now.

Either a follower to run, or the state to show instead and, when there is one, our sentence for
it. The firmware is found by GETs (firmware.py); a V2 is asked about High Security
(high_security.py) and, with it on, logged in if the person allowed it
(v2_high_security_access.py).
"""

from __future__ import annotations

from collections.abc import Callable

from panda_pwr.firmware import DetectedFirmware, FirmwareFamily, detect_firmware
from panda_pwr.followers import FOLLOWERS
from panda_pwr.high_security import v2_login_required
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.problems import not_recognized_sentence
from panda_pwr.recognition_result import Recognition
from panda_pwr.settings import PwrAddress
from panda_pwr.v2_high_security_access import v2_with_high_security
from panda_pwr.v2_login_setting import V2LoginFiles


def recognize(
    address: PwrAddress, login_files: V2LoginFiles,
    detect: Callable[[PwrAddress], DetectedFirmware | None] = detect_firmware,
) -> Recognition:
    """Raises DeviceUnreachableError when nothing answers at all."""
    firmware = detect(address)
    if firmware is None:
        state = ConnectionState.NOT_RECOGNIZED
        return Recognition(None, blocked_state=state, problem=not_recognized_sentence(address))
    return _recognize_detected(address, login_files, firmware)


def _recognize_detected(
    address: PwrAddress, login_files: V2LoginFiles, firmware: DetectedFirmware
) -> Recognition:
    # The monitor owns native polling: it shares its lock and follow generation with commands.
    if firmware.family == FirmwareFamily.COMMUNITY_V1 and firmware.has_readings():
        return Recognition(firmware)
    follower = FOLLOWERS.get(firmware.family) if firmware.has_readings() else None
    if follower is None:
        return Recognition(firmware, blocked_state=ConnectionState.NO_READINGS_FOR_THIS_FIRMWARE)
    if firmware.family == FirmwareFamily.V2 and v2_login_required(address):
        return v2_with_high_security(address, firmware, login_files)
    return Recognition(firmware, follower)
