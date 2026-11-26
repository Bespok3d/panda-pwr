# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Each firmware's answer turned into one reading, and nothing else kept from it."""

from __future__ import annotations

import json

from fake_devices import FAKE_SECRETS, STOCK_V1_ELE_DATA, v2_first_message, v2_push
from panda_pwr.protocols import printable_version, stock_v1_reading_from, v2_update_from
from panda_pwr.readings import UsbPort


def test_the_v2_s_first_message_gives_its_reading_and_version_and_nothing_else() -> None:
    update = v2_update_from(v2_first_message(), received_at=12.0)
    assert update.firmware_version == "V1.0.0"
    assert update.reading is not None
    assert update.reading.voltage_volts == 231.0
    assert update.reading.main_output_on is True
    assert update.reading.usb_ports == (UsbPort("USB-A", True), UsbPort("USB-C", False))
    assert update.reading.received_at == 12.0
    kept = repr(update)
    assert [secret for secret in FAKE_SECRETS if secret in kept] == []


def test_a_v2_push_gives_a_reading_without_a_version() -> None:
    update = v2_update_from(v2_push(230.5, 120.4), received_at=1.0)
    assert update.firmware_version is None
    assert update.reading is not None
    assert update.reading.power_watts == 120.4
    assert update.reading.energy_unit_confirmed is True


def test_a_v2_message_missing_a_reading_gives_no_reading_rather_than_a_zero() -> None:
    message = json.loads(v2_push(230.5, 120.4))
    del message["pwr_info"]["voltage"]
    assert v2_update_from(json.dumps(message), received_at=1.0).reading is None


def test_what_is_not_a_v2_message_gives_nothing() -> None:
    for message_text in ("not json", "[1, 2]", '{"pwr_info": "on"}', "{}"):
        update = v2_update_from(message_text, received_at=1.0)
        assert update.reading is None and update.firmware_version is None, message_text


def test_a_stock_v1_reading_takes_its_mixed_types() -> None:
    reading = stock_v1_reading_from({**STOCK_V1_ELE_DATA, "voltage": "118.4"}, received_at=3.0)
    assert reading is not None
    assert reading.voltage_volts == 118.4
    assert reading.energy_kwh == 0.242313
    assert reading.energy_unit_confirmed is False
    assert reading.main_output_on is True
    assert reading.usb_ports == (UsbPort("USB", False),)


def test_a_stock_v1_answer_without_readings_gives_none() -> None:
    assert stock_v1_reading_from({"power_state": 1}, received_at=3.0) is None
    assert stock_v1_reading_from({**STOCK_V1_ELE_DATA, "power": True}, received_at=3.0) is None


def test_a_reported_version_is_cut_short_and_printable() -> None:
    assert printable_version("V1\n\x1b[2J.0") == "V1[2J.0"
    assert len(printable_version("V" * 500)) == 40
