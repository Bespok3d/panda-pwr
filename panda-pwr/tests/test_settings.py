# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The address setting: what the app may hand over, and what is refused rather than guessed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from panda_pwr.settings import NOT_SET, PwrAddress, parse_address, read_address_setting


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("192.0.2.10", PwrAddress("192.0.2.10", 80)),
        (" 192.0.2.10 ", PwrAddress("192.0.2.10", 80)),
        ("192.0.2.10:8080", PwrAddress("192.0.2.10", 8080)),
        ("http://192.0.2.10/", PwrAddress("192.0.2.10", 80)),
        ("HTTP://pwr.example:81", PwrAddress("pwr.example", 81)),
        ("PandaPWRV2.local", PwrAddress("PandaPWRV2.local", 80)),
    ],
)
def test_an_address_the_app_may_hand_over_is_used(typed: str, expected: PwrAddress) -> None:
    assert parse_address(typed).address == expected


@pytest.mark.parametrize(
    "typed", ["https://192.0.2.10", "192.0.2.10:99999", "192.0.2.10:0", "pwr example", "[::1]"]
)
def test_an_address_that_cannot_be_used_says_so(typed: str) -> None:
    setting = parse_address(typed)
    assert setting.address is None
    assert setting.problem is not None and "cannot be used" in setting.problem


def test_an_empty_address_is_simply_not_set() -> None:
    assert parse_address("   ") == NOT_SET


def test_the_address_is_read_from_the_daemon_s_file(tmp_path: Path) -> None:
    settings = tmp_path / "user_vars.json"
    settings.write_text(json.dumps({"PANDA_PWR_HOST": "192.0.2.10"}), encoding="utf-8")
    assert read_address_setting(settings).address == PwrAddress("192.0.2.10")


def test_a_missing_or_broken_settings_file_means_not_set(tmp_path: Path) -> None:
    assert read_address_setting(None) == NOT_SET
    assert read_address_setting(tmp_path / "absent.json") == NOT_SET
    broken = tmp_path / "broken.json"
    broken.write_text("{ not json", encoding="utf-8")
    assert read_address_setting(broken) == NOT_SET
    listed = tmp_path / "listed.json"
    listed.write_text("[]", encoding="utf-8")
    assert read_address_setting(listed) == NOT_SET
