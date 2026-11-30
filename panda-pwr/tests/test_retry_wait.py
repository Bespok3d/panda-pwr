# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""How long the monitor waits before it tries a Panda PWR again."""

from __future__ import annotations

from panda_pwr.retry_timing import QUICK_RETRY_SECONDS, wait_before_following_again


def test_after_a_run_with_readings_it_goes_again_at_once() -> None:
    assert wait_before_following_again(0) == QUICK_RETRY_SECONDS


def test_the_wait_grows_and_never_passes_15_seconds() -> None:
    # Daniel's check of 0.0.10 (2026-11-27): a V1 back on the network was read again only 55 s
    # later, because after a few minutes away the wait had grown to a minute.
    waits = [wait_before_following_again(failures) for failures in range(1, 12)]
    assert waits[:3] == [2.0, 4.0, 8.0]
    assert max(waits) == 15.0
