# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Moonraker fragment: two USB devices, each pointing at a route the service serves, locked
while printing, and no device for the main output."""

from __future__ import annotations

import configparser
import json
import re
from pathlib import Path
from typing import Any

from panda_pwr.server import GET_ROUTES, POST_ROUTES

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
FRAGMENT_PATH = PLUGIN_ROOT / "files" / "moonraker" / "panda-pwr.cfg"
MANIFEST: dict[str, Any] = json.loads((PLUGIN_ROOT / "manifest.json").read_text(encoding="utf-8"))
SERVICE_PORT = MANIFEST["install"]["service"][0]["ports"][0]
LOOPBACK_URL = re.compile(r"http://127\.0\.0\.1:(\d+)(/\S*)")


def fragment() -> configparser.ConfigParser:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(FRAGMENT_PATH.read_text(encoding="utf-8"))
    return parser


def test_there_are_exactly_the_two_usb_devices() -> None:
    assert fragment().sections() == ["power panda_pwr_usb_a", "power panda_pwr_usb_c"]


def test_every_device_is_locked_while_printing() -> None:
    for section in fragment().values():
        if section.name == "DEFAULT":
            continue
        assert section["type"] == "http"
        assert section.getboolean("locked_while_printing") is True


def test_no_option_the_u1_s_moonraker_does_not_know() -> None:
    # Measured 2026-11-26 on a U1: "Unparsed config option 'poll_interval: 10'", which its Moonraker
    # says will one day be a startup error.
    for section in fragment().values():
        assert "poll_interval" not in section


def test_every_url_is_a_route_the_service_serves_on_its_port() -> None:
    for section in fragment().values():
        if section.name == "DEFAULT":
            continue
        for option, routes in (("on_url", POST_ROUTES), ("off_url", POST_ROUTES),
                               ("status_url", GET_ROUTES)):
            match = LOOPBACK_URL.fullmatch(section[option])
            assert match is not None, section[option]
            assert int(match[1]) == SERVICE_PORT
            assert match[2] in routes, section[option]


def test_the_fragment_is_placed_and_moonraker_restarted() -> None:
    placed = [entry["src"] for entry in MANIFEST["install"]["place"]]
    assert "files/moonraker/panda-pwr.cfg" in placed
    assert "moonraker-config" in MANIFEST["permissions"]
    assert "moonraker" in MANIFEST["install"]["restart"]


def test_no_device_or_route_names_the_main_output() -> None:
    assert "sw_power" not in FRAGMENT_PATH.read_text(encoding="utf-8")
    assert all("power" not in path for path in [*GET_ROUTES, *POST_ROUTES])


def test_expressions_use_moonraker_s_single_braces() -> None:
    # Moonraker's templates delimit an expression with { } (its docs' examples end in
    # `{resp["state"]}`). Measured 2026-11-26 on a U1: `{{ response.json()["state"] }}` failed to
    # load both devices with "expected token ':', got '}'".
    text = FRAGMENT_PATH.read_text(encoding="utf-8")
    assert "{{" not in text and "}}" not in text
    for section in fragment().values():
        if section.name != "DEFAULT":
            assert section["response_template"].strip().endswith('{response.json()["state"]}')


def test_every_switch_is_posted_with_a_body() -> None:
    # Measured 2026-11-26 on a U1: a POST without a body never left Moonraker, its HTTP client
    # raised "Body must not be None for method POST" and Fluidd said "Error Setting Device Status".
    for section in fragment().values():
        if section.name == "DEFAULT":
            continue
        request = section["request_template"]
        assert 'set_method("POST")' in request
        assert "set_body(" in request.split('set_method("POST")', 1)[1].split("{% endif %}", 1)[0]
