# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Before following a Panda PWR: which firmware answers, and whether it can be read now.

Either a follower to run, or the state to show instead and, when there is one, our sentence for
it. Read-only: the firmware is found by GETs (firmware.py), and a V2 is asked about High Security
(high_security.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from panda_pwr.firmware import DetectedFirmware, FirmwareFamily, detect_firmware
from panda_pwr.high_security import v2_login_required
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.problems import not_recognized_sentence
from panda_pwr.readers import FOLLOWERS, Follower
from panda_pwr.settings import PwrAddress


@dataclass(frozen=True)
class Recognition:
    firmware: DetectedFirmware | None
    follower: Follower | None = None
    # When there is no follower: what the page shows instead.
    blocked_state: ConnectionState | None = None
    problem: str | None = None


def recognize(address: PwrAddress) -> Recognition:
    """Raises DeviceUnreachableError when nothing answers at all."""
    firmware = detect_firmware(address)
    if firmware is None:
        state = ConnectionState.NOT_RECOGNIZED
        return Recognition(None, blocked_state=state, problem=not_recognized_sentence(address))
    follower = FOLLOWERS.get(firmware.family) if firmware.has_readings() else None
    if follower is None:
        return Recognition(firmware, blocked_state=ConnectionState.NO_READINGS_FOR_THIS_FIRMWARE)
    if firmware.family == FirmwareFamily.V2 and v2_login_required(address):
        return Recognition(firmware, blocked_state=ConnectionState.LOGIN_REQUIRED)
    return Recognition(firmware, follower)
