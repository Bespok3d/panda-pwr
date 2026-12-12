# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off on the page and its Cancel route: shown only where the service runs it, Cancel
only while one is under way, and the route refusing other sites like the login form."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path

from fake_devices import pretend_v2
from login_helpers import post_form, serving
from monitor_helpers import SWITCHING_TIMING, monitoring, settings_for
from panda_pwr.page import render_live_fragment
from pretend_pwr import running

UNDER_WAY = {
    "phase": "counting", "summary": "The Panda PWR is counting down & will switch it off.",
    "seconds_left": 75, "can_cancel": True, "note": None, "problems": [], "unavailable": None,
    "last": {"outcome": "counting", "reason": "Countdown armed.",
             "recorded_at": "2026-12-02T10:00:00+00:00", "armed_at": "2026-12-02T10:00:00+00:00"},
}


def live_with(power_off: dict[str, object] | None) -> str:
    status: dict[str, object] = {
        "state": "reading", "summary": "Reading the Panda PWR.", "reading": None,
        "address": None, "firmware": None, "problem": None,
    }
    if power_off is not None:
        status["power_off"] = power_off
    return render_live_fragment(status)


def test_a_power_off_under_way_shows_the_time_left_and_cancel() -> None:
    fragment = live_with(UNDER_WAY)
    assert 'id="power-off-cancel"' in fragment and "1:15" in fragment
    assert "counting down &amp; will" in fragment
    assert '<time datetime="2026-12-02T10:00:00+00:00">' in fragment


def test_no_cancel_when_nothing_is_under_way_and_no_section_without_the_service() -> None:
    watching = {**UNDER_WAY, "phase": "watching", "can_cancel": False, "seconds_left": None}
    assert 'id="power-off-cancel"' not in live_with(watching)
    assert 'id="power-off"' not in live_with(None)


def test_the_cancel_route_wants_the_page_s_own_header(tmp_path: Path) -> None:
    with running(pretend_v2()) as device, monitoring(
        settings_for(tmp_path, f"127.0.0.1:{device.port}"), SWITCHING_TIMING
    ) as monitor, serving(monitor) as server:
        refused, _ = post_form(server, "/after-print/cancel", "", page_headers={})
        nothing, answer = post_form(server, "/after-print/cancel", "")
    assert refused == HTTPStatus.FORBIDDEN
    assert nothing == HTTPStatus.CONFLICT and "No power-off" in answer["problem"]
