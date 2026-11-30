# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which Panda PWR firmware answers at the address, found by asking it (DESIGN.md 10 and 11).

Asked in this order, each a read-only GET:

1. `/device-info` answers a JSON object whose `model` is `PandaPWRV2`: the V2.
2. `/api/v2/info` answers a JSON object whose `product` is `dragonpwr`: the community firmware
   (dragonpwr.py). Asked before the stock V1, because that firmware also answers
   `/update_ele_data`, with placeholders that must never be shown as readings. It is read only when
   its capabilities say it can be (its V1 build); otherwise it is named and not read.
3. `/get_state` answers a JSON object with `fw_version`: a V1 on BIQU's firmware. That answer also
   carries the setup hotspot's password; only `fw_version` is kept.

Anything else is not recognized, and nothing is read from it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum

from panda_pwr.device_http import get_json_object, get_json_response
from panda_pwr.dragonpwr import DRAGONPWR_INFO_PATH, DragonPwrIdentity, dragonpwr_identity_in
from panda_pwr.protocols import printable_version
from panda_pwr.settings import PwrAddress

V2_MODEL = "PandaPWRV2"


class FirmwareFamily(Enum):
    V2 = "v2"
    STOCK_V1 = "stock-v1"
    COMMUNITY_V1 = "community-v1"


FAMILY_NAMES = {
    FirmwareFamily.V2: "Panda PWR V2, BIQU firmware",
    FirmwareFamily.STOCK_V1: "Panda PWR V1, BIQU firmware",
    FirmwareFamily.COMMUNITY_V1: "DragonPWR community firmware",
}

FAMILIES_WITH_READINGS = frozenset(
    {FirmwareFamily.V2, FirmwareFamily.STOCK_V1, FirmwareFamily.COMMUNITY_V1}
)


@dataclass(frozen=True)
class DetectedFirmware:
    family: FirmwareFamily
    # As the device reported it; empty when it did not say.
    version: str = ""
    # False for a build of a family this plugin cannot read (DragonPWR on the V2's hardware).
    readable: bool = True
    native_identity: DragonPwrIdentity | None = None

    def name(self) -> str:
        return FAMILY_NAMES[self.family]

    def has_readings(self) -> bool:
        return self.family in FAMILIES_WITH_READINGS and self.readable


def v2_at(address: PwrAddress) -> DetectedFirmware | None:
    device_info = get_json_object(address, "/device-info")
    if device_info is None or device_info.get("model") != V2_MODEL:
        return None
    return DetectedFirmware(FirmwareFamily.V2, printable_version(device_info.get("fw_version", "")))


def community_v1_at(address: PwrAddress) -> DetectedFirmware | None:
    _, firmware = probe_community_v1(address)
    return firmware


def probe_community_v1(address: PwrAddress) -> tuple[int, DetectedFirmware | None]:
    status, info = get_json_response(address, DRAGONPWR_INFO_PATH)
    identity = None if info is None else dragonpwr_identity_in(info)
    if identity is None:
        return status, None
    return status, DetectedFirmware(
        FirmwareFamily.COMMUNITY_V1, identity.version, identity.readable, identity
    )


def stock_v1_at(address: PwrAddress) -> DetectedFirmware | None:
    state = get_json_object(address, "/get_state")
    if state is None or "fw_version" not in state:
        return None
    return DetectedFirmware(FirmwareFamily.STOCK_V1, printable_version(state["fw_version"]))


DETECTORS_IN_ORDER: tuple[Callable[[PwrAddress], DetectedFirmware | None], ...] = (
    v2_at,
    community_v1_at,
    stock_v1_at,
)


def detect_firmware(address: PwrAddress) -> DetectedFirmware | None:
    """The first family that recognizes itself, or None.

    Raises DeviceUnreachableError when nothing answers at all.
    """
    for detector in DETECTORS_IN_ORDER:
        detected = detector(address)
        if detected is not None:
            return detected
    return None
