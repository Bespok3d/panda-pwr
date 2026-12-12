# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The whole document `/status` serves and the page is rendered from: the Panda PWR, the history,
the V2 login and the power-off after a print, each only where the service runs it."""

from __future__ import annotations

from typing import Any

from panda_pwr.history_recorder import HistoryRecorder
from panda_pwr.monitor import PwrMonitor
from panda_pwr.power_off_sequence import PowerOffSequence
from panda_pwr.power_off_status import power_off_document
from panda_pwr.status import monitor_status_document
from panda_pwr.v2_login_setting import v2_login_summary


def service_status(
    monitor: PwrMonitor, recorder: HistoryRecorder | None, power_off: PowerOffSequence | None
) -> dict[str, Any]:
    status = monitor_status_document(monitor)
    if recorder is not None:
        status["history"] = recorder.history_document_summary()
    status["v2_login"] = v2_login_summary(monitor.login_files)
    if power_off is not None:
        status["power_off"] = power_off_document(power_off)
    return status
