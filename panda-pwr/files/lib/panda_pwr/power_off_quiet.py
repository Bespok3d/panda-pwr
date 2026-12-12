# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""When the printer is quiet enough to be switched off (DESIGN.md 5, steps 3, 4 and 7): nothing
prints, Klipper is idle, no heater has a target and every heater is below the setting. Checked
before arming, on the tick that arms, and on every tick of the countdown."""

from __future__ import annotations

from panda_pwr.moonraker_reads import PrinterState
from panda_pwr.power_off_phases import PRINTING_STATES
from panda_pwr.power_off_settings import PowerOffSettings

NEW_PRINT = "A print started, so the printer stays on."


def quiet_enough(printer: PrinterState, settings: PowerOffSettings) -> bool:
    return (
        printer.print_state not in PRINTING_STATES
        and not printer.klipper_busy
        and not printer.heater_targeted()
        and printer.hottest_heater() < settings.cool_below_c
    )
