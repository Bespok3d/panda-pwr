# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether a V2 has High Security on, asked before following it (DESIGN.md 10).

Measured on 2026-11-29 (a V2 on firmware V1.0.0, API 4): with High Security on and no login,
`/device-info` still answers, `/auth/status` answers `enabled` true and `authenticated` false, the
data paths redirect to `/login`, and `/ws` opens but sends nothing. So the V2 is recognized, and
`/auth/status` says why it cannot be read; without asking, the page could only say the connection
dropped. Without a login it does not open `/ws` at all then; with one (since 0.0.19, turned on in
the settings), it logs in first (v2_high_security_access.py).

Only the two flags are read from the answer, which also carries a session id: nothing else is kept.
Any other answer (none, not JSON, flags missing) counts as no login needed, so following goes on as
before.
"""

from __future__ import annotations

from panda_pwr.device_http import get_json_object
from panda_pwr.settings import PwrAddress

V2_AUTH_STATUS_PATH = "/auth/status"


def v2_login_required(address: PwrAddress) -> bool:
    """Raises DeviceUnreachableError when nothing answers at all."""
    auth_status = get_json_object(address, V2_AUTH_STATUS_PATH)
    if auth_status is None:
        return False
    return auth_status.get("enabled") is True and auth_status.get("authenticated") is not True
