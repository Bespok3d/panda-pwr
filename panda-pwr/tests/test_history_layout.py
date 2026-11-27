# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The history file of 0.0.8 to 0.0.13 brought to 0.0.14's layout once, every row kept, a copy of
the old file beside it (history_schema.py)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from history_samples import EVENING
from panda_pwr.history_recorder import HistoryRecorder
from panda_pwr.history_schema import KEPT_COPY_SUFFIX, LAYOUT_VERSION, prepare_database
from panda_pwr.history_store import read_rows
from panda_pwr.minute_rollup import Spread

# The table exactly as 0.0.8 to 0.0.13 created it.
LAYOUT_1 = """
CREATE TABLE minutes (
    minute_start INTEGER PRIMARY KEY,
    samples INTEGER NOT NULL,
    voltage_min REAL, voltage_avg REAL, voltage_max REAL,
    current_min REAL, current_avg REAL, current_max REAL,
    power_min REAL, power_avg REAL, power_max REAL,
    energy_kwh REAL NOT NULL,
    main_output_on INTEGER NOT NULL,
    usb_ports TEXT NOT NULL
)
"""
LAYOUT_1_ROW = (
    EVENING, 6, 229.0, 230.0, 231.0, 0.1, 0.2, 0.3, 99.0, 100.0, 101.0, 0.5, 1, '{"USB-A": true}'
)


def layout_1_file(tmp_path: Path) -> Path:
    database = tmp_path / "panda-pwr-history.sqlite3"
    connection = sqlite3.connect(database)
    with connection:
        connection.execute(LAYOUT_1)
        connection.execute(f"INSERT INTO minutes VALUES ({', '.join('?' * 14)})", LAYOUT_1_ROW)
    connection.close()
    return database


def layout_of(database: Path) -> int:
    connection = sqlite3.connect(database)
    try:
        return int(connection.execute("PRAGMA user_version").fetchone()[0])
    finally:
        connection.close()


def test_an_older_file_is_upgraded_with_every_row_kept(tmp_path: Path) -> None:
    database = layout_1_file(tmp_path)
    prepare_database(database)
    assert layout_of(database) == LAYOUT_VERSION
    [row] = read_rows(database, EVENING, EVENING + 60)
    assert row.power == Spread(99.0, 100.0, 101.0, 6)
    assert row.voltage == Spread(229.0, 230.0, 231.0, 6)
    assert (row.samples, row.energy_kwh, row.usb_ports) == (6, 0.5, {"USB-A": True})


def test_a_copy_of_the_older_file_is_kept_beside_it_and_never_overwritten(tmp_path: Path) -> None:
    database = layout_1_file(tmp_path)
    prepare_database(database)
    kept = database.with_name(database.name + KEPT_COPY_SUFFIX)
    assert layout_of(kept) == 0
    first_copy = kept.read_bytes()
    prepare_database(database)
    assert kept.read_bytes() == first_copy


def test_the_service_upgrades_the_file_before_anything_reads_it(tmp_path: Path) -> None:
    # Without this the history would read empty until the first write, up to five minutes.
    database = layout_1_file(tmp_path)
    recorder = HistoryRecorder(database, None)
    assert len(recorder.rows_between(EVENING, EVENING + 60)) == 1


def test_a_new_file_is_made_in_the_new_layout(tmp_path: Path) -> None:
    database = tmp_path / "new.sqlite3"
    prepare_database(database)
    assert layout_of(database) == LAYOUT_VERSION
    assert not database.with_name(database.name + KEPT_COPY_SUFFIX).exists()
