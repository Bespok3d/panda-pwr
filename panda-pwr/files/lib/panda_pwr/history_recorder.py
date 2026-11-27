# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keeping the readings (DESIGN.md 12, milestone 2b): rolled up a minute at a time, held in memory,
written in one burst every few minutes, and pruned to the chosen number of days once an hour.

The U1 keeps its files on flash, so the writes are batched: a power cut loses at most the rows not
yet written, never more. `flush` is also called when the service stops.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from panda_pwr.history_schema import prepare_database
from panda_pwr.history_settings import read_history_days
from panda_pwr.history_store import forget_before, read_rows, write_rows
from panda_pwr.minute_rollup import MinuteRollup, MinuteRow, combined_minute
from panda_pwr.readings import PowerReading

_log = logging.getLogger("bespok3d.panda_pwr")

SECONDS_PER_DAY = 86400


@dataclass(frozen=True)
class HistoryTiming:
    write_every_seconds: float = 300.0
    prune_every_seconds: float = 3600.0


class HistoryRecorder:
    """Holds the minute being collected and the rows not yet written; a class for that state."""

    def __init__(
        self,
        database: Path,
        settings_path: Path | None,
        timing: HistoryTiming | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.database = database.resolve()
        self._settings_path = settings_path
        self._timing = timing or HistoryTiming()
        self._clock = clock
        self._rollup = MinuteRollup()
        self._unwritten: list[MinuteRow] = []
        self._lock = threading.Lock()
        self._last_write = clock()
        self._last_prune = 0.0
        self._upgrade_an_older_file()

    def _upgrade_an_older_file(self) -> None:
        """Before anything reads it (history_schema.py); a new file is made at the first write."""
        if not self.database.exists():
            return
        try:
            prepare_database(self.database)
        except (OSError, sqlite3.Error) as failure:
            _log.warning("the history file could not be upgraded: %s", type(failure).__name__)

    def add(self, reading: PowerReading) -> None:
        now = self._clock()
        with self._lock:
            finished = self._rollup.add(reading, now)
            if finished is not None:
                self._unwritten.append(finished)
        if now - self._last_write >= self._timing.write_every_seconds:
            self.flush(include_current_minute=False)

    def flush(self, include_current_minute: bool = True) -> None:
        """Write what is held (the minute in progress too when the service stops), then prune."""
        with self._lock:
            finished = self._rollup.finish() if include_current_minute else None
            rows = self._unwritten + ([finished] if finished is not None else [])
            self._unwritten = []
        self._last_write = self._clock()
        days = read_history_days(self._settings_path).days
        try:
            if days > 0 and rows:
                write_rows(self.database, rows)
            self._prune_when_due(days)
        except (OSError, sqlite3.Error) as failure:
            _log.warning("the history could not be written: %s", type(failure).__name__)

    def _prune_when_due(self, days: int) -> None:
        now = self._clock()
        if days > 0 and now - self._last_prune < self._timing.prune_every_seconds:
            return
        self._last_prune = now
        forget_before(self.database, int(now) - days * SECONDS_PER_DAY)

    def history_document_summary(self) -> dict[str, object]:
        """For the page and `/status`: how many days are kept, and why not the typed value."""
        kept = read_history_days(self._settings_path)
        return {"days": kept.days, "problem": kept.problem}

    def rows_between(self, first: int, before: int) -> list[MinuteRow]:
        """Written rows and the finished minutes not yet written, in order."""
        with self._lock:
            held = [row for row in self._unwritten if first <= row.minute_start < before]
        by_minute = {row.minute_start: row for row in read_rows(self.database, first, before)}
        for row in held:
            stored = by_minute.get(row.minute_start)
            by_minute[row.minute_start] = row if stored is None else combined_minute(stored, row)
        return [by_minute[minute_start] for minute_start in sorted(by_minute)]
