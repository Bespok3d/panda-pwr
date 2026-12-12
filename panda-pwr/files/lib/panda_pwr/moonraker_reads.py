# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the power-off needs from the printer, read from Moonraker on loopback. Read-only.

`print_stats.state` says whether a print runs or just ended; `idle_timeout.state` is `Printing` for
any G-code activity, a calibration started by hand included, which `print_stats` does not see
(Print Scheduler learned both are needed). The heaters are whatever Moonraker lists in
`heaters.available_heaters`: the extruders and the bed on a U1, anything else on another printer,
each with its temperature and target. Anything missing, unknown or not a real number is refused
rather than taken for cool or idle.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

DEFAULT_MOONRAKER_URL = "http://127.0.0.1:7125"
READ_TIMEOUT_SECONDS = 5.0
KLIPPER_BUSY = "Printing"
# Read closed (Daniel's review of 0.2.0): a state not in these lists is refused, never taken for
# idle. Klipper's `idle_timeout` states and `print_stats` states.
KLIPPER_ACTIVITIES = frozenset({"Idle", "Ready", KLIPPER_BUSY})
PRINT_STATES = frozenset({"standby", "printing", "paused", "complete", "cancelled", "error"})


class MoonrakerUnavailableError(Exception):
    """Moonraker, or Klipper behind it, did not answer usefully. The message is ours."""


@dataclass(frozen=True)
class HeaterReading:
    temperature: float
    target: float


@dataclass(frozen=True)
class PrinterState:
    print_state: str
    klipper_busy: bool
    heaters: tuple[HeaterReading, ...]

    def hottest_heater(self) -> float:
        return max(heater.temperature for heater in self.heaters)

    def heater_targeted(self) -> bool:
        return any(heater.target > 0 for heater in self.heaters)


def read_printer_state(moonraker_url: str) -> PrinterState:
    heaters = query_objects(moonraker_url, ["heaters"]).get("heaters") or {}
    listed = heaters.get("available_heaters") if isinstance(heaters, dict) else None
    names = listed if isinstance(listed, list) else []
    if not all(isinstance(name, str) for name in names):
        raise MoonrakerUnavailableError("Moonraker's heater list could not be read")
    status = query_objects(moonraker_url, ["print_stats", "idle_timeout", *names])
    return printer_state_from(status, names)


def printer_state_from(status: dict[str, Any], heater_names: list[str]) -> PrinterState:
    if not heater_names:
        raise MoonrakerUnavailableError("Moonraker listed no heaters, so none could be checked")
    print_state = field_in(status, "print_stats", "state")
    activity = field_in(status, "idle_timeout", "state")
    if print_state not in PRINT_STATES or activity not in KLIPPER_ACTIVITIES:
        raise MoonrakerUnavailableError("Moonraker reported a state this plugin does not know")
    return PrinterState(
        print_state=str(print_state),
        klipper_busy=activity == KLIPPER_BUSY,
        heaters=tuple(heater_in(status, name) for name in heater_names),
    )


def field_in(status: dict[str, Any], object_name: str, field: str) -> object:
    found = status.get(object_name)
    return found.get(field) if isinstance(found, dict) else None


def heater_in(status: dict[str, Any], name: str) -> HeaterReading:
    temperature = real_number(field_in(status, name, "temperature"))
    target = real_number(field_in(status, name, "target"))
    if temperature is None or target is None:
        raise MoonrakerUnavailableError(f"Moonraker did not report {name}'s temperature and target")
    return HeaterReading(temperature, target)


def real_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value) if math.isfinite(value) else None


def query_objects(moonraker_url: str, objects: list[str]) -> dict[str, Any]:
    target = f"{moonraker_url}/printer/objects/query?" + "&".join(quote(name) for name in objects)
    try:
        with urlopen(target, timeout=READ_TIMEOUT_SECONDS) as response:  # noqa: S310  loopback
            answer = json.loads(response.read())
    except (OSError, URLError, ValueError) as failure:
        raise MoonrakerUnavailableError(f"Moonraker could not be read ({failure})") from failure
    status = (answer.get("result") or {}).get("status") if isinstance(answer, dict) else None
    if not isinstance(status, dict):
        raise MoonrakerUnavailableError("Moonraker answered, but not with the printer's state")
    return status
