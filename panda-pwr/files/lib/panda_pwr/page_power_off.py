# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The power-off after a print on the page: where it stands, the time left, Cancel while one is
under way, and how the last one ended. Part of the live fragment, so it refreshes with the
readings. `assets/after_print.js` sends Cancel with the header the route wants, and shows the times
in the browser's own time zone."""

from __future__ import annotations

from html import escape
from typing import Any

SECTION = """<section id="power-off" aria-labelledby="power-off-title">
<h2 id="power-off-title">Power off after print</h2>
<div class="panel">
<p class="{summary_class}">{summary}</p>
{details}</div>
</section>
"""
CANCEL_BUTTON = (
    '<p><button type="button" class="primary" id="power-off-cancel">Cancel</button></p>'
    '<p class="note" id="power-off-message" role="status" aria-live="polite"></p>'
)
OUTCOME_WORDS = {
    "counting": "Countdown armed",
    "ended": "Switched off",
    "cancelled": "Cancelled",
    "gave-up": "Stayed on",
}


def power_off_section(status: dict[str, Any]) -> str:
    power_off = status.get("power_off")
    if power_off is None:
        return ""
    problem_lines = [power_off.get("unavailable"), *power_off.get("problems", [])]
    details = "".join(
        (
            time_left(power_off),
            note(power_off.get("note")),
            "".join(paragraph("problem", line) for line in problem_lines if line),
            CANCEL_BUTTON if power_off["can_cancel"] else "",
            last_power_off(power_off.get("last")),
        )
    )
    under_way = power_off["can_cancel"] or power_off.get("armed")
    summary_class = "problem" if under_way else "panel-state"
    return SECTION.format(
        summary_class=summary_class, summary=escape(power_off["summary"]), details=details
    )


def time_left(power_off: dict[str, Any]) -> str:
    seconds = power_off.get("seconds_left")
    if seconds is None:
        return ""
    minutes, rest = divmod(int(seconds), 60)
    return paragraph("tile-value", f"{minutes}:{rest:02d}")


def note(text: str | None) -> str:
    return paragraph("note", text)


def last_power_off(last: dict[str, Any] | None) -> str:
    if last is None:
        return ""
    when = escape(last["recorded_at"])
    words = OUTCOME_WORDS.get(last["outcome"], last["outcome"])
    return (
        f'<p class="note">Last: {escape(words)} at <time datetime="{when}">{when}</time>. '
        f"{escape(last['reason'])}</p>"
    )


def paragraph(css_class: str, text: str | None) -> str:
    if not text:
        return ""
    return f'<p class="{css_class}">{escape(text)}</p>'
