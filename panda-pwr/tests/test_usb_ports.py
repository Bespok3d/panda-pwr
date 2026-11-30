# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The only commands the plugin sends: one USB port each, never the main output."""

from __future__ import annotations

import json

import pytest
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.usb_ports import (
    STOCK_V1_SWITCH_FIELDS,
    UsbPortName,
    can_switch,
    reading_label,
    stock_v1_usb_form,
    v2_usb_command,
)

V2_USB_KEYS = {"sw_usba", "sw_usbc"}


@pytest.mark.parametrize("port", list(UsbPortName))
@pytest.mark.parametrize("switched_on", [True, False])
def test_a_v2_command_names_one_usb_key_and_nothing_else(
    port: UsbPortName, switched_on: bool
) -> None:
    command = json.loads(v2_usb_command(port, switched_on))
    assert list(command) == ["pwr_info"]
    assert set(command["pwr_info"]) <= V2_USB_KEYS
    assert list(command["pwr_info"].values()) == [int(switched_on)]
    assert "sw_power" not in v2_usb_command(port, switched_on)


def test_the_exact_v2_commands_match_what_its_own_page_sends() -> None:
    # Measured 2026-11-26: the V2's page sent {"pwr_info":{"sw_usba":0}} to switch USB-A off.
    assert json.loads(v2_usb_command(UsbPortName.USB_A, False)) == {"pwr_info": {"sw_usba": 0}}
    assert json.loads(v2_usb_command(UsbPortName.USB_C, True)) == {"pwr_info": {"sw_usbc": 1}}


def test_a_stock_v1_form_switches_its_usb_port_only() -> None:
    assert stock_v1_usb_form(UsbPortName.USB_A, True) == "usb=1"
    assert stock_v1_usb_form(UsbPortName.USB_A, False) == "usb=0"
    assert set(STOCK_V1_SWITCH_FIELDS.values()) == {"usb"}


def test_v1_usb_a_switching_and_port_availability() -> None:
    assert can_switch(FirmwareFamily.COMMUNITY_V1)
    assert can_switch(FirmwareFamily.STOCK_V1) and can_switch(FirmwareFamily.V2)
    assert reading_label(FirmwareFamily.STOCK_V1, UsbPortName.USB_A) == "USB"
    assert reading_label(FirmwareFamily.STOCK_V1, UsbPortName.USB_C) is None
    assert reading_label(FirmwareFamily.COMMUNITY_V1, UsbPortName.USB_A) == "USB"
    assert reading_label(FirmwareFamily.COMMUNITY_V1, UsbPortName.USB_C) is None
    assert reading_label(FirmwareFamily.V2, UsbPortName.USB_C) == "USB-C"
