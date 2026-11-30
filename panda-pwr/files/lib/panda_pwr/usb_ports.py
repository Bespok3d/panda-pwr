# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The USB ports, and every command this plugin sends to a Panda PWR (DESIGN.md 4, milestone 2).

All of them are built here, from closed tables: a port the plugin knows maps to the one key that
switches it on a V2, or the one form field that switches it on a V1. **The main output has no
entry and no function here can name it**: the hazard in DESIGN.md 2. Moonraker shows two devices
whatever the model (Mauricio's choice, 2026-11-26): on a V1, USB-A is its only port, and USB-C
does not exist.
"""

from __future__ import annotations

import json
from enum import Enum

from panda_pwr.firmware import FirmwareFamily


class UsbPortName(Enum):
    USB_A = "usb-a"
    USB_C = "usb-c"


# The V2 takes a partial `pwr_info` over its WebSocket (measured 2026-11-26 from its own page).
V2_SWITCH_KEYS = {UsbPortName.USB_A: "sw_usba", UsbPortName.USB_C: "sw_usbc"}
# A stock V1 takes `POST /set` with a form field (BIQU's pwr_api.md; read, not yet measured).
STOCK_V1_SWITCH_FIELDS = {UsbPortName.USB_A: "usb"}

# Where each port's state is found in a reading, by the labels protocols.py gives them.
READING_LABELS = {
    FirmwareFamily.V2: {UsbPortName.USB_A: "USB-A", UsbPortName.USB_C: "USB-C"},
    FirmwareFamily.STOCK_V1: {UsbPortName.USB_A: "USB"},
    FirmwareFamily.COMMUNITY_V1: {UsbPortName.USB_A: "USB"},
}


def v2_usb_command(port: UsbPortName, switched_on: bool) -> str:
    return json.dumps({"pwr_info": {V2_SWITCH_KEYS[port]: int(switched_on)}})


def stock_v1_usb_form(port: UsbPortName, switched_on: bool) -> str:
    return f"{STOCK_V1_SWITCH_FIELDS[port]}={int(switched_on)}"


def can_switch(family: FirmwareFamily) -> bool:
    """The family has a USB command; native identity is checked separately."""
    return family in READING_LABELS


def reading_label(family: FirmwareFamily, port: UsbPortName) -> str | None:
    """The port's label in this family's readings, or None when this model has no such port."""
    return READING_LABELS.get(family, {}).get(port)
