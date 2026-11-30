# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""A pretend V2 with High Security on: its login, written here on its own from the protocol (not
with the plugin's code), so the plugin's half is checked against an independent other half.

Shaped after what was read in the V2's page and measured on 2026-11-30: a challenge kept for its
lifetime, the same salt each time, 20000 rounds, an Origin check, a `PWRSESSION` cookie, and a
`/ws` that speaks only to that cookie.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from dataclasses import dataclass, field

from fake_devices import as_json, pretend_v2, v2_auth_status
from pretend_pwr import Answer, PretendPwr

FAKE_V2_PASSWORD = "fake-v2-password-8812"
FAKE_SESSION_COOKIE = "PWRSESSION=fake-session-cookie-6604"
FAKE_CHALLENGE = "00112233445566778899aabbccddeeff"
FAKE_NONCE = "ffeeddccbbaa99887766554433221100"


def refusal(status: str, error: str) -> Answer:
    return Answer(status, body=json.dumps({"ok": False, "error": error}).encode())


def sign(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


@dataclass
class PretendV2Login:
    password: str = FAKE_V2_PASSWORD
    salt: bytes = bytes(range(16))
    rounds: int = 20000
    # Set to prove the plugin checks the V2's own proof: an impostor answers with a wrong one.
    impostor: bool = False
    logins_tried: int = 0
    origins_seen: list[str] = field(default_factory=list)
    last_sequence: int = 0
    commands_ignored: int = 0

    def verifier(self) -> bytes:
        return hashlib.pbkdf2_hmac("sha256", self.password.encode(), self.salt, self.rounds)

    def answer(
        self, device: PretendPwr, method: str, path: str, headers: dict[str, str], body: bytes
    ) -> Answer | None:
        logged_in = headers.get("cookie") == FAKE_SESSION_COOKIE
        if path == "/auth/status":
            return as_json({**v2_auth_status(high_security_on=True), "authenticated": logged_in})
        if path == "/auth/web_challenge":
            return as_json(
                {"ok": True, "version": 1, "challenge": FAKE_CHALLENGE, "salt": self.salt.hex(),
                 "iterations": self.rounds, "ttl_ms": 60000}
            )
        if path == "/login" and method == "POST":
            return self.log_in(device, headers, body)
        return None

    def log_in(self, device: PretendPwr, headers: dict[str, str], body: bytes) -> Answer:
        self.logins_tried += 1
        self.origins_seen.append(headers.get("origin", ""))
        if headers.get("origin") != f"http://127.0.0.1:{device.port}":
            return refusal("403 Forbidden", "origin_invalid")
        sent = json.loads(body)
        expected = sign(self.verifier(), "PWR-WEB-LOGIN-V1:" + FAKE_CHALLENGE).hex()
        if sent.get("challenge") != FAKE_CHALLENGE or sent.get("proof") != expected:
            return refusal("401 Unauthorized", "proof_incorrect")
        key = sign(self.verifier(), f"PWR-WEB-SESSION-V1:{FAKE_CHALLENGE}:{FAKE_NONCE}")
        device_proof = sign(key, f"PWR-WEB-LOGIN-OK-V1:{FAKE_CHALLENGE}:{FAKE_NONCE}").hex()
        if self.impostor:
            device_proof = "0" * 64
        document = {"ok": True, "session_id": 7, "session_nonce": FAKE_NONCE,
                    "server_proof": device_proof, "channel_ready": True}
        cookie = f"Set-Cookie: {FAKE_SESSION_COOKIE}; Path=/; HttpOnly; SameSite=Strict\r\n"
        return Answer(body=json.dumps(document).encode(), headers=cookie)


    def unwrap(self, envelope_text: str) -> str | None:
        """A command counts only signed with the session key and numbered higher than the last."""
        envelope = json.loads(envelope_text)
        key = sign(self.verifier(), f"PWR-WEB-SESSION-V1:{FAKE_CHALLENGE}:{FAKE_NONCE}")
        sequence, payload = envelope.get("seq"), envelope.get("payload")
        expected = sign(key, f"PWR-WEB-WS-V1:{sequence}:{payload}").hex()
        fresh = isinstance(sequence, int) and sequence > self.last_sequence
        if not fresh or envelope.get("mac") != expected:
            self.commands_ignored += 1
            return None
        self.last_sequence = sequence
        return str(payload)


def pretend_v2_with_high_security(login: PretendV2Login) -> PretendPwr:
    device = pretend_v2()
    device.on_request = login.answer
    device.websocket_cookie = FAKE_SESSION_COOKIE
    device.unwrap_command = login.unwrap
    return device
