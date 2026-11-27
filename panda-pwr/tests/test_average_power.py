# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Average power from the energy counter, not from the readings (a P1S Benchy on Mauricio's V2,
2026-11-27: the readings' average was 29% low while the bed pulsed; the counter was right)."""

from __future__ import annotations

import math

import pytest
from history_samples import EVENING, minute_row
from panda_pwr.average_power import counted_intervals, window_around
from panda_pwr.history_document import history_document
from panda_pwr.history_query import HistoryQuery
from panda_pwr.minute_rollup import MinuteRow
from panda_pwr.page_assets import ASSET_DIRECTORY
from panda_pwr.page_template import HISTORY_TEMPLATE

MINUTE = 60
V2_COUNTER_STEP_KWH = 0.000215


def counter_after(minutes: int, watts: float, step_kwh: float = 0.0) -> float:
    """The counter after so many minutes at a steady draw, moving in steps when given one."""
    exact = 1.0 + watts * minutes * MINUTE / 3_600_000
    return math.floor(exact / step_kwh) * step_kwh if step_kwh else exact


def pulsing_print(minutes: int) -> list[MinuteRow]:
    # The readings average 72 W, the counter rises at 100 W, as on the Benchy.
    return [minute_row(EVENING + minute * MINUTE, 72.0, counter_after(minute, 100.0))
            for minute in range(minutes)]


def test_a_pulsing_load_averages_what_the_counter_counted() -> None:
    document = history_document(pulsing_print(30), HistoryQuery(EVENING, EVENING + 1800, 60), True)
    assert document["averages_from"] == "energy counter"
    assert document["average_power_watts"] == pytest.approx(100.0)
    averages = [row["power_watts"]["avg"] for row in document["rows"][1:]]
    assert averages == pytest.approx([100.0] * 29)
    # The band still comes from the readings.
    assert document["rows"][5]["power_watts"]["max"] == 73.0


def test_average_current_follows_the_counter_through_the_readings_amps_per_watt() -> None:
    # The readings say 0.2 A at 72 W; the counter says 100 W, so the current is 0.2 x 100 / 72.
    document = history_document(pulsing_print(30), HistoryQuery(EVENING, EVENING + 1800, 60), True)
    current = document["rows"][10]["current_amps"]
    assert current["avg"] == pytest.approx(0.2 * 100.0 / 72.0, abs=1e-4)
    assert (current["min"], current["max"]) == (0.1, 0.3)


def test_a_long_step_averages_the_step_itself() -> None:
    document = history_document(pulsing_print(60), HistoryQuery(EVENING, EVENING + 3600, 1800))
    assert [row["power_watts"]["avg"] for row in document["rows"]] == pytest.approx([100.0, 100.0])


def test_a_coarse_counter_on_a_small_load_reads_smooth_over_fifteen_minutes() -> None:
    rows = [
        minute_row(EVENING + minute * MINUTE, 9.0, counter_after(minute, 9.0, V2_COUNTER_STEP_KWH))
        for minute in range(60)
    ]
    document = history_document(rows, HistoryQuery(EVENING, EVENING + 3600, 60), True)
    # One minute of a coarse counter jumps by 12.9 W; the window keeps every point near 9 W.
    assert {row["energy_used_kwh"] for row in document["rows"][1:]} == {0.0, 0.000215}
    away_from_the_edges = document["rows"][8:52]
    assert all(abs(row["power_watts"]["avg"] - 9.0) < 1.0 for row in away_from_the_edges)


def test_the_window_is_fifteen_minutes_around_a_short_step() -> None:
    assert window_around(EVENING, 60) == (EVENING - 420, EVENING + 480)
    assert window_around(EVENING, 300) == (EVENING - 300, EVENING + 600)
    assert window_around(EVENING, 1800) == (EVENING, EVENING + 1800)


def test_a_minute_after_a_gap_is_left_out_of_the_average() -> None:
    before_the_gap = pulsing_print(5)
    # The service was down ten minutes; the counter kept counting a heater at 1000 W meanwhile.
    after_the_gap = minute_row(EVENING + 15 * MINUTE, 72.0, counter_after(4, 100.0) + 0.17)
    intervals = counted_intervals([*before_the_gap, after_the_gap])
    assert [interval.minute_start for interval in intervals] == [
        EVENING + minute * MINUTE for minute in range(1, 5)
    ]
    query = HistoryQuery(EVENING, EVENING + 16 * MINUTE, 60)
    document = history_document([*before_the_gap, after_the_gap], query, True)
    assert document["average_power_watts"] == pytest.approx(100.0)
    used = counter_after(4, 100.0) + 0.17 - 1.0
    assert document["energy_used_kwh"] == pytest.approx(used, abs=1e-6)


def test_a_v1_keeps_the_readings_average_while_its_unit_is_not_confirmed() -> None:
    document = history_document(pulsing_print(30), HistoryQuery(EVENING, EVENING + 1800, 60), False)
    assert document["averages_from"] == "readings"
    assert document["average_power_watts"] == pytest.approx(72.0)
    assert document["rows"][10]["power_watts"]["avg"] == pytest.approx(72.0)
    assert document["rows"][10]["current_amps"]["avg"] == pytest.approx(0.2)


def test_a_lone_minute_falls_back_to_the_readings() -> None:
    document = history_document(pulsing_print(1), HistoryQuery(EVENING, EVENING + 60, 60), True)
    assert document["averages_from"] == "readings"
    assert document["rows"][0]["power_watts"]["avg"] == pytest.approx(72.0)


def test_the_page_shows_the_service_s_average_and_says_where_it_comes_from() -> None:
    script = (ASSET_DIRECTORY / "history.js").read_text()
    assert "average_power_watts" in script
    assert "row.power_watts.avg * row.samples" not in script
    # A hint on the power and current charts, not a paragraph above them (Mauricio, 2026-11-27).
    assert HISTORY_TEMPLATE.count('class="hint average-hint" hidden') == 2
    assert 'class="note" id="average-power-note"' not in HISTORY_TEMPLATE
    assert "averages_from" in script
