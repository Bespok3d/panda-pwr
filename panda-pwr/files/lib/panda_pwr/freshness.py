# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""How long a reading counts as current: the measurement's freshness, kept apart from whether the
connection is alive (the monitor's state), as Daniel asked (2026-11-28).

A stock V1 and DragonPWR are asked every 5 s, so a reading older than 30 s means the asking failed.
A V2 pushes only when a value changes, and an idle one was quiet for up to 56 s (measured
2026-11-28), so its last value stays the current one for longer: 120 s, about twice that. Its
connection's liveness comes from TCP keepalive (`tcp_keepalive.py`), and past 120 s without a
message the connection is opened again anyway (`readers.py`).

A reading is current when it is fresh and, for a V2, its connection is alive: a V2's last value is
known to be its latest only while it could still push a change. A polled reading's age already says
when the asking stopped. (0.0.15 as first built kept a lost V2's last value current for 2 minutes,
seen on his U1 on 2026-11-28; fixed in a second commit of 0.0.15, before its release.)
"""

from __future__ import annotations

from panda_pwr.firmware import DetectedFirmware, FirmwareFamily
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot

POLLED_STALE_AFTER_SECONDS = 30.0
V2_STALE_AFTER_SECONDS = 120.0

STALE_AFTER_SECONDS_BY_FAMILY = {FirmwareFamily.V2: V2_STALE_AFTER_SECONDS}
PUSHING_FAMILIES = frozenset({FirmwareFamily.V2})


def stale_after_seconds(firmware: DetectedFirmware | None) -> float:
    if firmware is None:
        return POLLED_STALE_AFTER_SECONDS
    return STALE_AFTER_SECONDS_BY_FAMILY.get(firmware.family, POLLED_STALE_AFTER_SECONDS)


def reading_is_current(snapshot: MonitorSnapshot, now: float) -> bool:
    reading = snapshot.reading
    if reading is None or now - reading.received_at > stale_after_seconds(snapshot.firmware):
        return False
    return snapshot.state == ConnectionState.READING or not pushes_readings(snapshot.firmware)


def pushes_readings(firmware: DetectedFirmware | None) -> bool:
    return firmware is not None and firmware.family in PUSHING_FAMILIES
