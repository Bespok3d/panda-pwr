# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The plugin's page, rendered from the same document `/status` serves.

nginx publishes the service under /panda-pwr/ and strips that prefix before proxying, so the
service never learns what the browser called it. Every URL this page emits is therefore relative;
an absolute one tests fine against the service port and sends the user to the printer's dashboard
through nginx. Everything that is not ours is escaped.
"""

from __future__ import annotations

from html import escape
from typing import Any

from panda_pwr.page_power_off import power_off_section
from panda_pwr.page_style import PAGE_STYLE
from panda_pwr.page_template import HISTORY_TEMPLATE, PAGE_TEMPLATE
from panda_pwr.page_v2_login import v2_login_section

REFRESH_SECONDS = 5
# The states the summary shows calmly. Every other state, and a stale reading, shows as a problem.
CALM_STATES = frozenset({"reading", "connecting"})
NOTHING_KEPT = "No readings are kept: the days of history are set to 0."
NOT_MEASURED = "not measured"


def render_status_page(version: str, status: dict[str, Any]) -> str:
    """The whole page: the live part, the history (charts drawn by the page's scripts), links."""
    return PAGE_TEMPLATE.format(
        style=PAGE_STYLE,
        refresh_seconds=REFRESH_SECONDS,
        version=escape(version),
        live=render_live_fragment(status),
        history=history_section(status.get("history")),
        v2_login=v2_login_section(status),
    )


def render_live_fragment(status: dict[str, Any]) -> str:
    """The part of the page `assets/live.js` fetches again every few seconds from `/live`."""
    return "".join(
        (
            f'<p class="{summary_class(status)}">{escape(status["summary"])}</p>',
            paragraph("problem", status.get("problem")),
            device_paragraph(status),
            native_token_warning(status),
            readings_section(status.get("reading")),
            power_off_section(status),
        )
    )


def history_section(history: dict[str, Any] | None) -> str:
    if history is None:
        return ""
    days = int(history["days"])
    problem = paragraph("problem", history.get("problem"))
    if days == 0:
        return problem + f'<p class="note">{NOTHING_KEPT}</p>'
    return problem + HISTORY_TEMPLATE.format(days=days)


def summary_class(status: dict[str, Any]) -> str:
    reading = status.get("reading")
    not_current = reading is not None and not reading["current"]
    return "status" if status["state"] in CALM_STATES and not not_current else "problem"


def paragraph(css_class: str, text: str | None) -> str:
    if not text:
        return ""
    return f'<p class="{css_class}">{escape(text)}</p>'


def device_paragraph(status: dict[str, Any]) -> str:
    firmware = status.get("firmware")
    if not status.get("address"):
        return ""
    found = "" if firmware is None else f", {firmware['name']} {firmware['version']}".rstrip()
    return paragraph("note", f"Panda PWR at {status['address']}{found}.")


def readings_section(reading: dict[str, Any] | None) -> str:
    """The live readings as tiles, one number each, and the switches in a line under them."""
    if reading is None:
        return ""
    tiles = "".join(
        f'<div class="tile"><div class="tile-label">{escape(label)}</div>'
        f'<div class="tile-value">{escape(value)}</div></div>'
        for label, value in reading_tiles(reading)
    )
    switches = " &middot; ".join(
        f"{escape(label)}: {on_or_off(state)}" for label, state in switch_states(reading)
    )
    missing = missing_note(reading)
    return (
        f'{stale_warning(reading)}<div class="tiles">{tiles}</div>{missing}'
        f'<p class="note">{switches}</p>'
    )


def reading_tiles(reading: dict[str, Any]) -> list[tuple[str, str]]:
    energy_unit = "kWh" if reading["energy_unit_confirmed"] else "kWh (unit not yet confirmed)"
    return [
        ("Power", measured(reading["power_watts"], "{:.1f} W")),
        ("Voltage", measured(reading["voltage_volts"], "{:.1f} V")),
        ("Current", measured(reading["current_amps"], "{:.3f} A")),
        ("Energy counter", measured(reading["energy_kwh"], "{:.3f} " + energy_unit)),
    ]


def measured(value: float | None, form: str) -> str:
    return NOT_MEASURED if value is None else form.format(value)


def missing_note(reading: dict[str, Any]) -> str:
    """Why a tile says "not measured", in our words (dragonpwr.py), one quantity after another."""
    reasons = reading.get("missing") or {}
    if not reasons:
        return ""
    parts = "; ".join(f"{quantity}: {why}" for quantity, why in reasons.items())
    return paragraph("note", f"Not measured by this Panda PWR's firmware ({parts}).")


def switch_states(reading: dict[str, Any]) -> list[tuple[str, bool]]:
    ports = [(port["label"], bool(port["switched_on"])) for port in reading["usb_ports"]]
    return [("Printer power", bool(reading["main_output_on"])), *ports]


def on_or_off(switched_on: bool) -> str:
    return "on" if switched_on else "off"


def stale_warning(reading: dict[str, Any]) -> str:
    if reading["current"]:
        return ""
    return paragraph(
        "problem", f"These readings are {reading['age_seconds']:.0f} seconds old: not current."
    )


def native_token_warning(status: dict[str, Any]) -> str:
    if status.get("native_token_invalid"):
        return paragraph("problem", "The DragonPWR control token setting is invalid.")
    if not status.get("native_web_mode"):
        return ""
    return paragraph(
        "problem",
        "No DragonPWR control token is set in the plugin. If the device also has no token, "
        "anyone on the network can switch it. Setting a control token is recommended.",
    )
