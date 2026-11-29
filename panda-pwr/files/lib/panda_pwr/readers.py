# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Following one Panda PWR until the connection fails or the monitor says stop. Read-only.

The V2 holds one WebSocket open and takes what it pushes: every 4 to 12 s under a load (measured
2026-11-26), only on a change when idle, quiet for up to 56 s (measured 2026-11-28). Nothing is
ever sent on it but the protocol's own control frames, never a ping (the V2 resets the connection
on one). TCP keepalive notices a V2 that is gone (`tcp_keepalive.py`); after a long silence the
connection is dropped and opened again anyway: the V2 sends a full dump on connect, so that brings
a fresh reading.

A stock V1 is asked `GET /update_ele_data` at a steady pace, and DragonPWR `GET /api/v2/state`.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from panda_pwr.device_http import DeviceUnreachableError, get_json_object
from panda_pwr.dragonpwr import DRAGONPWR_STATE_PATH, dragonpwr_reading_from
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.freshness import V2_STALE_AFTER_SECONDS
from panda_pwr.protocols import (
    STOCK_V1_READINGS_PATH,
    V2_WEBSOCKET_PATH,
    stock_v1_reading_from,
    v2_update_from,
)
from panda_pwr.readings import PowerReading
from panda_pwr.settings import PwrAddress
from panda_pwr.tcp_keepalive import turn_on_keepalive
from panda_pwr.websocket_connection import WebSocketClosedError, WebSocketConnection
from panda_pwr.websocket_handshake import WebSocketRefusedError, connect_websocket


@dataclass(frozen=True)
class ReaderTiming:
    # How long one wait for the device may block before the monitor gets a look in.
    idle_tick_seconds: float = 2.0
    # As long as a V2's reading takes to turn stale (freshness.py). TCP keepalive finds a V2 that
    # is gone long before; this only catches a V2 that stays connected and stops sending.
    silence_before_reconnect_seconds: float = V2_STALE_AFTER_SECONDS
    stock_v1_poll_seconds: float = 5.0
    dragonpwr_poll_seconds: float = 5.0
    connect_timeout_seconds: float = 5.0
    # How long a USB switch waits for the Panda PWR to report the new state.
    switch_confirm_seconds: float = 5.0


class ReadingSink(Protocol):
    def take_reading(self, reading: PowerReading) -> None: ...

    def take_firmware_version(self, version: str) -> None: ...

    def take_v2_connection(self, connection: WebSocketConnection | None) -> None: ...

    def should_stop_following(self) -> bool: ...

    def pause(self, seconds: float) -> None: ...


class DeviceSilentError(Exception):
    """The connection stayed open and nothing arrived. The message is ours, safe to show."""


class UnexpectedAnswerError(Exception):
    """The device answered, but not with readings. The message is ours, safe to show."""


def follow_v2(address: PwrAddress, sink: ReadingSink, timing: ReaderTiming) -> None:
    raw_socket, early_bytes = connect_websocket(
        address, V2_WEBSOCKET_PATH, timing.connect_timeout_seconds
    )
    turn_on_keepalive(raw_socket)
    raw_socket.settimeout(timing.idle_tick_seconds)
    connection = WebSocketConnection(raw_socket, early_bytes)
    sink.take_v2_connection(connection)
    try:
        listen_to_v2(connection, sink, timing)
    finally:
        sink.take_v2_connection(None)
        connection.close()


def listen_to_v2(connection: WebSocketConnection, sink: ReadingSink, timing: ReaderTiming) -> None:
    last_message_at = time.monotonic()
    while not sink.should_stop_following():
        try:
            message_text = connection.next_text_message()
        except TimeoutError:
            if time.monotonic() - last_message_at > timing.silence_before_reconnect_seconds:
                raise DeviceSilentError("the Panda PWR stopped sending readings") from None
            continue
        last_message_at = time.monotonic()
        hand_over_v2_update(message_text, last_message_at, sink)


def hand_over_v2_update(message_text: str, received_at: float, sink: ReadingSink) -> None:
    update = v2_update_from(message_text, received_at)
    if update.firmware_version is not None:
        sink.take_firmware_version(update.firmware_version)
    if update.reading is not None:
        sink.take_reading(update.reading)


ReadingParser = Callable[[dict[str, Any], float], PowerReading | None]


def poll_for_readings(
    address: PwrAddress, sink: ReadingSink, poll: tuple[str, ReadingParser, float]
) -> None:
    path, reading_in, pause_seconds = poll
    while not sink.should_stop_following():
        answer = get_json_object(address, path)
        reading = None if answer is None else reading_in(answer, time.monotonic())
        if reading is None:
            raise UnexpectedAnswerError("the Panda PWR answered, but not with readings")
        sink.take_reading(reading)
        sink.pause(pause_seconds)


def follow_stock_v1(address: PwrAddress, sink: ReadingSink, timing: ReaderTiming) -> None:
    poll = (STOCK_V1_READINGS_PATH, stock_v1_reading_from, timing.stock_v1_poll_seconds)
    poll_for_readings(address, sink, poll)


def follow_dragonpwr(address: PwrAddress, sink: ReadingSink, timing: ReaderTiming) -> None:
    poll = (DRAGONPWR_STATE_PATH, dragonpwr_reading_from, timing.dragonpwr_poll_seconds)
    poll_for_readings(address, sink, poll)


Follower = Callable[[PwrAddress, ReadingSink, ReaderTiming], None]

FOLLOWERS: dict[FirmwareFamily, Follower] = {
    FirmwareFamily.V2: follow_v2,
    FirmwareFamily.STOCK_V1: follow_stock_v1,
    FirmwareFamily.COMMUNITY_V1: follow_dragonpwr,
}

# Every way following can end short of a stop. Their messages are ours, except OSError's.
FOLLOWING_FAILURES = (
    OSError,
    DeviceUnreachableError,
    WebSocketRefusedError,
    WebSocketClosedError,
    DeviceSilentError,
    UnexpectedAnswerError,
)
