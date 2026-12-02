# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the power-off needs from the printer, read from Moonraker on loopback. Read-only.

`print_stats.state` says whether a print runs or just ended; `idle_timeout.state` is `Printing` for
any G-code activity, a calibration started by hand included, which `print_stats` does not see
(Print Scheduler learned both are needed). The heaters are whatever Moonraker lists in
`heaters.available_heaters`: the extruders and the bed on a U1, anything else on another printer.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import urlopen

DEFAULT_MOONRAKER_URL = "http://127.0.0.1:7125"
READ_TIMEOUT_SECONDS = 5.0
KLIPPER_BUSY = "Printing"


class MoonrakerUnavailableError(Exception):
    """Moonraker, or Klipper behind it, did not answer usefully. The message is ours."""


@dataclass(frozen=True)
class PrinterState:
    print_state: str
    klipper_busy: bool
    heater_temperatures: tuple[float, ...]

    def hottest_heater(self) -> float | None:
        return max(self.heater_temperatures, default=None)


def read_printer_state(moonraker_url: str) -> PrinterState:
    heaters = query_objects(moonraker_url, ["heaters"]).get("heaters") or {}
    names = [name for name in heaters.get("available_heaters") or [] if isinstance(name, str)]
    status = query_objects(moonraker_url, ["print_stats", "idle_timeout", *names])
    return printer_state_from(status, names)


def printer_state_from(status: dict[str, Any], heater_names: list[str]) -> PrinterState:
    print_state = (status.get("print_stats") or {}).get("state")
    activity = (status.get("idle_timeout") or {}).get("state")
    if not isinstance(print_state, str) or not isinstance(activity, str):
        raise MoonrakerUnavailableError("Moonraker did not report the print's state")
    temperatures = [heater_temperature(status, name) for name in heater_names]
    if None in temperatures:
        raise MoonrakerUnavailableError("Moonraker did not report every heater's temperature")
    return PrinterState(
        print_state=print_state,
        klipper_busy=activity == KLIPPER_BUSY,
        heater_temperatures=tuple(float(value or 0.0) for value in temperatures),
    )


def heater_temperature(status: dict[str, Any], name: str) -> float | None:
    value = (status.get(name) or {}).get("temperature")
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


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
