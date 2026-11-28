# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""TCP keepalive on the V2's WebSocket, so a quiet V2 is told apart from a lost one.

An idle V2 pushes only when a value changes and was quiet for up to 56 s (measured 2026-11-28), so
silence alone cannot say it is gone. It ignores a WebSocket ping and resets the connection on a
second one (measured the same day), so nothing is ever sent on the WebSocket to ask. Keepalive is
the operating system's own probe: the V2's network stack answers it, nothing reaches its WebSocket,
and a V2 off mains is noticed about 25 s after its last message (measured: 25 s).
"""

from __future__ import annotations

import socket

KEEPALIVE_IDLE_SECONDS = 10
KEEPALIVE_INTERVAL_SECONDS = 5
KEEPALIVE_PROBES = 3

# Linux names the idle time TCP_KEEPIDLE (the printer); macOS, where tests also run, TCP_KEEPALIVE.
IDLE_OPTION_NAMES = ("TCP_KEEPIDLE", "TCP_KEEPALIVE")


def idle_option() -> int | None:
    for option_name in IDLE_OPTION_NAMES:
        if hasattr(socket, option_name):
            return int(getattr(socket, option_name))
    return None


def turn_on_keepalive(connection: socket.socket) -> None:
    connection.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    tcp_options = (
        (idle_option(), KEEPALIVE_IDLE_SECONDS),
        (getattr(socket, "TCP_KEEPINTVL", None), KEEPALIVE_INTERVAL_SECONDS),
        (getattr(socket, "TCP_KEEPCNT", None), KEEPALIVE_PROBES),
    )
    for option, value in tcp_options:
        if option is not None:
            connection.setsockopt(socket.IPPROTO_TCP, option, value)
