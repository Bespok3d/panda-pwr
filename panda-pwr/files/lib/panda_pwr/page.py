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

from panda_pwr.page_template import PAGE_TEMPLATE

REFRESH_SECONDS = 5
# The states the summary shows calmly. Every other state, and a stale reading, shows as a problem.
CALM_STATES = frozenset({"reading", "connecting"})


def render_status_page(version: str, status: dict[str, Any]) -> str:
    return PAGE_TEMPLATE.format(
        refresh_seconds=REFRESH_SECONDS,
        version=escape(version),
        summary_class=summary_class(status),
        summary=escape(status["summary"]),
        problem=paragraph("problem", status.get("problem")),
        device=device_paragraph(status),
        readings=readings_section(status.get("reading")),
        history=history_section(status.get("history")),
    )


def history_section(history: dict[str, Any] | None) -> str:
    if history is None:
        return ""
    days = int(history["days"])
    kept = (
        f"Readings are kept for {days} days, one row a minute: "
        '<a href="history">as JSON</a> &middot; <a href="metrics">for Prometheus</a>.'
        if days > 0
        else "No readings are kept: the days of history are set to 0."
    )
    return paragraph("problem", history.get("problem")) + f'<p class="note">{kept}</p>'


def summary_class(status: dict[str, Any]) -> str:
    reading = status.get("reading")
    stale = reading is not None and reading["stale"]
    return "status" if status["state"] in CALM_STATES and not stale else "problem"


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
    if reading is None:
        return ""
    rows = "".join(
        f"<tr><th>{escape(label)}</th><td>{escape(value)}</td></tr>"
        for label, value in reading_rows(reading)
    )
    return f"{stale_warning(reading)}<table>{rows}</table>"


def reading_rows(reading: dict[str, Any]) -> list[tuple[str, str]]:
    energy_unit = "kWh" if reading["energy_unit_confirmed"] else "kWh (unit not yet confirmed)"
    rows = [
        ("Voltage", f"{reading['voltage_volts']:.1f} V"),
        ("Current", f"{reading['current_amps']:.3f} A"),
        ("Power", f"{reading['power_watts']:.1f} W"),
        ("Energy used", f"{reading['energy_kwh']:.3f} {energy_unit}"),
        ("Printer power", on_or_off(reading["main_output_on"])),
    ]
    rows += [(port["label"], on_or_off(port["switched_on"])) for port in reading["usb_ports"]]
    return rows


def on_or_off(switched_on: bool) -> str:
    return "on" if switched_on else "off"


def stale_warning(reading: dict[str, Any]) -> str:
    if not reading["stale"]:
        return ""
    return paragraph(
        "problem", f"These readings are {reading['age_seconds']:.0f} seconds old: not current."
    )
