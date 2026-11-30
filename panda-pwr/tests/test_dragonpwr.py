# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""DragonPWR's answers turned into readings (dragonpwr.py): a missing value stays missing."""

from __future__ import annotations

from typing import Any

import pytest
from fake_devices import (
    DRAGONPWR_PARTIAL_METER,
    DRAGONPWR_V1_CAPABILITIES,
    dragonpwr_info,
    dragonpwr_state,
)
from panda_pwr.dragonpwr import NOT_MEASURED, dragonpwr_identity_in, dragonpwr_reading_from
from panda_pwr.readings import UsbPort

FULL_METER = {**DRAGONPWR_PARTIAL_METER, "power": 12.0, "frequency": 60.0,
              "reasons": {"energy": "not_implemented"}}


def read(meter: dict[str, Any] | None) -> Any:
    reading = dragonpwr_reading_from(dragonpwr_state(meter), received_at=1.0)
    assert reading is not None
    return reading


def test_a_partial_meter_keeps_what_it_measured_and_says_why_the_rest_is_missing() -> None:
    reading = read(DRAGONPWR_PARTIAL_METER)
    assert (reading.voltage_volts, reading.current_amps) == (118.0, 0.15)
    assert reading.power_watts is None and reading.energy_kwh is None
    assert dict(reading.missing) == {
        "power": "power metering is switched off on the Panda PWR",
        "energy": "this firmware does not count it yet",
    }
    assert reading.main_output_on is True
    assert reading.usb_ports == (UsbPort("USB", False),)
    assert reading.energy_unit_confirmed is False


def test_a_zero_is_a_measurement_and_a_negative_power_is_kept() -> None:
    assert read({**FULL_METER, "power": 0.0, "current": 0.0}).power_watts == 0.0
    assert read({**FULL_METER, "power": -12.0}).power_watts == -12.0


@pytest.mark.parametrize("status", ["stale", "invalid", "unavailable", "something-new"])
def test_a_meter_that_is_not_fresh_gives_no_values_but_the_switches_stay(status: str) -> None:
    reading = read({**FULL_METER, "status": status})
    assert reading.voltage_volts is None and reading.power_watts is None
    missing = {quantity for quantity, _ in reading.missing}
    assert missing == {"voltage", "current", "power", "energy"}
    assert reading.main_output_on is True


def test_a_reason_we_do_not_know_is_never_repeated_as_the_device_wrote_it() -> None:
    meter = {**DRAGONPWR_PARTIAL_METER, "reasons": {"power": "<script>anything</script>"}}
    assert dict(read(meter).missing)["power"] == NOT_MEASURED


@pytest.mark.parametrize("value", [True, "12.0", float("nan"), float("inf"), [12]])
def test_only_finite_numbers_count_as_measured(value: object) -> None:
    assert read({**FULL_METER, "power": value}).power_watts is None


def test_no_mains_state_is_no_reading() -> None:
    state = {**dragonpwr_state(FULL_METER), "outputs": {"mains": None, "usb1": None}}
    assert dragonpwr_reading_from(state, received_at=1.0) is None


def test_the_identity_keeps_the_version_and_reads_only_the_v1_build() -> None:
    v1_build = dragonpwr_identity_in(dragonpwr_info(DRAGONPWR_V1_CAPABILITIES))
    other_build = dragonpwr_identity_in(dragonpwr_info(["polling"]))
    assert v1_build is not None and v1_build.version == "0.0.1-synthetic" and v1_build.readable
    assert other_build is not None and not other_build.readable
    assert dragonpwr_identity_in({"product": "pandapwr"}) is None


def test_native_usb_identity_requires_capability_and_session() -> None:
    info = dragonpwr_info(DRAGONPWR_V1_CAPABILITIES)
    identity = dragonpwr_identity_in(info)
    assert identity is not None and identity.can_switch_usb()
    state = dragonpwr_state(None)
    assert identity.matches_state(state)
    assert not identity.matches_state({**state, "boot_id": "other-boot"})
    assert not identity.matches_state({**state, "device_id": "other-device"})
    for changed in (
        {**info, "device_id": None},
        {**info, "boot_id": ""},
        {**info, "capabilities": ["polling", "power_switch"]},
        {**info, "capabilities": [*DRAGONPWR_V1_CAPABILITIES, "experimental_power"]},
    ):
        rejected = dragonpwr_identity_in(changed)
        assert rejected is not None and not rejected.can_switch_usb()
