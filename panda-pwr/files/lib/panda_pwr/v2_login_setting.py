# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether the plugin may log in to a V2 with High Security on, and where it keeps that login.

The switch is the toggle `V2_HIGH_SECURITY_LOGIN` in the Bespok3d app, off by default while the
login is an experiment (DESIGN.md 10), read afresh on every use like the address. The daemon writes
a toggle as the text `true` or `false`. The login itself is never a setting: it is entered on the
plugin's own page and kept in its own file (v2_credential.py), so it never passes through the app.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from panda_pwr.v2_credential import load_v2_login

V2_LOGIN_VARIABLE = "V2_HIGH_SECURITY_LOGIN"


@dataclass(frozen=True)
class V2LoginFiles:
    settings: Path | None
    saved_login: Path | None


def v2_login_turned_on(settings_path: Path | None) -> bool:
    if settings_path is None:
        return False
    try:
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(settings, dict) and str(settings.get(V2_LOGIN_VARIABLE, "")).lower() == "true"


def v2_login_summary(files: V2LoginFiles) -> dict[str, object]:
    """For the page and `/status`: whether it is on and whether a login is kept. Never the login."""
    saved = load_v2_login(files.saved_login)
    return {
        "turned_on": v2_login_turned_on(files.settings),
        "saved": saved is not None,
        "refused_because": None if saved is None else saved.refused_because,
    }
