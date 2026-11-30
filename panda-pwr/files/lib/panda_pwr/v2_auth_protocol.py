# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The arithmetic of the V2's High Security login, written from what its own web page does
(DESIGN.md 10; read 2026-11-29, its proofs checked against his V2 on 2026-11-30). No network here.

The V2 hands out a challenge, a salt and a number of rounds. The password, with that salt and those
rounds, gives a verifier (PBKDF2-HMAC-SHA256). The verifier signs the challenge as the login's
proof; after the login it also gives a key for the session, with which the V2 proves in turn that
it knows the same verifier. So the plugin never needs the password itself once it has the verifier,
as long as the V2's salt and rounds stay the same (they change with the password).
"""

from __future__ import annotations

import hashlib
import hmac

LOGIN_CONTEXT = "PWR-WEB-LOGIN-V1:"
SESSION_CONTEXT = "PWR-WEB-SESSION-V1:"
SERVER_CONTEXT = "PWR-WEB-LOGIN-OK-V1:"

# The bounds the V2's page accepts, and the protocol version it expects.
FEWEST_ROUNDS = 20000
MOST_ROUNDS = 200000
CHALLENGE_VERSION = 1
CHALLENGE_BYTES = 16
SALT_BYTES = 16


def derive_verifier(password: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)


def login_proof(verifier: bytes, challenge_hex: str) -> str:
    return signed(verifier, LOGIN_CONTEXT + challenge_hex).hex()


def session_key(verifier: bytes, challenge_hex: str, session_nonce: str) -> bytes:
    return signed(verifier, f"{SESSION_CONTEXT}{challenge_hex}:{session_nonce}")


def device_proof_matches(key: bytes, challenge_hex: str, session_nonce: str, proof: str) -> bool:
    expected = signed(key, f"{SERVER_CONTEXT}{challenge_hex}:{session_nonce}").hex()
    return hmac.compare_digest(expected, proof.lower())


def signed(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode("utf-8"), hashlib.sha256).digest()
