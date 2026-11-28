# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""`GET /history` and `GET /metrics`: what they accept, and what they answer."""

from __future__ import annotations

import dataclasses
import http.client
import json
import threading
from pathlib import Path

import pytest
from history_samples import EVENING, minute_row, reading
from panda_pwr.firmware import DetectedFirmware, FirmwareFamily
from panda_pwr.history_document import history_document
from panda_pwr.history_query import (
    DEFAULT_SPAN_SECONDS,
    HistoryQuery,
    HistoryQueryError,
    history_query,
)
from panda_pwr.history_recorder import HistoryRecorder
from panda_pwr.history_store import write_rows
from panda_pwr.metrics import metrics_text
from panda_pwr.monitor import PwrMonitor
from panda_pwr.monitor_state import ConnectionState, MonitorSnapshot
from panda_pwr.server import build_server


def test_by_default_the_last_day_a_minute_at_a_time() -> None:
    last_day = HistoryQuery(EVENING - DEFAULT_SPAN_SECONDS, EVENING, 60)
    assert history_query("", now=EVENING) == last_day


def test_the_period_starts_on_a_whole_step_so_rows_carry_their_real_minute() -> None:
    # Seen 2026-11-26 on the U1: the default period started at now minus a day, 44 seconds into a
    # minute, and every row was labelled 21:13:44 instead of 21:13:00.
    asked = history_query("", now=EVENING + 44)
    assert asked.first == EVENING - DEFAULT_SPAN_SECONDS
    rows = [minute_row(EVENING, 100.0, 0.5)]
    assert history_document(rows, asked)["rows"][0]["time"] == "2026-11-26T20:00:00Z"
    assert history_query("from=1000&to=9000&step=600", now=0).first == 600


def test_times_come_as_unix_seconds_or_iso() -> None:
    asked = history_query("from=2026-11-26T19:00:00Z&to=1795723200&step=300", now=0)
    assert asked == HistoryQuery(EVENING - 3600, EVENING, 300)


def test_a_step_is_whole_minutes_and_never_more_than_ten_thousand_rows() -> None:
    assert history_query("from=0&to=3600&step=90", now=0).step == 120
    ninety_days = 90 * 86400
    assert ninety_days // history_query(f"from=0&to={ninety_days}", now=0).step <= 10000


def test_the_last_seconds_end_now_by_the_printer_s_clock() -> None:
    last_hour = HistoryQuery(EVENING - 3600, EVENING, 60)
    assert history_query("last=3600&step=60", now=EVENING) == last_hour


@pytest.mark.parametrize(
    "query", ["from=10&to=5", "from=yesterday", "step=often", "last=0", "last=an hour"]
)
def test_a_query_that_cannot_be_answered_says_why(query: str) -> None:
    with pytest.raises(HistoryQueryError):
        history_query(query, now=EVENING)


def test_rows_are_grouped_by_step_and_energy_survives_a_counter_reset() -> None:
    rows = [
        minute_row(EVENING, 100.0, 0.50, samples=6),
        minute_row(EVENING + 60, 300.0, 0.52, samples=2),
        minute_row(EVENING + 120, 100.0, 0.01),  # the counter was reset
        minute_row(EVENING + 180, 100.0, 0.03),
    ]
    # As a V1 (unit not confirmed), so the average is still the readings': that is what this holds.
    document = history_document(rows, HistoryQuery(EVENING, EVENING + 240, 120), False)
    first, second = document["rows"]
    assert first["time"] == "2026-11-26T20:00:00Z"
    assert first["power_watts"] == {"min": 99.0, "avg": 150.0, "max": 301.0}
    assert first["energy_used_kwh"] == pytest.approx(0.02)
    assert second["energy_used_kwh"] == pytest.approx(0.03)
    assert document["energy_used_kwh"] == pytest.approx(0.05)


def snapshot_with(received_at: float, energy_unit_confirmed: bool = True) -> MonitorSnapshot:
    sample = reading(115.0)
    changes = {"received_at": received_at, "energy_unit_confirmed": energy_unit_confirmed}
    return MonitorSnapshot(
        ConnectionState.READING, reading=type(sample)(**{**sample.__dict__, **changes})
    )


def test_metrics_carry_the_live_reading_in_prometheus_text() -> None:
    text = metrics_text(snapshot_with(received_at=100.0), now=105.0)
    assert "panda_pwr_up 1" in text
    assert "panda_pwr_power_watts 115.0" in text
    assert "# TYPE panda_pwr_energy_kwh_total counter" in text
    assert 'panda_pwr_switch_on{output="USB-C"} 0' in text


def test_metrics_leave_out_an_energy_counter_whose_unit_is_not_confirmed() -> None:
    # Daniel's check of 0.0.10 on a stock V1 (2026-11-27): its counter was published as kWh,
    # although nobody has confirmed that unit yet. The other readings still go out.
    text = metrics_text(snapshot_with(received_at=100.0, energy_unit_confirmed=False), now=105.0)
    assert "panda_pwr_energy_kwh_total" not in text
    assert "panda_pwr_power_watts 115.0" in text
    assert 'panda_pwr_switch_on{output="printer"} 1' in text


def test_metrics_leave_out_a_lost_v2s_last_reading() -> None:
    # 0.0.15 as first built would have published it as up for 2 minutes after the V2 was lost.
    lost_v2 = dataclasses.replace(
        snapshot_with(received_at=100.0),
        state=ConnectionState.UNREACHABLE,
        firmware=DetectedFirmware(FirmwareFamily.V2, "V1.0.0"),
    )
    assert "panda_pwr_up 0" in metrics_text(lost_v2, now=105.0)


def test_metrics_leave_out_a_stale_or_missing_reading() -> None:
    assert metrics_text(snapshot_with(received_at=100.0), now=200.0).count("\n") == 3
    assert "panda_pwr_up 0" in metrics_text(MonitorSnapshot(), now=0.0)


def get(port: int, path: str) -> tuple[int, str, str]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    connection.request("GET", path)
    response = connection.getresponse()
    return response.status, response.getheader("Content-Type", ""), response.read().decode()


def test_the_routes_answer(tmp_path: Path) -> None:
    database = tmp_path / "history.sqlite3"
    write_rows(database, [minute_row(EVENING, 100.0, 0.5)])
    recorder = HistoryRecorder(database, None)
    server = build_server("127.0.0.1", 0, PwrMonitor(None), recorder)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    port = int(server.server_address[1])
    try:
        status, _, body = get(port, f"/history?from={EVENING}&to={EVENING + 60}")
        assert status == 200 and len(json.loads(body)["rows"]) == 1
        assert get(port, "/history?from=later")[0] == 400
        status, content_type, body = get(port, "/metrics")
        assert content_type.startswith("text/plain; version=0.0.4")
        assert "panda_pwr_up 0" in body
        assert json.loads(get(port, "/status")[2])["history"]["days"] == 7
    finally:
        server.shutdown()
        server.server_close()


def test_without_a_history_database_the_route_says_so() -> None:
    server = build_server("127.0.0.1", 0, PwrMonitor(None))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert get(int(server.server_address[1]), "/history")[0] == 404
    finally:
        server.shutdown()
        server.server_close()
