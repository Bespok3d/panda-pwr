# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""What `GET /history` was asked for: `from` and `to` (Unix seconds or ISO 8601, as Grafana can
send either) or `last` (seconds up to now), and `step` in seconds, a multiple of a minute. By
default the last 24 hours, one row a minute. A step that would give more than 10,000 rows is raised
until it does not, and the answer says which step it used. The period starts on a whole step, so
each row's time is a real minute."""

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
    first = moment(asked["from"]) if "from" in asked else before - span_for(asked.get("last"))
    if first >= before:
        raise HistoryQueryError("'from' must come before 'to'")
    step = step_for(asked.get("step"), before - first)
    # Rows start on whole minutes, so steps start on whole steps: a step's time is then the start
    # of the minutes in it (seen 2026-11-26: rows labelled 21:13:44 for the minute of 21:13:00).
    return HistoryQuery(first // step * step, before, step)


def span_for(asked: str | None) -> int:
    """`last=<seconds>`: a period ending now by the printer's clock, so a browser whose clock is off
    still gets the latest rows. Used by the page."""
    if asked is None:
        return DEFAULT_SPAN_SECONDS
    try:
        span = int(float(asked))
    except ValueError:
        raise HistoryQueryError(f"last {asked!r} is not a number of seconds") from None
    if span <= 0:
        raise HistoryQueryError("'last' must be a positive number of seconds")
    return span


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
