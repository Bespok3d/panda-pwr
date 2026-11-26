# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Keeping the readings: a row a minute, written in bursts, pruned to the days chosen."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from history_samples import EVENING, HandClock, minute_row, reading
from panda_pwr import history_recorder
from panda_pwr.history_recorder import HistoryRecorder, HistoryTiming
from panda_pwr.history_settings import DEFAULT_HISTORY_DAYS, read_history_days
from panda_pwr.history_store import read_rows, write_rows
from panda_pwr.minute_rollup import MinuteRollup, MinuteRow

TIMING = HistoryTiming(write_every_seconds=300.0, prune_every_seconds=3600.0)


def settings_with_days(tmp_path: Path, days: object) -> Path:
    settings = tmp_path / "user_vars.json"
    settings.write_text(json.dumps({"HISTORY_DAYS": days}), encoding="utf-8")
    return settings


@pytest.mark.parametrize(("typed", "days"), [(14, 14), ("30", 30), (0, 0), ("7.0", 7)])
def test_days_of_history_are_read_from_the_settings(
    tmp_path: Path, typed: object, days: int
) -> None:
    kept = read_history_days(settings_with_days(tmp_path, typed))
    assert (kept.days, kept.problem) == (days, None)


@pytest.mark.parametrize("typed", ["a week", -1, 1000])
def test_unusable_days_keep_the_default_and_say_so(tmp_path: Path, typed: object) -> None:
    kept = read_history_days(settings_with_days(tmp_path, typed))
    assert kept.days == DEFAULT_HISTORY_DAYS
    assert kept.problem is not None and "cannot be used" in kept.problem


def test_no_setting_means_the_default(tmp_path: Path) -> None:
    assert read_history_days(None).days == DEFAULT_HISTORY_DAYS
    assert read_history_days(tmp_path / "absent.json").days == DEFAULT_HISTORY_DAYS


def test_a_minute_becomes_one_row_with_its_spread() -> None:
    rollup = MinuteRollup()
    assert rollup.add(reading(100.0, energy=0.5), EVENING + 1) is None
    assert rollup.add(reading(200.0, energy=0.6), EVENING + 30) is None
    row = rollup.add(reading(50.0, energy=0.7), EVENING + 61)
    assert row is not None
    assert (row.minute_start, row.samples) == (EVENING, 2)
    assert (row.power.lowest, row.power.average, row.power.highest) == (100.0, 150.0, 200.0)
    assert row.energy_kwh == 0.6
    assert row.usb_ports == {"USB-A": True, "USB-C": False}


def test_rows_are_written_in_bursts_not_per_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bursts: list[int] = []
    original = history_recorder.write_rows

    def counting_write(database: Path, rows: list[MinuteRow]) -> None:
        bursts.append(len(rows))
        original(database, rows)

    monkeypatch.setattr(history_recorder, "write_rows", counting_write)
    clock = HandClock(EVENING)
    recorder = HistoryRecorder(tmp_path / "history.sqlite3", None, TIMING, clock)
    for second in range(0, 600, 5):  # ten minutes of readings every 5 s
        clock.now = EVENING + second
        recorder.add(reading(100.0))
    assert bursts == [5]
    assert len(recorder.rows_between(EVENING, EVENING + 600)) == 9


def test_stopping_writes_what_is_held_including_the_minute_in_progress(tmp_path: Path) -> None:
    clock = HandClock(EVENING)
    database = tmp_path / "history.sqlite3"
    recorder = HistoryRecorder(database, None, TIMING, clock)
    for second in (0, 30, 65):
        clock.now = EVENING + second
        recorder.add(reading(100.0))
    recorder.flush()
    assert [row.minute_start for row in read_rows(database, EVENING, EVENING + 120)] == [
        EVENING, EVENING + 60
    ]


def test_zero_days_keeps_nothing(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    write_rows(database, [minute_row(EVENING, 100.0, 0.5)])
    clock = HandClock(EVENING + 120)
    recorder = HistoryRecorder(database, settings_with_days(tmp_path, 0), TIMING, clock)
    recorder.add(reading(100.0))
    recorder.flush()
    assert read_rows(database, 0, EVENING + 3600) == []


def test_rows_older_than_the_days_kept_are_pruned(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    three_days = 3 * 86400
    write_rows(database, [minute_row(EVENING - three_days, 100.0, 0.1),
                          minute_row(EVENING - 60, 100.0, 0.2)])
    clock = HandClock(EVENING)
    recorder = HistoryRecorder(database, settings_with_days(tmp_path, 2), TIMING, clock)
    recorder.flush()
    assert [row.minute_start for row in read_rows(database, 0, EVENING + 60)] == [EVENING - 60]


def test_a_written_row_reads_back_the_same(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    row = minute_row(EVENING, 120.0, 0.25)
    write_rows(database, [row])
    assert read_rows(database, EVENING, EVENING + 60) == [row]
    assert read_rows(tmp_path / "never-written.sqlite3", 0, EVENING) == []
