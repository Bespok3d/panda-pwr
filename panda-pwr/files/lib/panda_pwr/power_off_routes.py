# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""`POST /after-print/cancel`: the page's Cancel for a power-off under way. Through nginx it sits
behind Moonraker's own login, and like the login form it wants the page's own header and Origin
(v2_login_routes.py). There is no route that starts a power-off: only a print ending does. No
route path says "power" (a test holds that), hence `after-print`."""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from typing import TYPE_CHECKING

from panda_pwr.power_off_phases import CANCELLABLE_PHASES
from panda_pwr.v2_login_routes import FormRefusedError, refuse_other_sites

if TYPE_CHECKING:
    from panda_pwr.server import PandaPwrRequestHandler

PowerOffRoute = Callable[["PandaPwrRequestHandler"], None]
# Long enough for a tick and a confirmed cancel on the Panda PWR (PowerOffTiming.confirm_seconds).
CANCEL_WAIT_SECONDS = 20.0


def cancel_power_off(handler: PandaPwrRequestHandler) -> None:
    sequence = handler.server.power_off
    try:
        refuse_other_sites(handler)
    except FormRefusedError as refusal:
        handler.respond_json(refusal.http_status, {"problem": str(refusal)})
        return
    if sequence is None or sequence.state().phase not in CANCELLABLE_PHASES:
        handler.respond_json(HTTPStatus.CONFLICT, {"problem": "No power-off is under way."})
        return
    after = sequence.cancel_from_page(CANCEL_WAIT_SECONDS)
    if after.phase in CANCELLABLE_PHASES:
        problem = after.note or "The cancel was not confirmed: the printer may still switch off."
        handler.respond_json(HTTPStatus.GATEWAY_TIMEOUT, {"problem": problem})
        return
    handler.respond_json(HTTPStatus.OK, {"message": after.note or "Cancelled."})


POWER_OFF_POST_ROUTES: dict[str, PowerOffRoute] = {"/after-print/cancel": cancel_power_off}
