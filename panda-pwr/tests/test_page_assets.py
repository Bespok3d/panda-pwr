# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's scripts: served by a fixed list of names, every URL relative, and data written into
the page as text, never as HTML (the one exception is the service's own escaped live fragment)."""

from __future__ import annotations

import http.client
import re
import threading

from panda_pwr.monitor import PwrMonitor
from panda_pwr.page import render_status_page
from panda_pwr.page_assets import ASSET_DIRECTORY, SCRIPT_NAMES
from panda_pwr.server import build_server
from test_page import SAMPLE_STATUS

FETCHED_URL = re.compile(r"""fetch\(\s*[`"']([^`"']*)""")
SCRIPT_SOURCE = re.compile(r"""<script src="([^"]+)">""")


def script(name: str) -> str:
    return (ASSET_DIRECTORY / name).read_text(encoding="utf-8")


def test_every_script_the_page_loads_is_served_and_exists() -> None:
    page = render_status_page("0.0.0", {**SAMPLE_STATUS, "history": {"days": 7, "problem": None}})
    loaded = SCRIPT_SOURCE.findall(page)
    assert loaded == [f"assets/{name}" for name in SCRIPT_NAMES]
    assert all((ASSET_DIRECTORY / name).is_file() for name in SCRIPT_NAMES)


def test_the_scripts_fetch_only_relative_urls() -> None:
    # nginx strips /panda-pwr/; a URL starting with / leaves the plugin.
    fetched = [url for name in SCRIPT_NAMES for url in FETCHED_URL.findall(script(name))]
    assert fetched, "the scripts should fetch something, or this test checks nothing"
    assert [url for url in fetched if url.startswith("/") or "://" in url] == []


def test_only_the_live_fragment_is_written_as_html() -> None:
    writers = [name for name in SCRIPT_NAMES if "innerHTML" in script(name)]
    assert writers == ["live.js"]
    assert "live.innerHTML = await answer.text()" in script("live.js")


def test_a_script_is_served_as_javascript_and_nothing_else_is() -> None:
    server = build_server("127.0.0.1", 0, PwrMonitor(None))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
        connection.request("GET", "/assets/history.js")
        served = connection.getresponse()
        assert served.getheader("Content-Type", "").startswith("text/javascript")
        assert served.read().decode() == script("history.js")
        connection.request("GET", "/assets/../server.py")
        refused = connection.getresponse()
        assert refused.status == 404
        refused.read()
        connection.request("GET", "/live")
        assert "No Panda PWR address" in connection.getresponse().read().decode()
    finally:
        server.shutdown()
        server.server_close()


def test_the_band_is_strong_enough_to_show_a_short_surge() -> None:
    # 0.0.12: the average is smoothed over 15 minutes, so a one-minute surge lives in the band; at
    # the old 10% fill with no edge it was hard to see (Mauricio, 2026-11-27).
    kinds = script("chart_kinds.js")
    fill = re.search(r"BAND_FILL_OPACITY = ([0-9.]+)", kinds)
    assert fill is not None and float(fill.group(1)) >= 0.2
    assert '"stroke-opacity": BAND_EDGE_OPACITY' in kinds

