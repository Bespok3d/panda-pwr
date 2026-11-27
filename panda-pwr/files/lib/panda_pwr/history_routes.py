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

from panda_pwr.firmware import FirmwareFamily
from panda_pwr.history_document import history_document
from panda_pwr.history_query import HistoryQueryError, history_query
from panda_pwr.metrics import METRICS_CONTENT_TYPE, metrics_text
from panda_pwr.protocols import STOCK_V1_READING_KEYS, V2_READING_KEYS

if TYPE_CHECKING:
    from panda_pwr.server import PandaPwrRequestHandler

# The V1's caveat follows it into the history (Daniel's V1 check, 2026-11-27, finding F03).
ENERGY_UNIT_CONFIRMED = {
    FirmwareFamily.V2: V2_READING_KEYS.energy_unit_confirmed,
    FirmwareFamily.STOCK_V1: STOCK_V1_READING_KEYS.energy_unit_confirmed,
    # DragonPWR counts no energy yet; when it does, its unit is to be confirmed like the V1's.
    FirmwareFamily.COMMUNITY_V1: False,
}


def energy_unit_confirmed(handler: PandaPwrRequestHandler) -> bool | None:
    firmware = handler.server.monitor.snapshot().firmware
    return None if firmware is None else ENERGY_UNIT_CONFIRMED.get(firmware.family)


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
    document = history_document(rows, query, energy_unit_confirmed(handler))
    handler.respond_json(HTTPStatus.OK, document)


def serve_metrics(handler: PandaPwrRequestHandler) -> None:
    text = metrics_text(handler.server.monitor.snapshot(), time.monotonic())
    handler.respond_text(METRICS_CONTENT_TYPE, text)


HISTORY_GET_ROUTES = {"/history": serve_history, "/metrics": serve_metrics}
