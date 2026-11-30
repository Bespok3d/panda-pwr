# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's form for a V2's High Security password, shown only when logging in is turned on in
the plugin's settings and a V2 is connected. It never shows a password or anything kept: only
whether a login is kept. `assets/v2_login.js` sends it, with the header the routes want against
requests from other sites, so the form needs scripts.
"""

from __future__ import annotations

from typing import Any

V2_LOGIN_TEMPLATE = """<section id="v2-login" aria-labelledby="v2-login-title">
<h2 id="v2-login-title">High Security login</h2>
<div class="panel">
<p class="panel-state">{kept}</p>
<form method="post" action="v2-login" id="v2-login-form" class="login-form">
<label class="tile-label" for="v2-login-password">Panda PWR password</label>
<div class="login-row">
<input id="v2-login-password" name="password" type="password" autocomplete="off" required
 minlength="8" maxlength="64">
<button type="submit" class="primary">Try and keep</button>
{forget}</div>
</form>
<p class="note" id="v2-login-message" role="status" aria-live="polite"></p>
</div>
<p class="note">The password is tried on the Panda PWR once and is not kept: the plugin keeps a key
made from it, which only this Panda PWR accepts, readable only on the printer.</p>
</section>
"""

FORGET_FORM = """<button type="button" id="v2-login-forget">Forget the kept login</button>
"""

KEPT = "A login is kept for this Panda PWR."
KEPT_BUT_REFUSED = "The kept login no longer works. Enter the password again."
NOTHING_KEPT = "No login is kept yet."


def v2_login_section(status: dict[str, Any]) -> str:
    login = status.get("v2_login") or {}
    firmware = status.get("firmware") or {}
    if not login.get("turned_on") or firmware.get("family") != "v2":
        return ""
    return V2_LOGIN_TEMPLATE.format(
        kept=kept_sentence(login), forget=FORGET_FORM if login.get("saved") else ""
    )


def kept_sentence(login: dict[str, Any]) -> str:
    if not login.get("saved"):
        return NOTHING_KEPT
    return KEPT_BUT_REFUSED if login.get("refused_because") else KEPT
