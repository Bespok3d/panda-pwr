# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Recognizing the firmware by asking it, never by a status code alone (DESIGN.md 10)."""

from __future__ import annotations

import errno
import socket

import pytest
from fake_devices import (
    FAKE_SECRETS,
    as_json,
    pretend_community_v1,
    pretend_stock_v1,
    pretend_unknown_device,
    pretend_v2,
)
from panda_pwr.device_http import DeviceUnreachableError, why_unreachable
from panda_pwr.firmware import DetectedFirmware, FirmwareFamily, detect_firmware
from panda_pwr.native_follow import NativeFollowState
from panda_pwr.settings import PwrAddress
from pretend_pwr import Answer, PretendPwr, running


def detected_at(device: PretendPwr) -> DetectedFirmware | None:
    with running(device) as served:
        found = detect_firmware(PwrAddress("127.0.0.1", served.port))
        assert all(line.startswith("GET ") for line in served.request_lines)
        return found


def test_a_v2_is_recognized_by_its_model() -> None:
    assert detected_at(pretend_v2()) == DetectedFirmware(FirmwareFamily.V2, "V1.0.0")


def test_a_stock_v1_is_recognized_and_only_its_version_is_kept() -> None:
    found = detected_at(pretend_stock_v1())
    assert found == DetectedFirmware(FirmwareFamily.STOCK_V1, "V1.0.0.1 Mar  8 2025")
    assert [secret for secret in FAKE_SECRETS if secret in repr(found)] == []


def test_the_community_firmware_is_recognized_before_its_placeholders_pass_for_stock() -> None:
    found = detected_at(pretend_community_v1())
    assert found is not None and found.family == FirmwareFamily.COMMUNITY_V1
    assert found.version == "0.0.1-synthetic"
    assert found.native_identity is not None and found.native_identity.can_switch_usb()
    assert found.has_readings()


def test_dragonpwr_without_the_v1_s_capabilities_is_named_and_not_read() -> None:
    # DragonPWR on the V2's hardware advertises polling alone, with no meter or outputs to read.
    found = detected_at(pretend_community_v1(capabilities=["polling"]))
    assert found is not None and found.family == FirmwareFamily.COMMUNITY_V1
    assert not found.has_readings()


def test_an_api_v2_info_that_is_not_dragonpwr_is_not_taken_for_it() -> None:
    device = pretend_community_v1()
    device.answers["/api/v2/info"] = as_json({"product": "something-else"})
    assert detected_at(device) is None


def test_a_device_answering_every_path_with_a_page_is_not_recognized() -> None:
    assert detected_at(pretend_unknown_device()) is None


def test_nothing_answering_raises_with_a_sentence_of_ours() -> None:
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        closed_port = unused.getsockname()[1]
    with pytest.raises(DeviceUnreachableError, match="refused the connection"):
        detect_firmware(PwrAddress("127.0.0.1", closed_port))


def test_a_device_gone_from_the_network_is_said_in_words() -> None:
    # Seen 2026-11-26: the V2 off mains gave "could not be reached (OSError)".
    sentence = why_unreachable(
        PwrAddress("192.0.2.10"), OSError(errno.EHOSTUNREACH, "No route to host")
    )
    assert sentence.startswith("192.0.2.10 is not on the network right now")
    assert "OSError" not in sentence


@pytest.mark.parametrize("family", [FirmwareFamily.STOCK_V1, FirmwareFamily.V2])
def test_remembered_native_address_recognizes_replacement(family: FirmwareFamily) -> None:
    native = NativeFollowState()
    replacement = pretend_stock_v1() if family == FirmwareFamily.STOCK_V1 else pretend_v2()
    with running(pretend_community_v1()) as device:
        address = PwrAddress("127.0.0.1", device.port)
        original = native.detect(address)
        assert original is not None and original.family == FirmwareFamily.COMMUNITY_V1
        device.answers = replacement.answers
        device.fallback = replacement.fallback
        found = native.detect(address)
        assert found is not None and found.family == family
        assert native.address is None
    assert not device.posted


@pytest.mark.parametrize(
    "reply",
    [
        Answer("401 Unauthorized"),
        Answer("403 Forbidden"),
        Answer("500 Internal Server Error"),
        Answer(body=b"not json"),
        as_json({"product": "dragonpwr"}),
    ],
)
def test_ambiguous_native_probe_does_not_select_stock(reply: Answer) -> None:
    native = NativeFollowState()
    with running(pretend_community_v1()) as device:
        address = PwrAddress("127.0.0.1", device.port)
        original = native.detect(address)
        assert original is not None
        native_info = device.answers["/api/v2/info"]
        device.answers.update(pretend_stock_v1().answers)
        device.answers["/api/v2/info"] = reply
        before = len(device.request_lines)
        found = native.detect(address)
        assert found is None or found.family == FirmwareFamily.COMMUNITY_V1
        assert native.address == address
        assert not any("/get_state" in line for line in device.request_lines[before:])
        device.answers["/api/v2/info"] = native_info
        assert native.detect(address) == original
    assert not device.posted


@pytest.mark.parametrize("initial", ["302 Found", "404 Not Found"])
@pytest.mark.parametrize(
    "later",
    [
        Answer("401 Unauthorized"),
        Answer("403 Forbidden"),
        Answer("500 Internal Server Error"),
        Answer(body=b"not json"),
    ],
)
def test_conflicting_native_probes_veto_replacement(initial: str, later: Answer) -> None:
    native = NativeFollowState()
    with running(pretend_community_v1()) as device:
        address = PwrAddress("127.0.0.1", device.port)
        original = native.detect(address)
        assert original is not None and original.family == FirmwareFamily.COMMUNITY_V1
        device.answers.update(pretend_stock_v1().answers)
        replies = iter([Answer(initial), later])

        def answer_probe(
            controller: PretendPwr, method: str, path: str,
            headers: dict[str, str], body: bytes,
        ) -> Answer | None:
            return next(replies) if path == "/api/v2/info" else None

        device.on_request = answer_probe
        assert native.detect(address) is None
        assert native.address == address
    assert not device.posted
