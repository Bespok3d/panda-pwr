# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which V2 a kept login belongs to (Daniel's advice, 2026-11-30: bind the login to the device).

The V2's `/device-info` answers without a login (measured 2026-11-26 and, with High Security on,
2026-11-30) with its `uuid` and `mac`. A kept login records a SHA-256 of the two, not the values,
so a different device at the same address is never logged in to with it.
"""

from __future__ import annotations

import hashlib

from panda_pwr.device_http import REQUEST_TIMEOUT_SECONDS, get_json_object
from panda_pwr.settings import PwrAddress

DEVICE_INFO_PATH = "/device-info"


def v2_identity(
    address: PwrAddress, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS
) -> str | None:
    """None when the V2 does not say who it is. Raises DeviceUnreachableError if nothing answers."""
    device_info = get_json_object(address, DEVICE_INFO_PATH, timeout_seconds) or {}
    uuid, mac = str(device_info.get("uuid") or ""), str(device_info.get("mac") or "")
    if not uuid or not mac:
        return None
    return hashlib.sha256(f"{uuid}|{mac}".encode()).hexdigest()
