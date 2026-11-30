# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The login form shows only when logging in is turned on and a V2 is connected, and the kept login
file holds a verifier and never a password."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from login_helpers import keep_login_for
from panda_pwr.page_v2_login import v2_login_section
from panda_pwr.v2_credential import forget_v2_login, load_v2_login, mark_v2_login_refused


def status_with(family: str, turned_on: bool, saved: bool = False) -> dict[str, Any]:
    login = {"turned_on": turned_on, "saved": saved, "refused_because": None}
    return {"firmware": {"family": family}, "v2_login": login}


@pytest.mark.parametrize(
    ("family", "turned_on", "shown"),
    [("v2", True, True), ("v2", False, False), ("stock-v1", True, False)],
)
def test_the_form_shows_only_when_turned_on_for_a_v2(
    family: str, turned_on: bool, shown: bool
) -> None:
    assert ('id="v2-login-form"' in v2_login_section(status_with(family, turned_on))) is shown


def test_the_forget_button_shows_only_with_a_login_kept() -> None:
    assert "v2-login-forget" not in v2_login_section(status_with("v2", True, saved=False))
    assert "v2-login-forget" in v2_login_section(status_with("v2", True, saved=True))


def test_a_kept_login_reads_back_and_is_marked_and_forgotten(tmp_path: Path) -> None:
    kept = tmp_path / "v2-login.json"
    keep_login_for(kept, "fake-v2-password-8812", bytes(range(16)))
    saved = load_v2_login(kept)
    assert saved is not None and saved.refused_because is None
    assert "fake-v2-password-8812" not in kept.read_text()
    mark_v2_login_refused(kept, saved, "wrong password")
    refused = load_v2_login(kept)
    assert refused is not None and refused.refused_because == "wrong password"
    forget_v2_login(kept)
    assert load_v2_login(kept) is None
