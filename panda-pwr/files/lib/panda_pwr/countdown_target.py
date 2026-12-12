# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Which Panda PWR a countdown was armed on, kept until that same one shows it stopped.

The address and the model, and for a V2 the hash of its own uuid and MAC (v2_identity.py), the one
identity a V2 gives. A stock V1 gives none, so its address and model stand for it. A cancel is only
sent to, and only confirmed by, the same target, so another Panda PWR answering "stopped" after an
address change never clears what is owed to the first (Daniel's second review of 0.2.0).
"""

from __future__ import annotations

from dataclasses import dataclass

from panda_pwr.countdown_refusal import CountdownRefusedError
from panda_pwr.device_http import REQUEST_TIMEOUT_SECONDS, DeviceUnreachableError
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.monitor import PwrMonitor
from panda_pwr.v2_identity import v2_identity


@dataclass(frozen=True)
class CountdownTarget:
    address: str
    family: str
    # "" where the model gives no identity of its own (a stock V1).
    identity: str = ""


def followed_target(
    monitor: PwrMonitor, timeout_seconds: float = REQUEST_TIMEOUT_SECONDS
) -> CountdownTarget:
    address = monitor.following_address()
    firmware = monitor.snapshot().firmware
    if address is None or firmware is None:
        raise CountdownRefusedError("no Panda PWR is being followed")
    if firmware.family != FirmwareFamily.V2:
        return CountdownTarget(address.for_display(), firmware.family.value)
    try:
        identity = v2_identity(address, timeout_seconds)
    except DeviceUnreachableError as failure:
        unknown = f"the Panda PWR did not say which one it is ({failure})"
        raise CountdownRefusedError(unknown) from None
    if identity is None:
        raise CountdownRefusedError("the Panda PWR did not say which one it is")
    return CountdownTarget(address.for_display(), firmware.family.value, identity)


def refuse_another_target(
    monitor: PwrMonitor, expected: CountdownTarget | None, timeout_seconds: float
) -> None:
    if expected is None or followed_target(monitor, timeout_seconds) == expected:
        return
    raise CountdownRefusedError(
        f"the countdown was armed on the Panda PWR at {expected.address}, which this plugin no "
        "longer follows; it is cancelled only there"
    )
