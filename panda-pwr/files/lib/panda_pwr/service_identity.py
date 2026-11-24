# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Who this service is: its name, and the version it reads out of the plugin's manifest."""

from __future__ import annotations

import json
from pathlib import Path

SERVICE_NAME = "panda-pwr"

# Four levels up is the plugin root, in this repo and on the printer alike:
# <plugin>/files/lib/panda_pwr/service_identity.py
MANIFEST_PATH = Path(__file__).resolve().parents[3] / "manifest.json"

UNKNOWN_VERSION = "unknown"


def version_in(manifest_path: Path) -> str:
    """The plugin's version, or "unknown" when the manifest is not where it should be.

    Read rather than copied: the manifest is the release contract, and a second copy here is the
    one that would go stale. A service running outside its plugin tree says it does not know
    rather than guessing, because a wrong version in a bug report costs more than a missing one.
    """
    try:
        return str(json.loads(manifest_path.read_text(encoding="utf-8"))["version"])
    except (OSError, ValueError, KeyError, TypeError):
        return UNKNOWN_VERSION


SERVICE_VERSION = version_in(MANIFEST_PATH)
