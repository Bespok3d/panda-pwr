# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What `GET /history` was asked for: `from` and `to` (Unix seconds or ISO 8601, as Grafana can
send either), and `step` in seconds, a multiple of a minute. By default the last 24 hours, one row
a minute. A step that would give more than 10,000 rows is raised until it does not, and the answer
says which step it used."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import parse_qs

SECONDS_PER_MINUTE = 60
DEFAULT_SPAN_SECONDS = 86400
MOST_ROWS = 10000


class HistoryQueryError(ValueError):
    """The query cannot be answered. The message is ours, safe to show."""


@dataclass(frozen=True)
class HistoryQuery:
    first: int
    before: int
    step: int


def history_query(query_string: str, now: float) -> HistoryQuery:
    asked = {name: values[-1] for name, values in parse_qs(query_string).items()}
    before = moment(asked["to"]) if "to" in asked else int(now)
    first = moment(asked["from"]) if "from" in asked else before - DEFAULT_SPAN_SECONDS
    if first >= before:
        raise HistoryQueryError("'from' must come before 'to'")
    return HistoryQuery(first, before, step_for(asked.get("step"), before - first))


def moment(text: str) -> int:
    try:
        return int(float(text))
    except ValueError:
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise HistoryQueryError(f"{text!r} is neither Unix seconds nor an ISO 8601 time") from None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return int(parsed.timestamp())


def step_for(asked: str | None, span: int) -> int:
    try:
        step = int(float(asked)) if asked else SECONDS_PER_MINUTE
    except ValueError:
        raise HistoryQueryError(f"step {asked!r} is not a number of seconds") from None
    whole_minutes = max(1, math.ceil(step / SECONDS_PER_MINUTE)) * SECONDS_PER_MINUTE
    fewest_allowed = math.ceil(span / MOST_ROWS / SECONDS_PER_MINUTE) * SECONDS_PER_MINUTE
    return max(whole_minutes, fewest_allowed)


def iso_time(unix_seconds: int) -> str:
    return datetime.fromtimestamp(unix_seconds, UTC).isoformat().replace("+00:00", "Z")
