# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What Moonraker says about the printer, read closed: anything missing, unknown or not a real
number is refused, never taken for cool or idle (Daniel's review of 0.2.0)."""

from __future__ import annotations

import math
from typing import Any

import pytest
from panda_pwr.moonraker_reads import (
    MoonrakerUnavailableError,
    printer_state_from,
    read_printer_state,
)
from pretend_moonraker import PretendMoonraker, moonraker_running

HEATERS = ["extruder", "heater_bed"]


def status(**changes: Any) -> dict[str, Any]:
    document: dict[str, Any] = {
        "print_stats": {"state": "complete"},
        "idle_timeout": {"state": "Ready"},
        "extruder": {"temperature": 31.5, "target": 0.0},
        "heater_bed": {"temperature": 28.0, "target": 0.0},
    }
    document.update(changes)
    return document


def test_a_quiet_printer_is_read() -> None:
    printer = printer_state_from(status(), HEATERS)
    assert printer.print_state == "complete" and not printer.klipper_busy
    assert printer.hottest_heater() == 31.5 and not printer.heater_targeted()


def test_a_heater_with_a_target_is_seen() -> None:
    printer = printer_state_from(status(heater_bed={"temperature": 28.0, "target": 60.0}), HEATERS)
    assert printer.heater_targeted()


@pytest.mark.parametrize(
    "changes",
    [
        {"idle_timeout": {"state": "Sleeping"}},
        {"print_stats": {"state": "shutdown"}},
        {"extruder": {"temperature": math.nan, "target": 0.0}},
        {"extruder": {"temperature": math.inf, "target": 0.0}},
        {"extruder": {"temperature": 31.5}},
        {"heater_bed": {"temperature": 28.0, "target": "0"}},
    ],
)
def test_anything_unknown_or_not_a_real_number_is_refused(changes: dict[str, Any]) -> None:
    with pytest.raises(MoonrakerUnavailableError):
        printer_state_from(status(**changes), HEATERS)


def test_no_heater_list_is_refused_not_taken_for_cool() -> None:
    with pytest.raises(MoonrakerUnavailableError):
        printer_state_from(status(), [])
    moonraker = PretendMoonraker(heaters={})
    with moonraker_running(moonraker), pytest.raises(MoonrakerUnavailableError):
        read_printer_state(moonraker.url)
