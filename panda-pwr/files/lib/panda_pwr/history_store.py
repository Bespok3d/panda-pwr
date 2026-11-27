# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The minute rows on disk: SQLite from the standard library (3.44.2 on the U1, measured
2026-11-26), one file in the plugin's declared data directory, which outlives an uninstall.

Every function opens its own connection, so the monitor's thread writes and the web server's
threads read without sharing one. Readers open the file read-only.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from panda_pwr.minute_rollup import MinuteRow, Spread, combined_minute

SCHEMA = """
CREATE TABLE IF NOT EXISTS minutes (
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
INSERT_ROW = "INSERT OR REPLACE INTO minutes VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
SELECT_RANGE = (
    "SELECT * FROM minutes WHERE minute_start >= ? AND minute_start < ? ORDER BY minute_start"
)
SELECT_MINUTE = "SELECT * FROM minutes WHERE minute_start = ?"
LOCK_WAIT_SECONDS = 5.0


def write_rows(database: Path, rows: Iterable[MinuteRow]) -> None:
    """All the rows in one transaction: one burst of writes to the flash, not one per row.

    A minute already stored is combined with, never replaced by, the one written now: the service
    stores the minute in progress when it stops, and a restart within that minute writes the rest
    of it (found by Daniel's V1 check on 2026-11-27: 8 stored readings became 1).
    """
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database, timeout=LOCK_WAIT_SECONDS)
    try:
        with connection:
            connection.execute(SCHEMA)
            combined = [with_stored_part(connection, row) for row in rows]
            connection.executemany(INSERT_ROW, [row_values(row) for row in combined])
    finally:
        connection.close()


def with_stored_part(connection: sqlite3.Connection, row: MinuteRow) -> MinuteRow:
    stored = connection.execute(SELECT_MINUTE, (row.minute_start,)).fetchone()
    return row if stored is None else combined_minute(row_from(stored), row)


def forget_before(database: Path, oldest_kept: int) -> None:
    if not database.exists():
        return
    connection = sqlite3.connect(database, timeout=LOCK_WAIT_SECONDS)
    try:
        with connection:
            connection.execute(SCHEMA)
            connection.execute("DELETE FROM minutes WHERE minute_start < ?", (oldest_kept,))
    finally:
        connection.close()


def read_rows(database: Path, first: int, before: int) -> list[MinuteRow]:
    if not database.exists():
        return []
    # Resolved first: a relative path cannot be a file URI, and a person running the service by
    # hand gives one (Daniel's V1 check, 2026-11-27: every /history failed once the file existed).
    read_only = f"{database.resolve().as_uri()}?mode=ro"
    connection = sqlite3.connect(read_only, uri=True, timeout=LOCK_WAIT_SECONDS)
    try:
        return [row_from(values) for values in connection.execute(SELECT_RANGE, (first, before))]
    except sqlite3.OperationalError:
        # A database with no table yet: nothing has been written.
        return []
    finally:
        connection.close()


def row_values(row: MinuteRow) -> tuple[object, ...]:
    return (
        row.minute_start, row.samples,
        *spread_values(row.voltage), *spread_values(row.current), *spread_values(row.power),
        row.energy_kwh, int(row.main_output_on), json.dumps(row.usb_ports, sort_keys=True),
    )


def spread_values(spread: Spread) -> tuple[float, float, float]:
    return spread.lowest, spread.average, spread.highest


def row_from(values: tuple[object, ...]) -> MinuteRow:
    numbers = [float(str(value)) for value in values[2:12]]
    return MinuteRow(
        minute_start=int(str(values[0])),
        samples=int(str(values[1])),
        voltage=Spread(*numbers[0:3]),
        current=Spread(*numbers[3:6]),
        power=Spread(*numbers[6:9]),
        energy_kwh=numbers[9],
        main_output_on=bool(values[12]),
        usb_ports=json.loads(str(values[13])),
    )
