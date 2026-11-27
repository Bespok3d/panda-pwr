# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The history file's layout, and its one upgrade so far.

Layout 2 (0.0.14): each spread counts its own readings and the energy counter may be missing, for
DragonPWR's readings, which can leave any quantity out. Layout 1 (0.0.8 to 0.0.13) had one count per
minute and an energy counter always present.

The upgrade runs once, when the service starts on a layout 1 file: a copy of the file is kept beside
it first (`<name>.before-0.0.14`, never overwritten), then the table is rebuilt in one transaction,
every row kept, each spread taking the minute's count. A failure leaves the old table in place.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

LAYOUT_VERSION = 2
LOCK_WAIT_SECONDS = 5.0
KEPT_COPY_SUFFIX = ".before-0.0.14"

CREATE_MINUTES = """
CREATE TABLE IF NOT EXISTS minutes (
    minute_start INTEGER PRIMARY KEY,
    samples INTEGER NOT NULL,
    voltage_samples INTEGER NOT NULL, voltage_min REAL, voltage_avg REAL, voltage_max REAL,
    current_samples INTEGER NOT NULL, current_min REAL, current_avg REAL, current_max REAL,
    power_samples INTEGER NOT NULL, power_min REAL, power_avg REAL, power_max REAL,
    energy_kwh REAL,
    main_output_on INTEGER NOT NULL,
    usb_ports TEXT NOT NULL
)
"""
COLUMNS = (
    "minute_start, samples, "
    "voltage_samples, voltage_min, voltage_avg, voltage_max, "
    "current_samples, current_min, current_avg, current_max, "
    "power_samples, power_min, power_avg, power_max, "
    "energy_kwh, main_output_on, usb_ports"
)
LAYOUT_1_ROWS_AS_LAYOUT_2 = (
    "SELECT minute_start, samples, "
    "samples, voltage_min, voltage_avg, voltage_max, "
    "samples, current_min, current_avg, current_max, "
    "samples, power_min, power_avg, power_max, "
    "energy_kwh, main_output_on, usb_ports FROM minutes_layout_1"
)


def connect(database: Path) -> sqlite3.Connection:
    return sqlite3.connect(database, timeout=LOCK_WAIT_SECONDS, isolation_level=None)


def layout_version(connection: sqlite3.Connection) -> int:
    return int(connection.execute("PRAGMA user_version").fetchone()[0])


def has_minutes_table(connection: sqlite3.Connection) -> bool:
    found = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'minutes'"
    ).fetchone()
    return found is not None


def prepare_database(database: Path) -> None:
    """Make the file ready for layout 2: created, upgraded once, or left as it is."""
    database.parent.mkdir(parents=True, exist_ok=True)
    connection = connect(database)
    try:
        if layout_version(connection) >= LAYOUT_VERSION:
            return
        if has_minutes_table(connection):
            keep_copy(connection, database)
            upgrade_from_layout_1(connection)
            return
        create_layout_2(connection)
    finally:
        connection.close()


def create_layout_2(connection: sqlite3.Connection) -> None:
    connection.execute("BEGIN IMMEDIATE")
    connection.execute(CREATE_MINUTES)
    connection.execute(f"PRAGMA user_version = {LAYOUT_VERSION}")
    connection.execute("COMMIT")


def keep_copy(connection: sqlite3.Connection, database: Path) -> None:
    kept = database.with_name(database.name + KEPT_COPY_SUFFIX)
    if kept.exists():
        return
    copy = sqlite3.connect(kept)
    try:
        connection.backup(copy)
    finally:
        copy.close()


def upgrade_from_layout_1(connection: sqlite3.Connection) -> None:
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.execute("ALTER TABLE minutes RENAME TO minutes_layout_1")
        connection.execute(CREATE_MINUTES)
        connection.execute(f"INSERT INTO minutes ({COLUMNS}) {LAYOUT_1_ROWS_AS_LAYOUT_2}")
        connection.execute("DROP TABLE minutes_layout_1")
        connection.execute(f"PRAGMA user_version = {LAYOUT_VERSION}")
        connection.execute("COMMIT")
    except sqlite3.Error:
        connection.execute("ROLLBACK")
        raise
