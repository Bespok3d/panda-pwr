# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What Daniel's check of 0.0.9 on his V1 found (2026-11-27), each held by a test:
F01 a relative history path broke `/history`, F02 a restart within a minute replaced the minute's
stored readings, F03 the V1's unconfirmed energy unit lost its caveat in the history."""

from __future__ import annotations

from pathlib import Path

import pytest
from history_samples import EVENING, HandClock, minute_row, reading
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.history_document import history_document
from panda_pwr.history_query import HistoryQuery
from panda_pwr.history_recorder import HistoryRecorder
from panda_pwr.history_routes import ENERGY_UNIT_CONFIRMED
from panda_pwr.history_store import read_rows, write_rows
from panda_pwr.page_assets import ASSET_DIRECTORY


def test_f01_a_relative_database_path_still_reads(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    relative = Path("panda-pwr-history.sqlite3")
    write_rows(relative, [minute_row(EVENING, 100.0, 0.5)])
    assert [row.minute_start for row in read_rows(relative, EVENING, EVENING + 60)] == [EVENING]
    recorder = HistoryRecorder(relative, None)
    assert len(recorder.rows_between(EVENING, EVENING + 60)) == 1


def test_f02_a_minute_written_twice_keeps_both_parts(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    write_rows(database, [minute_row(EVENING, 100.0, 0.50, samples=8)])
    write_rows(database, [minute_row(EVENING, 200.0, 0.51, samples=2)])
    [row] = read_rows(database, EVENING, EVENING + 60)
    assert row.samples == 10
    assert row.power is not None and row.power.samples == 10
    assert row.power.average == pytest.approx(120.0)
    assert (row.power.lowest, row.power.highest) == (99.0, 201.0)
    assert row.energy_kwh == 0.51


def test_f02_a_restart_within_the_minute_loses_no_readings(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    clock = HandClock(EVENING + 5)
    before_restart = HistoryRecorder(database, None, clock=clock)
    for second in range(5, 45, 5):  # eight readings, then the service stops
        clock.now = EVENING + second
        before_restart.add(reading(100.0))
    before_restart.flush()
    after_restart = HistoryRecorder(database, None, clock=clock)
    for second in (50, 55, 61):  # two more in the same minute, then the next minute starts
        clock.now = EVENING + second
        after_restart.add(reading(100.0))
    assert after_restart.rows_between(EVENING, EVENING + 60)[0].samples == 10
    after_restart.flush()
    assert read_rows(database, EVENING, EVENING + 60)[0].samples == 10


def test_f03_the_history_says_whether_the_energy_unit_is_confirmed() -> None:
    assert ENERGY_UNIT_CONFIRMED[FirmwareFamily.V2] is True
    assert ENERGY_UNIT_CONFIRMED[FirmwareFamily.STOCK_V1] is False
    query = HistoryQuery(EVENING, EVENING + 60, 60)
    document = history_document([minute_row(EVENING, 8.0, 0.25)], query, False)
    assert document["energy_unit_confirmed"] is False
    assert history_document([], query)["energy_unit_confirmed"] is None


def test_f03_the_page_carries_the_caveat_wherever_energy_is_shown() -> None:
    script = (ASSET_DIRECTORY / "history.js").read_text(encoding="utf-8")
    assert "kWh (unit not yet confirmed)" in script
    assert script.count("energyUnit(historyDocument)") >= 3  # tile, chart, table
    assert "energy-unit-note" in script
