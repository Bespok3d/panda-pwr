# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What recognizing a Panda PWR gives: a follower to run, or the state to show instead."""

from __future__ import annotations

from dataclasses import dataclass

from panda_pwr.firmware import DetectedFirmware
from panda_pwr.followers import Follower
from panda_pwr.monitor_state import ConnectionState


@dataclass(frozen=True)
class Recognition:
    firmware: DetectedFirmware | None
    # Readable DragonPWR is handed to the monitor's serialized native follower instead.
    follower: Follower | None = None
    # When there is no follower: what the page shows instead, and our sentence for it.
    blocked_state: ConnectionState | None = None
    problem: str | None = None
