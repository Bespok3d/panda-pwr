# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the start-up check says on the page (power_off_startup.py). Our sentences, never the
device's."""

from __future__ import annotations

NOT_READ_AT_START = (
    "The Panda PWR could not be read at start, so a countdown left running on it could not be "
    "checked."
)
LEFT_RUNNING = "A countdown was running on the Panda PWR at start and was cancelled."
NOT_CANCELLED = (
    "A countdown was running on the Panda PWR at start and cancelling it is not confirmed yet: the "
    "printer may switch off. Trying again."
)
NOT_READ_OWED = (
    "The Panda PWR could not be read at start, and the last power-off may still be counting down: "
    "cancelling it as soon as the Panda PWR answers."
)
NOT_ON_TARGET = (
    "The last power-off may still be counting down on the Panda PWR it was armed on, which this "
    "plugin does not follow now or could not recognise: cancelling it there as soon as it can."
)
OURS_TURNED_OFF = (
    "The countdown the last power-off armed was still running at start and Power off after print "
    "is turned off now, so it was cancelled."
)
RESUMED = "Finishing a power-off a power cut interrupted."
ENDED_WHILE_AWAY = (
    "The countdown armed after the last print had ended when the plugin started again: the Panda "
    "PWR switched the printer off, or it was stopped on the device."
)
