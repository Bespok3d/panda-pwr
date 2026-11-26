# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Panda PWR's address, as the person typed it in the Bespok3d app.

Read afresh on every use, as Print Scheduler reads its settings, so a changed address takes effect
without restarting the service. The daemon keeps the values in `user_vars.json` beside the plugin.

The app shows a key ending in `_HOST` as a host-and-port field, so what arrives may be an address,
an address and a port, or, typed by hand, a whole `http://` URL. All three are accepted. Anything
else is said to be unusable rather than guessed at. A `.local` name is accepted, but the U1 does
not resolve those (measured 2026-11-26), which the monitor says when it fails to connect.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

HOST_VARIABLE = "PANDA_PWR_HOST"
DEFAULT_HTTP_PORT = 80
HIGHEST_PORT = 65535
PLAIN_HTTP_PREFIX = "http://"

HOST_NAME_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9.-]{0,252}")
HOST_AND_PORT_PATTERN = re.compile(r"(?P<host>[^:]+)(?::(?P<port>\d{1,5}))?")


@dataclass(frozen=True)
class PwrAddress:
    """Where the Panda PWR answers on the LAN."""

    host: str
    port: int = DEFAULT_HTTP_PORT

    def for_display(self) -> str:
        if self.port == DEFAULT_HTTP_PORT:
            return self.host
        return f"{self.host}:{self.port}"


@dataclass(frozen=True)
class AddressSetting:
    """The address if it can be used; otherwise why not. Neither means nobody set one yet."""

    address: PwrAddress | None = None
    problem: str | None = None


NOT_SET = AddressSetting()


def read_address_setting(settings_path: Path | None) -> AddressSetting:
    if settings_path is None:
        return NOT_SET
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return NOT_SET
    if not isinstance(settings, dict):
        return NOT_SET
    return parse_address(str(settings.get(HOST_VARIABLE) or ""))


def parse_address(typed: str) -> AddressSetting:
    trimmed = without_http_prefix(typed.strip()).rstrip("/")
    if not trimmed:
        return NOT_SET
    match = HOST_AND_PORT_PATTERN.fullmatch(trimmed)
    if match is None or not HOST_NAME_PATTERN.fullmatch(match["host"]):
        return unusable(typed)
    port = int(match["port"] or DEFAULT_HTTP_PORT)
    if not 1 <= port <= HIGHEST_PORT:
        return unusable(typed)
    return AddressSetting(address=PwrAddress(match["host"], port))


def without_http_prefix(typed: str) -> str:
    if typed.lower().startswith(PLAIN_HTTP_PREFIX):
        return typed[len(PLAIN_HTTP_PREFIX) :]
    return typed


def unusable(typed: str) -> AddressSetting:
    return AddressSetting(
        problem=(
            f"The Panda PWR address {typed!r} cannot be used. Enter its IP address in the "
            "Bespok3d app, for example 192.0.2.10, with a port only if you changed it."
        )
    )
