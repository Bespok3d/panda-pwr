# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""`GET /history` (JSON, for Grafana's Infinity plugin and anything else) and `GET /metrics`
(Prometheus). Both only read and show what the page shows, so they are not guarded, like the page.
"""

from __future__ import annotations

import time
from http import HTTPStatus
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from panda_pwr.history_document import history_document
from panda_pwr.history_query import HistoryQueryError, history_query
from panda_pwr.metrics import METRICS_CONTENT_TYPE, metrics_text

if TYPE_CHECKING:
    from panda_pwr.server import PandaPwrRequestHandler


def serve_history(handler: PandaPwrRequestHandler) -> None:
    recorder = handler.server.recorder
    if recorder is None:
        handler.respond_json(HTTPStatus.NOT_FOUND, {"error": "this service keeps no history"})
        return
    try:
        query = history_query(urlsplit(handler.path).query, time.time())
    except HistoryQueryError as refusal:
        handler.respond_json(HTTPStatus.BAD_REQUEST, {"error": str(refusal)})
        return
    rows = recorder.rows_between(query.first, query.before)
    handler.respond_json(HTTPStatus.OK, history_document(rows, query))


def serve_metrics(handler: PandaPwrRequestHandler) -> None:
    text = metrics_text(handler.server.monitor.snapshot(), time.monotonic())
    handler.respond_text(METRICS_CONTENT_TYPE, text)


HISTORY_GET_ROUTES = {"/history": serve_history, "/metrics": serve_metrics}
