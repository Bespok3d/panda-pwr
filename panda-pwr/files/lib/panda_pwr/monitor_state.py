# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the monitor knows at one moment, as plain data the page and `/status` are built from."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from panda_pwr.firmware import DetectedFirmware
from panda_pwr.readings import PowerReading


class ConnectionState(Enum):
    NOT_SET_UP = "not-set-up"
    ADDRESS_UNUSABLE = "address-unusable"
    CONNECTING = "connecting"
    READING = "reading"
    UNREACHABLE = "unreachable"
    NOT_RECOGNIZED = "not-recognized"
    NO_READINGS_FOR_THIS_FIRMWARE = "no-readings-for-this-firmware"
    # A V2 with High Security on: recognized, and nothing shared without a login.
    LOGIN_REQUIRED = "login-required"
    # A V2 that refused the login the plugin keeps: not tried again until a new one is entered.
    LOGIN_REFUSED = "login-refused"


@dataclass(frozen=True)
class MonitorSnapshot:
    state: ConnectionState = ConnectionState.NOT_SET_UP
    address: str | None = None
    firmware: DetectedFirmware | None = None
    reading: PowerReading | None = None
    # A sentence of ours for the page. Never text the device sent.
    problem: str | None = None
