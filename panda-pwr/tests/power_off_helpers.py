# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A power-off after a print against pretend devices: a Panda PWR, a Moonraker, the monitor
following the one and the sequence reading the other, stepped by hand so each test is exact."""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fake_devices import pretend_v2, v2_pwr_info
from monitor_helpers import SWITCHING_TIMING, monitoring, snapshot_when
from panda_pwr.monitor import PwrMonitor
from panda_pwr.power_off_phases import Phase, PowerOffTiming, SequenceState
from panda_pwr.power_off_sequence import PowerOffSequence
from pretend_moonraker import PretendMoonraker, moonraker_running
from pretend_pwr import PretendPwr, running

FAST_POWER_OFF = PowerOffTiming(
    tick_seconds=0.05, cooling_cap_seconds=0.5, startup_wait_seconds=2.0, confirm_seconds=2.0
)


@dataclass
class PowerOffRig:
    device: PretendPwr
    moonraker: PretendMoonraker
    monitor: PwrMonitor
    sequence: PowerOffSequence
    settings: Path
    record: Path

    def write_settings(self, **values: Any) -> None:
        document = {"PANDA_PWR_HOST": f"127.0.0.1:{self.device.port}", **values}
        self.settings.write_text(json.dumps(document), encoding="utf-8")


def turned_on(**values: Any) -> dict[str, Any]:
    return {"POWER_OFF_AFTER_PRINT": "true", "POWER_OFF_GRACE_MINUTES": 0, **values}


@contextmanager
def power_off_rig(
    tmp_path: Path, device: PretendPwr, moonraker: PretendMoonraker, settings: dict[str, Any]
) -> Iterator[PowerOffRig]:
    settings_path = tmp_path / "user_vars.json"
    record = tmp_path / "power-off.json"
    with running(device), moonraker_running(moonraker):
        document = {"PANDA_PWR_HOST": f"127.0.0.1:{device.port}", **settings}
        settings_path.write_text(json.dumps(document), encoding="utf-8")
        with monitoring(settings_path, SWITCHING_TIMING) as monitor:
            snapshot_when(monitor, lambda seen: seen.reading is not None)
            sequence = PowerOffSequence(
                monitor, settings_path, record, moonraker.url, FAST_POWER_OFF
            )
            yield PowerOffRig(device, moonraker, monitor, sequence, settings_path, record)


def tick_until(
    sequence: PowerOffSequence, condition: Callable[[SequenceState], bool], ticks: int = 100
) -> SequenceState:
    for _ in range(ticks):
        sequence.tick()
        if condition(sequence.state()):
            return sequence.state()
        time.sleep(0.02)
    raise AssertionError(f"never reached; last: {sequence.state()}")


def counting_v2(remaining_seconds: int = 45) -> PretendPwr:
    """A V2 whose countdown is already running when the plugin first reads it."""
    counting = {
        **v2_pwr_info(230.5, 120.4), "countdown_config": 1, "sw_auto_power_off": 1,
        "countdown_target_s": 60, "countdown_current_s": remaining_seconds,
    }
    device = pretend_v2([("text", json.dumps({"pwr_info": counting}))])
    device.v2_pwr_info = dict(counting)
    return device


def countdown_commands_sent(device: PretendPwr) -> list[str]:
    return [text for text in device.client_texts if "countdown" in text]


def device_counting(device: PretendPwr) -> bool:
    return device.v2_pwr_info is not None and device.v2_pwr_info["countdown_config"] == 1


def print_ends(rig: PowerOffRig) -> None:
    rig.moonraker.print_state = "printing"
    tick_until(rig.sequence, lambda state: state.phase == Phase.WATCHING)
    tick_until(rig.sequence, lambda state: state.last_print_state == "printing")
    rig.moonraker.print_state = "complete"


def follow(rig: PowerOffRig, device: PretendPwr, **settings: Any) -> None:
    address = f"127.0.0.1:{device.port}"
    rig.settings.write_text(json.dumps({"PANDA_PWR_HOST": address, **settings}), encoding="utf-8")
    snapshot_when(
        rig.monitor,
        lambda seen: seen.address == address and seen.reading is not None,
    )
