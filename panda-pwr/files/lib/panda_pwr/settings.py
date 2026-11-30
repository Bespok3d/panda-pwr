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
from typing import Any

from panda_pwr.native_validation import MAX_TOKEN_LENGTH, printable_nonspace

HOST_VARIABLE = "PANDA_PWR_HOST"
TOKEN_VARIABLE = "DRAGONPWR_CONTROL_TOKEN"
# What DragonPWR takes in its auth header when it has no token. It is also the setting's default:
# the daemon a printer runs today (0.14) refuses an empty text setting when settings are saved.
WEB_MODE_TOKEN = "web"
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


def read_settings_document(settings_path: Path | None) -> dict[str, Any] | None:
    if settings_path is None:
        return None
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return settings if isinstance(settings, dict) else None


def configured_control_token(settings_path: Path | None, address: PwrAddress) -> str | None:
    """Read token and target from one document; malformed is not empty."""
    settings = read_settings_document(settings_path)
    if settings is None or parse_address(str(settings.get(HOST_VARIABLE) or "")).address != address:
        return None
    token = settings.get(TOKEN_VARIABLE, "")
    if not isinstance(token, str):
        return None
    return token if token == "" or printable_nonspace(token, MAX_TOKEN_LENGTH) else None


def control_header_for_token(token: str) -> str:
    return token or WEB_MODE_TOKEN


def is_web_mode(token: str | None) -> bool:
    """No token in use: the setting left empty or at its default."""
    return token in ("", WEB_MODE_TOKEN)
