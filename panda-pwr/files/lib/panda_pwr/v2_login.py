# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Logging in to a V2 with High Security on, from the verifier the plugin keeps (DESIGN.md 10).

One attempt per call, never a retry: a V2 that refuses a login counts it, and blocks logins for a
while after too many (`too_many_attempts`, read in its firmware). The caller marks a refused login
so it is not tried again until a new password is entered.
"""

from __future__ import annotations

from dataclasses import dataclass
from http import HTTPStatus

from panda_pwr.settings import PwrAddress
from panda_pwr.v2_auth_http import CHALLENGE_PATH, LOGIN_PATH, ask_v2
from panda_pwr.v2_auth_protocol import (
    CHALLENGE_BYTES,
    CHALLENGE_VERSION,
    FEWEST_ROUNDS,
    MOST_ROUNDS,
    SALT_BYTES,
    device_proof_matches,
    login_proof,
    session_key,
)
from panda_pwr.v2_credential import SavedV2Login
from panda_pwr.v2_identity import v2_identity

# Why a login is refused for good, in our words: the reasons a saved login is marked with.
WRONG_PASSWORD = "wrong password"
PASSWORD_CHANGED = "password changed"
NOT_PROVEN = "not proven"
OTHER_DEVICE = "other device"
REFUSING_ANSWERS = frozenset({"password_incorrect", "proof_incorrect"})


@dataclass(frozen=True)
class V2Challenge:
    challenge_hex: str
    salt_hex: str
    rounds: int


@dataclass(frozen=True)
class V2Session:
    # `PWRSESSION=...`, sent on the WebSocket's handshake. Never logged or shown.
    cookie: str
    key: bytes


class V2LoginRefusedError(Exception):
    """The saved login will not work again. The message is one of the reasons above."""


class V2LoginUnavailableError(Exception):
    """The V2 would not log anyone in just now. The message is ours, safe to show."""


def fetch_challenge(address: PwrAddress) -> V2Challenge:
    answer = ask_v2(address, CHALLENGE_PATH)
    challenge_hex = str(answer.document.get("challenge", ""))
    salt_hex = str(answer.document.get("salt", ""))
    rounds = answer.document.get("iterations")
    usable = (
        answer.status == HTTPStatus.OK
        and answer.document.get("version") == CHALLENGE_VERSION
        and is_hex_of(challenge_hex, CHALLENGE_BYTES)
        and is_hex_of(salt_hex, SALT_BYTES)
        and isinstance(rounds, int)
        and FEWEST_ROUNDS <= rounds <= MOST_ROUNDS
    )
    if not usable or not isinstance(rounds, int):  # The second test only narrows the type.
        raise V2LoginUnavailableError("the Panda PWR did not hand out a login challenge")
    return V2Challenge(challenge_hex, salt_hex, rounds)


def log_in(address: PwrAddress, saved: SavedV2Login) -> V2Session:
    if v2_identity(address) != saved.device_hex:
        raise V2LoginRefusedError(OTHER_DEVICE)
    challenge = fetch_challenge(address)
    if (challenge.salt_hex, challenge.rounds) != (saved.salt_hex, saved.rounds):
        raise V2LoginRefusedError(PASSWORD_CHANGED)
    return log_in_with(address, challenge, bytes.fromhex(saved.verifier_hex))


def log_in_with(address: PwrAddress, challenge: V2Challenge, verifier: bytes) -> V2Session:
    proof = login_proof(verifier, challenge.challenge_hex)
    answer = ask_v2(address, LOGIN_PATH, {"challenge": challenge.challenge_hex, "proof": proof})
    if str(answer.document.get("error", "")) in REFUSING_ANSWERS:
        raise V2LoginRefusedError(WRONG_PASSWORD)
    logged_in = answer.status == HTTPStatus.OK and answer.document.get("ok") is True
    if not logged_in or not answer.session_cookie:
        raise V2LoginUnavailableError("the Panda PWR did not log the plugin in just now")
    nonce = str(answer.document.get("session_nonce", ""))
    key = session_key(verifier, challenge.challenge_hex, nonce)
    device_proof = str(answer.document.get("server_proof", ""))
    if not device_proof_matches(key, challenge.challenge_hex, nonce, device_proof):
        raise V2LoginRefusedError(NOT_PROVEN)
    return V2Session(answer.session_cookie, key)


def is_hex_of(text: str, byte_count: int) -> bool:
    try:
        return len(bytes.fromhex(text)) == byte_count
    except ValueError:
        return False
