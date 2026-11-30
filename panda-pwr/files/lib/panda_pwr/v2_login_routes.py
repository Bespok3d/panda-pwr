# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's form for a V2's High Security password: `POST /v2-login` keeps a login,
`POST /v2-login/forget` drops it. Through nginx both sit behind Moonraker's own login.

The password is tried on the V2 once, here, before anything is kept: a password the V2 refuses is
never kept. What is kept is the verifier (v2_credential.py), with a hash of which V2 it is for,
never the password, and the password is never logged, stored, shown or sent back. The form posts
`password=...`, URL-encoded, from `assets/v2_login.js`.

Against requests made from another site in the same browser (CSRF), each route wants the header
the page's script sends, which another site cannot send without the browser asking this service
first, and refuses an Origin that is not this page's own host.
"""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from panda_pwr.device_http import DeviceUnreachableError
from panda_pwr.firmware import FirmwareFamily
from panda_pwr.high_security import v2_login_required
from panda_pwr.settings import PwrAddress, read_address_setting
from panda_pwr.v2_auth_protocol import derive_verifier
from panda_pwr.v2_credential import SavedV2Login, forget_v2_login, save_v2_login
from panda_pwr.v2_identity import v2_identity
from panda_pwr.v2_login import (
    V2LoginRefusedError,
    V2LoginUnavailableError,
    fetch_challenge,
    log_in_with,
)
from panda_pwr.v2_login_setting import v2_login_turned_on

if TYPE_CHECKING:
    from panda_pwr.server import PandaPwrRequestHandler

LoginRoute = Callable[["PandaPwrRequestHandler"], None]

# The V2's own limits for its password (`password_min` and `password_max`, measured 2026-11-29).
SHORTEST_PASSWORD = 8
LONGEST_PASSWORD = 64
FORM_HEADER = "X-Panda-PWR-Form"
LOGGING_IN = "Logging in to the Panda PWR with the new password."
FORGOTTEN = "The kept login was forgotten."


class FormRefusedError(Exception):
    def __init__(self, sentence: str, http_status: HTTPStatus) -> None:
        super().__init__(sentence)
        self.http_status = http_status


def keep_v2_login(handler: PandaPwrRequestHandler) -> None:
    try:
        refuse_other_sites(handler)
        login_path, address = where_to_log_in(handler)
        password = typed_password(handler.posted_body)
        device_hex = v2_identity(address)
        if device_hex is None:
            raise V2LoginUnavailableError("the Panda PWR did not say which device it is")
        challenge = fetch_challenge(address)
        verifier = derive_verifier(password, bytes.fromhex(challenge.salt_hex), challenge.rounds)
        log_in_with(address, challenge, verifier)
    except FormRefusedError as refusal:
        handler.respond_json(refusal.http_status, {"saved": False, "problem": str(refusal)})
        return
    except V2LoginRefusedError:
        refuse(handler, "The Panda PWR did not accept that password. Nothing was kept.")
        return
    except (V2LoginUnavailableError, DeviceUnreachableError) as failure:
        unavailable = f"The password could not be tried: {failure}. Nothing was kept."
        answer = {"saved": False, "problem": unavailable}
        handler.respond_json(HTTPStatus.SERVICE_UNAVAILABLE, answer)
        return
    kept = SavedV2Login(challenge.salt_hex, challenge.rounds, verifier.hex(), device_hex)
    save_v2_login(login_path, kept)
    handler.server.monitor.follow_again(LOGGING_IN)
    handler.respond_json(HTTPStatus.OK, {"saved": True, "message": "Password accepted and kept."})


def forget_kept_login(handler: PandaPwrRequestHandler) -> None:
    try:
        refuse_other_sites(handler)
    except FormRefusedError as refusal:
        handler.respond_json(refusal.http_status, {"saved": False, "problem": str(refusal)})
        return
    login_path = handler.server.monitor.login_files.saved_login
    if login_path is not None:
        forget_v2_login(login_path)
    handler.server.monitor.follow_again(FORGOTTEN)
    handler.respond_json(HTTPStatus.OK, {"saved": False, "message": "The kept login is gone."})


def refuse_other_sites(handler: PandaPwrRequestHandler) -> None:
    # Host names only: nginx passes the Host without the port the browser used.
    origin = handler.headers.get("Origin")
    own_host = handler.headers.get("Host", "").rsplit(":", 1)[0].strip("[]").lower()
    sent_by_the_page = handler.headers.get(FORM_HEADER) == "1"
    if not sent_by_the_page or (origin is not None and urlsplit(origin).hostname != own_host):
        raise FormRefusedError("Only this plugin's own page can do that.", HTTPStatus.FORBIDDEN)


def refuse(handler: PandaPwrRequestHandler, sentence: str) -> None:
    handler.respond_json(HTTPStatus.UNPROCESSABLE_ENTITY, {"saved": False, "problem": sentence})


def where_to_log_in(handler: PandaPwrRequestHandler) -> tuple[Path, PwrAddress]:
    monitor = handler.server.monitor
    files = monitor.login_files
    if files.saved_login is None or not v2_login_turned_on(files.settings):
        raise FormRefusedError(
            "Logging in is turned off in this plugin's settings.", HTTPStatus.CONFLICT
        )
    address = read_address_setting(files.settings).address
    firmware = monitor.snapshot().firmware
    if address is None or firmware is None or firmware.family != FirmwareFamily.V2:
        raise FormRefusedError("No Panda PWR V2 is connected.", HTTPStatus.CONFLICT)
    if not v2_login_required(address):
        raise FormRefusedError(
            "High Security is off: there is nothing to log in to.", HTTPStatus.CONFLICT
        )
    return files.saved_login, address


def typed_password(body: bytes) -> str:
    try:
        fields = parse_qs(body.decode("utf-8"), max_num_fields=2)
    except (UnicodeDecodeError, ValueError):
        fields = {}
    password = (fields.get("password") or [""])[0]
    if not SHORTEST_PASSWORD <= len(password) <= LONGEST_PASSWORD:
        raise FormRefusedError(
            f"The password must be {SHORTEST_PASSWORD} to {LONGEST_PASSWORD} characters long.",
            HTTPStatus.BAD_REQUEST,
        )
    return password


V2_LOGIN_POST_ROUTES: dict[str, LoginRoute] = {
    "/v2-login": keep_v2_login,
    "/v2-login/forget": forget_kept_login,
}
