# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The standard-library WebSocket client against a pretend V2: it reads, answers pings, and never
sends a message of its own."""

from __future__ import annotations

import time

import pytest
from fake_devices import pretend_stock_v1, pretend_v2, v2_first_message, v2_push
from panda_pwr.settings import PwrAddress
from panda_pwr.websocket_connection import WebSocketClosedError, WebSocketConnection
from panda_pwr.websocket_handshake import WebSocketRefusedError, connect_websocket
from pretend_frames import CLOSE_OPCODE, TEXT_OPCODE, server_frame
from pretend_pwr import PretendPwr, running

PONG_OPCODE = 0xA


def open_to(device: PretendPwr, timeout_seconds: float = 2.0) -> WebSocketConnection:
    raw_socket, early_bytes = connect_websocket(
        PwrAddress("127.0.0.1", device.port), "/ws", timeout_seconds
    )
    return WebSocketConnection(raw_socket, early_bytes)


def wait_for(condition: object, seconds: float = 2.0) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not condition():  # type: ignore[operator]
        time.sleep(0.02)


def test_the_dump_and_the_pushes_arrive_in_order() -> None:
    with running(pretend_v2()) as device:
        connection = open_to(device)
        assert connection.next_text_message() == v2_first_message()
        assert connection.next_text_message() == v2_push(230.5, 120.4)
        connection.close()


def test_a_message_sent_together_with_the_handshake_answer_is_not_lost() -> None:
    device = pretend_v2()
    device.send_first_step_with_handshake = True
    with running(device):
        connection = open_to(device)
        assert connection.next_text_message() == v2_first_message()
        connection.close()


def test_a_fragmented_message_is_put_back_together() -> None:
    with running(pretend_v2([("fragmented", v2_first_message())])) as device:
        connection = open_to(device)
        assert connection.next_text_message() == v2_first_message()
        connection.close()


def test_a_ping_is_answered_and_nothing_but_control_frames_is_ever_sent() -> None:
    script: list[tuple[str, object]] = [("ping", b"still there?"), ("text", v2_push(230.0, 1.0))]
    with running(pretend_v2(script)) as device:
        connection = open_to(device)
        assert connection.next_text_message() == v2_push(230.0, 1.0)
        connection.close()
        wait_for(lambda: CLOSE_OPCODE in device.client_opcodes)
    assert device.client_opcodes == [PONG_OPCODE, CLOSE_OPCODE]
    assert TEXT_OPCODE not in device.client_opcodes


def test_an_idle_timeout_loses_no_half_received_frame() -> None:
    frame = server_frame(0x1, v2_push(229.0, 2.0).encode())
    script: list[tuple[str, object]] = [("raw", frame[:5]), ("sleep", 0.3), ("raw", frame[5:])]
    with running(pretend_v2(script)) as device:
        connection = open_to(device, timeout_seconds=0.1)
        with pytest.raises(TimeoutError):
            connection.next_text_message()
        time.sleep(0.3)
        assert connection.next_text_message() == v2_push(229.0, 2.0)
        connection.close()


def test_a_close_from_the_device_ends_the_connection() -> None:
    with running(pretend_v2([("close", None)])) as device:
        connection = open_to(device)
        with pytest.raises(WebSocketClosedError):
            connection.next_text_message()
        connection.close()


def test_a_device_that_does_not_speak_websocket_is_refused() -> None:
    # A stock V1 answers /ws with a 302 (measured 2026-11-26).
    with running(pretend_stock_v1()) as device, pytest.raises(WebSocketRefusedError):
        open_to(device)


def test_a_command_goes_out_as_one_masked_text_frame() -> None:
    device = pretend_v2([("text", v2_first_message())])
    with running(device):
        connection = open_to(device)
        connection.next_text_message()
        connection.send_text('{"pwr_info": {"sw_usba": 0}}')
        wait_for(lambda: device.client_texts)
        connection.close()
    assert device.client_texts == ['{"pwr_info": {"sw_usba": 0}}']


def test_a_message_past_the_cap_is_never_sent() -> None:
    with running(pretend_v2([("text", v2_first_message())])) as device:
        connection = open_to(device)
        with pytest.raises(WebSocketClosedError):
            connection.send_text("x" * 5000)
        connection.close()


def test_a_message_longer_than_125_bytes_arrives_whole() -> None:
    # A signed command (0.0.19) is past the one-byte length; 0.0.17 refused anything past 125.
    command = '{"pwr_info": {"sw_usba": 0}}' + " " * 200
    with running(pretend_v2([("text", v2_first_message())])) as device:
        connection = open_to(device)
        connection.send_text(command)
        wait_for(lambda: device.client_texts)
        connection.close()
    assert device.client_texts == [command]
