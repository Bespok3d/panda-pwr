# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Logging in to a V2 with High Security on (0.0.19): only when turned on, with a password entered
on the page, tried once, kept as a verifier and never as the password, and never tried again once
the V2 refuses it. Against a pretend V2 whose login is written on its own (pretend_v2_login.py)."""

from __future__ import annotations

import json
import logging
import stat
import time
from pathlib import Path

import pytest
from login_helpers import keep_login_for, login_settings_for, post_form, serving
from monitor_helpers import SWITCHING_TIMING, monitoring, snapshot_when
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.page import render_status_page
from panda_pwr.status import status_document
from panda_pwr.usb_ports import UsbPortName
from panda_pwr.usb_switch import switch_usb_port
from panda_pwr.v2_credential import load_v2_login
from pretend_pwr import running
from pretend_v2_login import (
    FAKE_SESSION_COOKIE,
    FAKE_V2_PASSWORD,
    PretendV2Login,
    pretend_v2_with_high_security,
)

LOGIN_STATES = (ConnectionState.LOGIN_REQUIRED, ConnectionState.LOGIN_REFUSED)


def test_with_logging_in_turned_off_nothing_is_tried(tmp_path: Path) -> None:
    login = PretendV2Login()
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port, turned_on=False),
        saved_login=tmp_path / "v2-login.json",
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state in LOGIN_STATES)
    assert snapshot.state == ConnectionState.LOGIN_REQUIRED
    assert snapshot.problem is not None and "Log in with High Security on" in snapshot.problem
    assert login.logins_tried == 0 and device.websocket_connections == 0


def test_turned_on_with_nothing_kept_asks_for_the_password(tmp_path: Path) -> None:
    login = PretendV2Login()
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=tmp_path / "v2-login.json"
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state in LOGIN_STATES)
    assert snapshot.problem is not None
    assert "Enter the Panda PWR's High Security" in snapshot.problem
    assert login.logins_tried == 0


def test_a_password_entered_on_the_page_is_kept_as_a_verifier_and_the_v2_is_read(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor, serving(monitor) as server:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED)
        status_code, answer = post_form(server, "/v2-login", f"password={FAKE_V2_PASSWORD}")
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        status = status_document(snapshot, time.monotonic())
        status["v2_login"] = {"turned_on": True, "saved": True, "refused_because": None}
    assert (status_code, answer["saved"]) == (200, True)
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600
    assert snapshot.reading is not None and snapshot.reading.power_watts == 120.4
    assert set(login.origins_seen) == {f"http://127.0.0.1:{device.port}"}
    verifier_hex = json.loads(kept.read_text())["verifier_hex"]
    everything_shown = json.dumps(status) + render_status_page("0.0.0", status) + caplog.text
    for secret in (FAKE_V2_PASSWORD, FAKE_SESSION_COOKIE, verifier_hex):
        assert secret not in everything_shown
    assert FAKE_V2_PASSWORD not in kept.read_text()


def test_a_wrong_password_on_the_page_is_tried_once_and_not_kept(tmp_path: Path) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor, serving(monitor) as server:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED)
        status_code, answer = post_form(server, "/v2-login", "password=not-the-password")
    assert (status_code, answer["saved"]) == (422, False)
    assert "not-the-password" not in json.dumps(answer)
    assert not kept.exists() and login.logins_tried == 1


def test_a_kept_login_the_v2_refuses_is_marked_and_never_tried_again(tmp_path: Path) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, "an-older-password", login.salt)
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REFUSED)
        time.sleep(2.5)  # The monitor's first retries come 0.5 and 2 s later.
        snapshot = monitor.snapshot()
    saved = load_v2_login(kept)
    assert saved is not None and saved.refused_because == "wrong password"
    assert snapshot.state == ConnectionState.LOGIN_REFUSED and login.logins_tried == 1


def test_a_changed_salt_asks_for_the_new_password_without_trying(tmp_path: Path) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, FAKE_V2_PASSWORD, bytes(16))
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REFUSED)
    assert snapshot.problem is not None and "password was changed" in snapshot.problem
    assert login.logins_tried == 0


def test_a_device_that_cannot_prove_the_password_is_not_read(tmp_path: Path) -> None:
    login = PretendV2Login(impostor=True)
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, FAKE_V2_PASSWORD, login.salt)
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REFUSED)
    assert snapshot.problem is not None and "did not prove" in snapshot.problem
    assert device.websocket_connections == 0


def test_the_kept_login_can_be_forgotten(tmp_path: Path) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, FAKE_V2_PASSWORD, login.salt)
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor, serving(monitor) as server:
        assert post_form(server, "/v2-login/forget", "")[0] == 200
    assert not kept.exists()


@pytest.mark.parametrize(
    ("turned_on", "form", "expected_status"),
    [(False, f"password={FAKE_V2_PASSWORD}", 409), (True, "password=short", 400), (True, "", 400)],
)
def test_the_form_refuses_before_trying_anything(
    tmp_path: Path, turned_on: bool, form: str, expected_status: int
) -> None:
    login = PretendV2Login()
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port, turned_on), saved_login=tmp_path / "v2-login.json"
    ) as monitor, serving(monitor) as server:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED)
        status_code, answer = post_form(server, "/v2-login", form)
    assert (status_code, answer["saved"]) == (expected_status, False)
    assert login.logins_tried == 0


def test_a_usb_port_is_switched_with_signed_commands_while_logged_in(tmp_path: Path) -> None:
    # Measured on his V2 with 0.0.19's first build: a plain command is not taken once logged in.
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, FAKE_V2_PASSWORD, login.salt)
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), SWITCHING_TIMING, saved_login=kept
    ) as monitor:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        assert switch_usb_port(monitor, UsbPortName.USB_C, True) is True
        assert switch_usb_port(monitor, UsbPortName.USB_C, False) is False
    envelopes = [json.loads(text) for text in device.client_texts]
    assert [envelope["seq"] for envelope in envelopes] == [1, 2]
    assert envelopes[0]["payload"] == '{"pwr_info": {"sw_usbc": 1}}'
    assert login.commands_ignored == 0


def test_saving_shows_the_login_at_once_and_forgetting_drops_the_session(tmp_path: Path) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor, serving(monitor) as server:
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED)
        post_form(server, "/v2-login", f"password={FAKE_V2_PASSWORD}")
        right_after = monitor.snapshot()
        snapshot_when(monitor, lambda seen: seen.state == ConnectionState.READING)
        post_form(server, "/v2-login/forget", "")
        after_forgetting = snapshot_when(
            monitor, lambda seen: seen.state == ConnectionState.LOGIN_REQUIRED
        )
    # 0.0.19's first build kept showing the old state until the next retry, and kept reading after
    # the login was forgotten.
    assert right_after.state != ConnectionState.LOGIN_REQUIRED
    assert after_forgetting.problem is not None
    assert "Enter the Panda PWR" in after_forgetting.problem


@pytest.mark.parametrize(
    "page_headers",
    [{}, {"X-Panda-PWR-Form": "1", "Origin": "http://elsewhere.example"}],
)
def test_requests_from_other_sites_are_refused(
    tmp_path: Path, page_headers: dict[str, str]
) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, FAKE_V2_PASSWORD, login.salt)
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor, serving(monitor) as server:
        for path, form in (("/v2-login", f"password={FAKE_V2_PASSWORD}"), ("/v2-login/forget", "")):
            assert post_form(server, path, form, page_headers)[0] == 403
    assert kept.exists()


def test_a_kept_login_is_never_used_on_a_different_device(tmp_path: Path) -> None:
    login = PretendV2Login()
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, FAKE_V2_PASSWORD, login.salt, device_hex="0" * 64)
    with running(pretend_v2_with_high_security(login)) as device, monitoring(
        login_settings_for(tmp_path, device.port), saved_login=kept
    ) as monitor:
        snapshot = snapshot_when(monitor, lambda seen: seen.state == ConnectionState.LOGIN_REFUSED)
    assert snapshot.problem is not None and "different Panda PWR" in snapshot.problem
    assert login.logins_tried == 0
