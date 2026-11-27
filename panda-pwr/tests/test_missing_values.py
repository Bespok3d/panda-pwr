# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A quantity the firmware did not measure (DragonPWR, 0.0.14) stays missing everywhere: in the
minute rows, on disk, in `/history`, in `/metrics` and on the page. Never a zero."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from history_samples import EVENING, reading
from panda_pwr.history_document import history_document
from panda_pwr.history_query import HistoryQuery
from panda_pwr.history_store import read_rows, write_rows
from panda_pwr.metrics import metrics_text
from panda_pwr.minute_rollup import MinuteRollup, MinuteRow
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.page import render_status_page
from panda_pwr.readings import PowerReading
from panda_pwr.status import status_document

POWER_OFF_REASON = "power metering is switched off on the Panda PWR"


def dragonpwr_like(power: float | None) -> PowerReading:
    missing = (() if power is not None else (("power", POWER_OFF_REASON),)) + (
        ("energy", "this firmware does not count it yet"),
    )
    return replace(
        reading(power or 0.0), power_watts=power, energy_kwh=None, energy_unit_confirmed=False,
        missing=missing,
    )


def rolled_up(powers: list[float | None]) -> MinuteRow:
    rollup = MinuteRollup()
    for offset, power in enumerate(powers):
        rollup.add(dragonpwr_like(power), EVENING + offset)
    row = rollup.finish()
    assert row is not None
    return row


def test_a_minute_averages_only_the_readings_that_had_the_quantity() -> None:
    row = rolled_up([100.0, None, None, 200.0])
    assert row.samples == 4
    assert row.power is not None and (row.power.average, row.power.samples) == (150.0, 2)
    assert row.voltage is not None and row.voltage.samples == 4
    assert row.energy_kwh is None


def test_a_minute_with_no_power_at_all_has_no_power_spread() -> None:
    assert rolled_up([None, None]).power is None


def test_missing_values_go_to_disk_and_come_back_missing(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    written = [rolled_up([None, None]), replace(rolled_up([5.0]), minute_start=EVENING + 60)]
    write_rows(database, written)
    assert read_rows(database, EVENING, EVENING + 120) == written


def test_the_history_says_null_where_nothing_was_measured() -> None:
    rows = [rolled_up([None]), replace(rolled_up([None]), minute_start=EVENING + 60)]
    document = history_document(rows, HistoryQuery(EVENING, EVENING + 120, 60), False)
    assert document["energy_used_kwh"] is None
    assert document["average_power_watts"] is None
    assert document["rows"][0]["power_watts"] is None
    assert document["rows"][0]["energy_used_kwh"] is None
    assert document["rows"][0]["voltage_volts"]["avg"] == 230.0


def test_metrics_leave_out_what_was_not_measured() -> None:
    snapshot = MonitorSnapshot(ConnectionState.READING, reading=dragonpwr_like(None))
    text = metrics_text(snapshot, now=0.0)
    assert "panda_pwr_power_watts" not in text
    assert "panda_pwr_energy_kwh_total" not in text
    assert "panda_pwr_voltage_volts 230.0" in text


def test_the_page_says_not_measured_and_why_in_our_words() -> None:
    snapshot = MonitorSnapshot(ConnectionState.READING, reading=dragonpwr_like(None))
    page = render_status_page("0.0.0", status_document(snapshot, now=0.0))
    assert "not measured" in page
    assert POWER_OFF_REASON in page
    assert "None" not in page
