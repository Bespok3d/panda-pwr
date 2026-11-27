# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The minute rows on disk: SQLite from the standard library (3.44.2 on the U1, measured
2026-11-26), one file in the plugin's declared data directory, which outlives an uninstall. Its
layout, and the upgrade of an older file, are in history_schema.py.

Every function opens its own connection, so the monitor's thread writes and the web server's
threads read without sharing one. Readers open the file read-only.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from pathlib import Path

from panda_pwr.history_schema import COLUMNS, LOCK_WAIT_SECONDS, prepare_database
from panda_pwr.minute_rollup import MinuteRow, Spread, combined_minute

INSERT_ROW = f"INSERT OR REPLACE INTO minutes ({COLUMNS}) VALUES ({', '.join('?' * 17)})"
SELECT_RANGE = (
    f"SELECT {COLUMNS} FROM minutes WHERE minute_start >= ? AND minute_start < ? "
    "ORDER BY minute_start"
)
SELECT_MINUTE = f"SELECT {COLUMNS} FROM minutes WHERE minute_start = ?"


def write_rows(database: Path, rows: Iterable[MinuteRow]) -> None:
    """All the rows in one transaction: one burst of writes to the flash, not one per row.

    A minute already stored is combined with, never replaced by, the one written now: the service
    stores the minute in progress when it stops, and a restart within that minute writes the rest
    of it (found by Daniel's V1 check on 2026-11-27: 8 stored readings became 1).
    """
    prepare_database(database)
    connection = sqlite3.connect(database, timeout=LOCK_WAIT_SECONDS)
    try:
        with connection:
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
    prepare_database(database)
    connection = sqlite3.connect(database, timeout=LOCK_WAIT_SECONDS)
    try:
        with connection:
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
        # No table yet (nothing written), or a file the service has not upgraded yet.
        return []
    finally:
        connection.close()


def row_values(row: MinuteRow) -> tuple[object, ...]:
    return (
        row.minute_start, row.samples,
        *spread_values(row.voltage), *spread_values(row.current), *spread_values(row.power),
        row.energy_kwh, int(row.main_output_on), json.dumps(row.usb_ports, sort_keys=True),
    )


def spread_values(spread: Spread | None) -> tuple[object, ...]:
    if spread is None:
        return 0, None, None, None
    return spread.samples, spread.lowest, spread.average, spread.highest


def spread_from(values: tuple[object, ...]) -> Spread | None:
    samples, lowest, average, highest = values
    if samples == 0 or None in (lowest, average, highest):
        return None
    return Spread(float(str(lowest)), float(str(average)), float(str(highest)), int(str(samples)))


def row_from(values: tuple[object, ...]) -> MinuteRow:
    energy = values[14]
    return MinuteRow(
        minute_start=int(str(values[0])),
        samples=int(str(values[1])),
        voltage=spread_from(values[2:6]),
        current=spread_from(values[6:10]),
        power=spread_from(values[10:14]),
        energy_kwh=None if energy is None else float(str(energy)),
        main_output_on=bool(values[15]),
        usb_ports=json.loads(str(values[16])),
    )
