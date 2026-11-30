# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""DragonPWR, the community firmware for the Panda PWR V1, read through its own API (DESIGN.md 3.1
and 10). No sockets here.

From Daniel's source review (2026-11-27, DragonPWR at f87ee2b) and his simulator `dragon-pwr-sim`:

- `GET /api/v2/info` names the product (`dragonpwr`), its `version` and its `capabilities`.
  Anything that does not name itself `dragonpwr` is not taken for it.
- `GET /api/v2/state` carries `outputs` (`mains`, `usb1`, booleans) and a `meter` whose quantities
  may each be null, with a `status` and `reasons`. Its `/update_ele_data` answers compatibility
  zeros, never read here.

Only a meter whose status is `fresh` is read; a null stays missing, never becomes a zero, and a
negative power is kept. The reasons are the device's codes, so only known codes are turned into
our sentences; anything else is "not measured". The switches do not depend on the meter.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from panda_pwr.native_validation import MAX_IDENTITY_LENGTH, printable_nonspace
from panda_pwr.protocols import printable_version
from panda_pwr.readings import PowerReading, UsbPort

DRAGONPWR_INFO_PATH = "/api/v2/info"
DRAGONPWR_STATE_PATH = "/api/v2/state"
DRAGONPWR_PRODUCT = "dragonpwr"
# Polled, and on the V1's hardware (which advertises its mains switch; the plugin never uses it).
# DragonPWR on the V2's hardware advertises polling alone and has no meter or outputs to read.
CAPABILITIES_TO_READ = frozenset({"polling", "power_switch"})
FRESH = "fresh"
QUANTITY_KEYS = {"voltage": "voltage", "current": "current", "power": "power", "energy": "energy"}

REASON_SENTENCES = {
    "parun_disabled": "power metering is switched off on the Panda PWR",
    "not_implemented": "this firmware does not count it yet",
    "stale": "the meter's last value is too old",
    "invalid": "the meter's value was not valid",
    "unavailable": "the meter is not available",
}
NOT_MEASURED = "not measured"


@dataclass(frozen=True)
class DragonPwrIdentity:
    version: str
    readable: bool
    device_id: str | None = None
    boot_id: str | None = None
    usb_switch: bool = False

    def can_switch_usb(self) -> bool:
        return self.readable and self.usb_switch and bool(self.device_id and self.boot_id)

    def matches_state(self, state: dict[str, Any]) -> bool:
        return bool(self.device_id and self.boot_id) and (
            state.get("device_id"), state.get("boot_id")
        ) == (self.device_id, self.boot_id)


def identity_value(value: Any) -> str | None:
    if isinstance(value, str) and printable_nonspace(value, MAX_IDENTITY_LENGTH):
        return value
    return None


def dragonpwr_identity_in(info: dict[str, Any]) -> DragonPwrIdentity | None:
    if info.get("product") != DRAGONPWR_PRODUCT:
        return None
    capabilities = info.get("capabilities")
    advertised = {str(name) for name in capabilities} if isinstance(capabilities, list) else set()
    return DragonPwrIdentity(
        version=printable_version(info.get("version", "")),
        readable=CAPABILITIES_TO_READ <= advertised,
        device_id=identity_value(info.get("device_id")),
        boot_id=identity_value(info.get("boot_id")),
        usb_switch="usb_switch" in advertised and "experimental_power" not in advertised,
    )


def measured_number(value: Any) -> float | None:
    """A number the meter gave, or None: never a boolean, a string or anything not finite."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def reason_sentence(meter: dict[str, Any], quantity: str) -> str:
    status = meter.get("status")
    if status != FRESH:
        return REASON_SENTENCES.get(str(status), NOT_MEASURED)
    reasons = meter.get("reasons")
    code = reasons.get(quantity) if isinstance(reasons, dict) else None
    return REASON_SENTENCES.get(str(code), NOT_MEASURED)


def meter_values(meter: dict[str, Any]) -> dict[str, float | None]:
    if meter.get("status") != FRESH:
        return dict.fromkeys(QUANTITY_KEYS)
    return {quantity: measured_number(meter.get(key)) for quantity, key in QUANTITY_KEYS.items()}


def dragonpwr_reading_from(state: dict[str, Any], received_at: float) -> PowerReading | None:
    """None when the answer has no mains state; a missing meter leaves every quantity missing."""
    outputs = state.get("outputs")
    mains = outputs.get("mains") if isinstance(outputs, dict) else None
    if not isinstance(outputs, dict) or not isinstance(mains, bool):
        return None
    usb = outputs.get("usb1")
    reported_meter = state.get("meter")
    meter: dict[str, Any] = reported_meter if isinstance(reported_meter, dict) else {}
    values = meter_values(meter)
    return PowerReading(
        voltage_volts=values["voltage"],
        current_amps=values["current"],
        power_watts=values["power"],
        energy_kwh=values["energy"],
        energy_unit_confirmed=False,
        main_output_on=mains,
        usb_ports=(UsbPort("USB", usb),) if isinstance(usb, bool) else (),
        received_at=received_at,
        missing=tuple(
            (quantity, reason_sentence(meter, quantity))
            for quantity, value in values.items()
            if value is None
        ),
    )
