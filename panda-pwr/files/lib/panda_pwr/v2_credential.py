# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The V2 login the plugin keeps, entered on its own page: the verifier, never the password.

Kept in the plugin's own directory, which an uninstall removes and an update keeps, in a file only
its owner can read. When the V2 refuses it, or its salt changed (the password was changed), the file
is marked refused so the plugin never tries it again: a refused login is retried only after a new
password is entered. The verifier still logs in to the V2, so it is never logged, shown or served.
"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, replace
from pathlib import Path

OWNER_ONLY = 0o600


@dataclass(frozen=True)
class SavedV2Login:
    salt_hex: str
    rounds: int
    verifier_hex: str
    # Which V2 it was entered for (v2_identity.py): a hash, not the device's own values.
    device_hex: str
    # Our word for why the V2 would not take it any more; None while it is good.
    refused_because: str | None = None


def load_v2_login(path: Path | None) -> SavedV2Login | None:
    if path is None:
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
        return SavedV2Login(
            str(document["salt_hex"]),
            int(document["rounds"]),
            str(document["verifier_hex"]),
            str(document["device_hex"]),
            document.get("refused_because"),
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


def save_v2_login(path: Path, login: SavedV2Login) -> None:
    """Written beside the old file and moved over it, so a reader never sees half of one."""
    incoming = path.with_name(path.name + ".incoming")
    descriptor = os.open(incoming, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, OWNER_ONLY)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(asdict(login), stream)
    os.chmod(incoming, OWNER_ONLY)
    os.replace(incoming, path)


def mark_v2_login_refused(path: Path, login: SavedV2Login, because: str) -> None:
    save_v2_login(path, replace(login, refused_because=because))


def forget_v2_login(path: Path) -> None:
    path.unlink(missing_ok=True)
