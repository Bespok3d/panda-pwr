# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What each firmware family's answer means, as data. No sockets here.

The V2 (DESIGN.md 3.2) pushes JSON over its WebSocket. Its first message is a full state dump that
carries the person's Wi-Fi password, the setup hotspot's password and the MQTT broker's password in
plain text. **Only `pwr_info` and `settings.fw_version` are taken from any message**; the parsed
message is never stored, logged or returned, and goes out of scope when the function returns.

A stock V1 (DESIGN.md 3.1) answers `GET /update_ele_data` with its readings.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import Any

from panda_pwr.countdown_reading import (
    STOCK_V1_COUNTDOWN_KEYS,
    V2_COUNTDOWN_KEYS,
    CountdownKeys,
    countdown_in,
)
from panda_pwr.readings import PowerReading, ReadingKeys, reading_from

V2_READING_KEYS = ReadingKeys(
    voltage="voltage",
    current="current",
    power="power",
    energy="eng_usage",
    main_output="sw_power",
    usb_ports=(("USB-A", "sw_usba"), ("USB-C", "sw_usbc")),
    energy_unit_confirmed=True,
)

STOCK_V1_READING_KEYS = ReadingKeys(
    voltage="voltage",
    current="current",
    power="power",
    energy="ele",
    main_output="power_state",
    usb_ports=(("USB", "usb_state"),),
    energy_unit_confirmed=False,
)

STOCK_V1_READINGS_PATH = "/update_ele_data"
V2_WEBSOCKET_PATH = "/ws"
MAXIMUM_VERSION_LENGTH = 40


@dataclass(frozen=True)
class V2Update:
    """The two things kept from a V2 message. Either may be absent."""

    reading: PowerReading | None = None
    firmware_version: str | None = None


NOTHING_KEPT = V2Update()


def v2_update_from(message_text: str, received_at: float) -> V2Update:
    try:
        message = json.loads(message_text)
    except ValueError:
        return NOTHING_KEPT
    if not isinstance(message, dict):
        return NOTHING_KEPT
    return V2Update(
        reading=v2_reading_in(message.get("pwr_info"), received_at),
        firmware_version=v2_firmware_version_in(message.get("settings")),
    )


def v2_reading_in(pwr_info: Any, received_at: float) -> PowerReading | None:
    if not isinstance(pwr_info, dict):
        return None
    reading = reading_from(pwr_info, V2_READING_KEYS, received_at)
    return with_countdown(reading, pwr_info, V2_COUNTDOWN_KEYS)


def v2_firmware_version_in(settings: Any) -> str | None:
    if not isinstance(settings, dict) or "fw_version" not in settings:
        return None
    return printable_version(settings["fw_version"])


def stock_v1_reading_from(ele_data: dict[str, Any], received_at: float) -> PowerReading | None:
    reading = reading_from(ele_data, STOCK_V1_READING_KEYS, received_at)
    return with_countdown(reading, ele_data, STOCK_V1_COUNTDOWN_KEYS)


def with_countdown(
    reading: PowerReading | None, source: dict[str, Any], keys: CountdownKeys
) -> PowerReading | None:
    return None if reading is None else replace(reading, countdown=countdown_in(source, keys))


def printable_version(reported: Any) -> str:
    """A device's version string, cut short and stripped of anything unprintable."""
    return "".join(character for character in str(reported) if character.isprintable())[
        :MAXIMUM_VERSION_LENGTH
    ]
