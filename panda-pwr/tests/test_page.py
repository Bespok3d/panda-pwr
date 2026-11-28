# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cheap checks on the rendered page, standing in for a browser the gate does not have.

Both rules come from defects that shipped in sibling plugins and passed every server-side test.
"""

from __future__ import annotations

import re
from typing import Any

from panda_pwr.page import render_status_page

URL_ATTRIBUTE_PATTERN = re.compile(r"""\b(?:href|src|action|formaction)\s*=\s*["']([^"']*)["']""")
CONTROL_NAME_PATTERN = re.compile(r"""\bname\s*=\s*["']([^"']+)["']""")

# A form control named after one of these replaces the property on its form: `<button
# name="action">` makes `form.action` return the button instead of the URL.
HTML_FORM_ELEMENT_PROPERTIES = frozenset(
    {
        "action", "elements", "encoding", "enctype", "length", "method", "name", "noValidate",
        "acceptCharset", "autocomplete", "target", "submit", "reset", "checkValidity",
        "reportValidity", "requestSubmit", "rel", "relList", "id", "className", "style",
    }
)


SAMPLE_STATUS: dict[str, Any] = {
    "state": "reading",
    "summary": "Reading the Panda PWR.",
    "address": "192.0.2.10",
    "firmware": {"family": "v2", "name": "Panda PWR V2, BIQU firmware", "version": "V1.0.0",
                 "has_readings": True},
    "reading": {"voltage_volts": 231.0, "current_amps": 0.52, "power_watts": 120.4,
                "energy_kwh": 0.013, "energy_unit_confirmed": True, "main_output_on": True,
                "usb_ports": [{"label": "USB-A", "switched_on": True}], "age_seconds": 2.0,
                "stale": False, "current": True},
    "problem": None,
}


def page_for(**changes: Any) -> str:
    return render_status_page("0.0.0", {**SAMPLE_STATUS, **changes})


def test_the_page_emits_no_absolute_path_of_its_own() -> None:
    # nginx strips /panda-pwr/; a URL starting with / leaves the plugin.
    urls = URL_ATTRIBUTE_PATTERN.findall(page_for())
    assert urls, "the page should link to something, or this test checks nothing"
    assert [url for url in urls if url.startswith("/")] == []


def test_no_form_control_shares_a_name_with_a_form_property() -> None:
    names = set(CONTROL_NAME_PATTERN.findall(page_for()))
    # The viewport meta tag carries a name too, harmlessly; only controls matter.
    assert (names - {"viewport"}) & HTML_FORM_ELEMENT_PROPERTIES == set()


def test_the_version_is_escaped() -> None:
    page = render_status_page("<script>alert(1)</script>", SAMPLE_STATUS)
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_what_the_device_reported_is_escaped() -> None:
    firmware = {**SAMPLE_STATUS["firmware"], "version": "<img src=x onerror=alert(1)>"}
    page = page_for(firmware=firmware)
    assert "<img" not in page
    assert "&lt;img" in page


def test_the_readings_are_shown_with_their_units() -> None:
    page = page_for()
    for shown in ("231.0 V", "0.520 A", "120.4 W", "0.013 kWh", "USB-A"):
        assert shown in page, shown


def test_a_stale_reading_is_said_to_be_stale() -> None:
    stale = {**SAMPLE_STATUS["reading"], "stale": True, "current": False, "age_seconds": 95.0}
    assert "95 seconds old" in page_for(reading=stale)
    assert "seconds old" not in page_for()


def test_a_lost_v2s_last_reading_is_said_not_to_be_current() -> None:
    # 0.0.15 as first built, on his U1 (2026-11-28): the V2 unplugged, "not reachable" above its
    # last values with no word that they were old, because they were still fresh by age.
    lost = {**SAMPLE_STATUS["reading"], "stale": False, "current": False, "age_seconds": 26.0}
    assert "26 seconds old: not current" in page_for(state="unreachable", reading=lost)


def test_an_unconfirmed_energy_unit_is_said_to_be_unconfirmed() -> None:
    v1_reading = {**SAMPLE_STATUS["reading"], "energy_unit_confirmed": False}
    assert "unit not yet confirmed" in page_for(reading=v1_reading)


def test_a_page_without_a_reading_still_renders() -> None:
    page = page_for(state="not-set-up", summary="No address.", address=None, firmware=None,
                    reading=None)
    assert "No address." in page
    assert 'class="tiles"' not in page


def test_the_history_section_appears_only_when_readings_are_kept() -> None:
    assert 'id="history"' not in page_for()
    assert 'id="history"' in page_for(history={"days": 7, "problem": None})
    nothing_kept = page_for(history={"days": 0, "problem": None})
    assert 'id="history"' not in nothing_kept and "set to 0" in nothing_kept


def summary_paragraph(page: str) -> str:
    return page.split("<h1>Panda PWR</h1>", 1)[1].split("</p>", 1)[0]


def test_the_summary_is_calm_only_while_reading_current_values() -> None:
    assert 'class="status"' in summary_paragraph(page_for())
    stale = {**SAMPLE_STATUS["reading"], "stale": True, "current": False, "age_seconds": 40.0}
    assert 'class="problem"' in summary_paragraph(page_for(reading=stale))
    assert 'class="problem"' in summary_paragraph(page_for(state="unreachable"))
