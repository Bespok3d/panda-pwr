# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off after a print, run in its own thread (DESIGN.md 5).

A class because it holds state that changes for as long as the service runs: the phase, and a
cancel asked for on the page. Each tick reads the settings and Moonraker afresh and takes one step.
Any doubt ends toward staying on: the setting turned off, Moonraker not answering, a cancel.
"""

from __future__ import annotations

import threading
import time
from dataclasses import replace
from pathlib import Path

from panda_pwr.monitor import PwrMonitor
from panda_pwr.moonraker_reads import MoonrakerUnavailableError, read_printer_state
from panda_pwr.power_off_endings import cancel_countdown, give_up
from panda_pwr.power_off_phases import (
    CANCELLABLE_PHASES,
    Phase,
    PowerOffTiming,
    SequenceContext,
    SequenceState,
)
from panda_pwr.power_off_record import Outcome
from panda_pwr.power_off_settings import PowerOffSettings, read_power_off_settings
from panda_pwr.power_off_startup import check_at_start
from panda_pwr.power_off_steps import PHASE_STEPS

TURNED_OFF = "Power off after print was turned off in the settings."
CANCELLED_ON_PAGE = "Cancelled on the plugin's page, so the printer stays on."


def next_state(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    cancel_asked: bool,
) -> SequenceState:
    if not settings.turned_on:
        return turned_off(context, state)
    decided = decided_without_the_printer(context, state, settings, cancel_asked)
    if decided is not None:
        return decided
    return step_with_the_printer(context, state, settings)


def decided_without_the_printer(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings,
    cancel_asked: bool,
) -> SequenceState | None:
    """Turned on just now, the start-up check, or a cancel: none of them needs Moonraker."""
    if state.phase == Phase.OFF:
        return SequenceState(Phase.WATCHING)
    if state.phase == Phase.STARTING:
        return check_at_start(context, state, settings)
    if cancel_asked and state.phase in CANCELLABLE_PHASES:
        return end_without_cut(context, state, CANCELLED_ON_PAGE, Outcome.CANCELLED)
    return None


def step_with_the_printer(
    context: SequenceContext, state: SequenceState, settings: PowerOffSettings
) -> SequenceState:
    try:
        printer = read_printer_state(context.moonraker_url)
    except MoonrakerUnavailableError as failure:
        return moonraker_lost(context, state, str(failure))
    return PHASE_STEPS[state.phase](context, state, settings, printer)


def turned_off(context: SequenceContext, state: SequenceState) -> SequenceState:
    if state.phase not in CANCELLABLE_PHASES:
        return replace(state, phase=Phase.OFF, deadline=None)
    ended = end_without_cut(context, state, TURNED_OFF, Outcome.CANCELLED)
    return ended if ended.phase == Phase.COUNTING else replace(ended, phase=Phase.OFF)


def moonraker_lost(context: SequenceContext, state: SequenceState, why: str) -> SequenceState:
    if state.phase not in CANCELLABLE_PHASES:
        return replace(state, last_print_state=None)
    reason = f"{why}, so the printer stays on."
    return end_without_cut(context, state, reason, Outcome.GAVE_UP)


def end_without_cut(
    context: SequenceContext, state: SequenceState, reason: str, outcome: Outcome
) -> SequenceState:
    if state.phase == Phase.COUNTING:
        return cancel_countdown(context, state, reason)
    return give_up(context, state, reason, outcome)


class PowerOffSequence:
    def __init__(
        self,
        monitor: PwrMonitor,
        settings_path: Path | None,
        record_path: Path | None,
        moonraker_url: str,
        timing: PowerOffTiming | None = None,
    ) -> None:
        self.timing = timing or PowerOffTiming()
        self.context = SequenceContext(monitor, record_path, moonraker_url, self.timing)
        self.settings_path = settings_path
        self._changed = threading.Condition()
        self._state = SequenceState(
            Phase.STARTING, deadline=time.monotonic() + self.timing.startup_wait_seconds
        )
        self._ticks = 0
        self._cancel_asked = threading.Event()
        self._wake = threading.Event()
        self._stopping = threading.Event()

    def state(self) -> SequenceState:
        with self._changed:
            return self._state

    def run(self) -> None:
        while not self._stopping.is_set():
            self.tick()
            self._wake.wait(self.timing.tick_seconds)
            self._wake.clear()

    def stop(self) -> None:
        self._stopping.set()
        self._wake.set()

    def tick(self) -> None:
        settings = read_power_off_settings(self.settings_path)
        cancel_asked = self._cancel_asked.is_set()
        self._cancel_asked.clear()
        after = next_state(self.context, self.state(), settings, cancel_asked)
        with self._changed:
            self._state, self._ticks = after, self._ticks + 1
            self._changed.notify_all()

    def cancel_from_page(self, wait_seconds: float) -> SequenceState:
        """Ask for a cancel and wait for the tick that takes it, up to `wait_seconds`."""
        with self._changed:
            asked_at_tick = self._ticks
        self._cancel_asked.set()
        self._wake.set()
        with self._changed:
            self._changed.wait_for(lambda: self._ticks > asked_at_tick + 1, wait_seconds)
            return self._state
