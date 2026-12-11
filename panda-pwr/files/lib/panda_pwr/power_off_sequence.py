# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off after a print, run in its own thread (DESIGN.md 5).

A class because it holds state that changes for as long as the service runs: the phase, and a
cancel asked for on the page. Each tick reads the settings and Moonraker afresh and takes one step.
Any doubt ends toward staying on: the setting turned off, Moonraker not answering, a cancel, an
error in a step. A cancel not yet confirmed comes first, every tick, whatever else holds. Told to
stop (an update, an uninstall), the service cancels a countdown while it can still reach the
Panda PWR; one it cannot cancel is left in the record for the start-up check.

What this cannot do: the countdown runs on the Panda PWR, so a plugin that has stopped, crashed
or lost the network cannot stop it (DESIGN.md 5, step 7).
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from panda_pwr.monitor import PwrMonitor
from panda_pwr.power_off_endings import cancel_countdown
from panda_pwr.power_off_phases import (
    ARMED_PHASES,
    Phase,
    PowerOffTiming,
    SequenceContext,
    SequenceState,
)
from panda_pwr.power_off_settings import read_power_off_settings
from panda_pwr.power_off_transitions import after_an_error, next_state

_log = logging.getLogger("bespok3d.panda_pwr")

SERVICE_STOPPING = "The plugin was stopped, so the countdown was cancelled."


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
        self.context = SequenceContext(
            monitor, settings_path, record_path, moonraker_url, self.timing
        )
        self.settings_path = settings_path
        self._changed = threading.Condition()
        self._state = SequenceState(
            Phase.STARTING, deadline=time.monotonic() + self.timing.startup_wait_seconds
        )
        self._ticks = 0
        # Held for a whole tick, so a stop never cancels in the middle of one.
        self._tick_lock = threading.Lock()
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
        with self._tick_lock:
            settings = read_power_off_settings(self.settings_path)
            cancel_asked = self._cancel_asked.is_set()
            self._cancel_asked.clear()
            try:
                after = next_state(self.context, self.state(), settings, cancel_asked)
            # Logged and acted on (after_an_error), never left to end the loop.
            except Exception as failure:  # noqa: BLE001
                _log.exception("a power-off step failed")
                after = after_an_error(self.state(), failure)
            self._publish(after)

    def shutdown(self, budget_seconds: float) -> None:
        """Stop the loop and cancel a countdown it may have armed, all within `budget_seconds`
        from now: the wait for a tick in flight, every request and every confirmation share one
        deadline. A cancel not confirmed in time leaves the record counting, for the start-up
        check (Daniel's second review)."""
        deadline = time.monotonic() + budget_seconds
        self.stop()
        if not self._tick_lock.acquire(timeout=budget_seconds):
            _log.warning("the power-off step did not finish in time; its countdown is left running")
            return
        # Socket timeouts bound silence, not length: the budget itself is held by this join
        # (Daniel's third review). Past it the cancel is abandoned, the record left counting.
        cancelling = threading.Thread(target=self._cancel_at_stop, args=(deadline,), daemon=True)
        cancelling.start()
        cancelling.join(max(0.0, deadline - time.monotonic()))
        if cancelling.is_alive():
            _log.warning("cancelling at stop did not finish in time; the record stays counting")

    def _cancel_at_stop(self, deadline: float) -> None:
        """Runs holding the tick lock, taken by shutdown(), and releases it when done."""
        try:
            state = self.state()
            if state.phase in ARMED_PHASES:
                reason = SERVICE_STOPPING
                self._publish(cancel_countdown(self.context, state, reason, deadline=deadline))
        finally:
            self._tick_lock.release()

    def _publish(self, after: SequenceState) -> None:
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
