# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which follower reads which firmware (readers.py), and every way following can end early."""

from __future__ import annotations

from collections.abc import Callable

from panda_pwr.device_http import DeviceUnreachableError
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.readers import (
    DeviceSilentError,
    ReaderTiming,
    ReadingSink,
    UnexpectedAnswerError,
    follow_dragonpwr,
    follow_stock_v1,
    follow_v2,
)
from panda_pwr.settings import PwrAddress
from panda_pwr.websocket_connection import WebSocketClosedError
from panda_pwr.websocket_handshake import WebSocketRefusedError

Follower = Callable[[PwrAddress, ReadingSink, ReaderTiming], None]

FOLLOWERS: dict[FirmwareFamily, Follower] = {
    FirmwareFamily.V2: follow_v2,
    FirmwareFamily.STOCK_V1: follow_stock_v1,
    FirmwareFamily.COMMUNITY_V1: follow_dragonpwr,
}

# Their messages are ours, except OSError's.
FOLLOWING_FAILURES = (
    OSError,
    DeviceUnreachableError,
    WebSocketRefusedError,
    WebSocketClosedError,
    DeviceSilentError,
    UnexpectedAnswerError,
)
