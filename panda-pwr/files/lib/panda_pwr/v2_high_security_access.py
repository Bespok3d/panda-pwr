# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A V2 with High Security on: log in with the kept login, or say what is missing (DESIGN.md 10).

At most one login attempt each time the monitor follows the V2 again, and none at all once the
V2 has refused the kept login: that login is marked, and only a new password entered on the page
brings the attempts back. Logging in is off unless the person turned it on in the Bespok3d app.
"""

from __future__ import annotations

import logging
from functools import partial
from pathlib import Path

from panda_pwr.firmware import DetectedFirmware
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.readers import follow_v2
from panda_pwr.recognition_result import Recognition
from panda_pwr.settings import PwrAddress
from panda_pwr.v2_credential import SavedV2Login, load_v2_login, mark_v2_login_refused
from panda_pwr.v2_login import (
    NOT_PROVEN,
    OTHER_DEVICE,
    PASSWORD_CHANGED,
    WRONG_PASSWORD,
    V2LoginRefusedError,
    V2LoginUnavailableError,
    log_in,
)
from panda_pwr.v2_login_setting import V2LoginFiles, v2_login_turned_on

_log = logging.getLogger("bespok3d.panda_pwr")

LOGIN_TURNED_OFF = (
    "This plugin logs in only when \"Log in with High Security on\" is turned on in its settings "
    "in the Bespok3d app (an experiment). Or turn High Security off on the Panda PWR's own page, "
    "under Settings."
)
NO_LOGIN_KEPT = "Enter the Panda PWR's High Security password below, so the plugin can log in."
REFUSED_SENTENCES = {
    WRONG_PASSWORD: "The Panda PWR did not accept the kept password. Enter it again below.",
    PASSWORD_CHANGED: "The Panda PWR's password was changed. Enter the new one below.",
    OTHER_DEVICE: (
        "A different Panda PWR answers at this address than the one the login was kept for. Enter "
        "its password below."
    ),
    NOT_PROVEN: (
        "The device at this address did not prove it knows the password, so the plugin does not "
        "trust it. Check the address, then enter the password again below."
    ),
}


def v2_with_high_security(
    address: PwrAddress, firmware: DetectedFirmware, files: V2LoginFiles
) -> Recognition:
    if not v2_login_turned_on(files.settings) or files.saved_login is None:
        return needs_login(firmware, LOGIN_TURNED_OFF)
    saved = load_v2_login(files.saved_login)
    if saved is None:
        return needs_login(firmware, NO_LOGIN_KEPT)
    if saved.refused_because is not None:
        return refused(firmware, saved.refused_because)
    return logged_in_follower(address, firmware, files.saved_login, saved)


def logged_in_follower(
    address: PwrAddress, firmware: DetectedFirmware, login_path: Path, saved: SavedV2Login
) -> Recognition:
    try:
        session = log_in(address, saved)
    except V2LoginRefusedError as refusal:
        mark_v2_login_refused(login_path, saved, str(refusal))
        _log.info("the Panda PWR refused the kept login: %s", refusal)
        return refused(firmware, str(refusal))
    except V2LoginUnavailableError as unavailable:
        return needs_login(firmware, f"Not logged in: {unavailable}. Trying again.")
    return Recognition(firmware, partial(follow_v2, login=session))


def needs_login(firmware: DetectedFirmware, sentence: str) -> Recognition:
    return Recognition(firmware, blocked_state=ConnectionState.LOGIN_REQUIRED, problem=sentence)


def refused(firmware: DetectedFirmware, because: str) -> Recognition:
    sentence = REFUSED_SENTENCES.get(because, REFUSED_SENTENCES[WRONG_PASSWORD])
    return Recognition(firmware, blocked_state=ConnectionState.LOGIN_REFUSED, problem=sentence)
