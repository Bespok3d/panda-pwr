# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Cheap checks on the rendered page, standing in for a browser the gate does not have.

Both rules come from defects that shipped in sibling plugins and passed every server-side test.
"""

from __future__ import annotations

import re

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


def test_the_page_emits_no_absolute_path_of_its_own() -> None:
    # nginx strips /panda-pwr/; a URL starting with / leaves the plugin.
    urls = URL_ATTRIBUTE_PATTERN.findall(render_status_page("0.0.0"))
    assert urls, "the page should link to something, or this test checks nothing"
    assert [url for url in urls if url.startswith("/")] == []


def test_no_form_control_shares_a_name_with_a_form_property() -> None:
    names = set(CONTROL_NAME_PATTERN.findall(render_status_page("0.0.0")))
    # The viewport meta tag carries a name too, harmlessly; only controls matter.
    assert (names - {"viewport"}) & HTML_FORM_ELEMENT_PROPERTIES == set()


def test_the_version_is_escaped() -> None:
    page = render_status_page("<script>alert(1)</script>")
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page
