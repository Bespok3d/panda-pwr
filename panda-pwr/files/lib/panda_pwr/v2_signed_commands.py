# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Commands to a V2 logged in with High Security on, signed as its own page signs them.

Measured on 2026-11-30: logged in, a plain USB command over `/ws` is not taken (the switch was never
confirmed). Read in the V2's page: once logged in, each command goes in an envelope, `seq` a number
that rises by one per command within the session, starting at 1, `payload` the command's own text,
and `mac` an HMAC-SHA256 with the session key over `PWR-WEB-WS-V1:<seq>:<payload>`.

A class because the sequence is state that lives as long as one logged-in connection.
"""

from __future__ import annotations

import json
import threading

from panda_pwr.v2_auth_protocol import signed

COMMAND_CONTEXT = "PWR-WEB-WS-V1:"
LAST_SEQUENCE = 0xFFFFFFFF


class V2CommandSigner:
    def __init__(self, session_key: bytes) -> None:
        self._session_key = session_key
        self._sequence = 0
        self._numbering = threading.Lock()

    def envelope(self, command_text: str) -> str:
        with self._numbering:
            if self._sequence >= LAST_SEQUENCE:
                raise OSError("the login's command numbers are used up; it logs in again")
            self._sequence += 1
            sequence = self._sequence
        mac = signed(self._session_key, f"{COMMAND_CONTEXT}{sequence}:{command_text}").hex()
        return json.dumps(
            {"seq": sequence, "payload": command_text, "mac": mac}, separators=(",", ":")
        )
