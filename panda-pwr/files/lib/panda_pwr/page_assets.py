# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's scripts, served from the `assets` directory beside this module by a fixed list of
names: a request can only ever name one of these files, never a path."""

from __future__ import annotations

from collections.abc import Callable
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from panda_pwr.server import PandaPwrRequestHandler

ASSET_DIRECTORY = Path(__file__).resolve().parent / "assets"
SCRIPT_NAMES = (
    "live.js", "charts.js", "chart_kinds.js", "history.js", "v2_login.js", "after_print.js"
)
SCRIPT_CONTENT_TYPE = "text/javascript; charset=utf-8"

AssetRoute = Callable[["PandaPwrRequestHandler"], None]


def script_route(name: str) -> AssetRoute:
    def serve_script(handler: PandaPwrRequestHandler) -> None:
        try:
            script = (ASSET_DIRECTORY / name).read_text(encoding="utf-8")
        except OSError:
            handler.respond_json(HTTPStatus.NOT_FOUND, {"error": f"{name} is missing"})
            return
        handler.respond_text(SCRIPT_CONTENT_TYPE, script)

    return serve_script


ASSET_ROUTES: dict[str, AssetRoute] = {
    f"/assets/{name}": script_route(name) for name in SCRIPT_NAMES
}
