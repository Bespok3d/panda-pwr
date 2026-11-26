# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The monitor's sentences for what went wrong. Always ours: never text a device sent, which could
carry anything, and never an OSError's own words, which are the system's."""

from __future__ import annotations

from panda_pwr.device_http import DeviceUnreachableError, why_unreachable
from panda_pwr.monitor_state import ConnectionState
from panda_pwr.settings import PwrAddress


def not_set_up_state(problem: str | None) -> ConnectionState:
    return ConnectionState.ADDRESS_UNUSABLE if problem else ConnectionState.NOT_SET_UP


def failure_sentence(address: PwrAddress, failure: Exception) -> str:
    """Ours to show. An OSError's own text comes from the system, so it is put in our words."""
    if isinstance(failure, OSError):
        return why_unreachable(address, failure)
    if isinstance(failure, DeviceUnreachableError):
        return str(failure)
    return f"Reading {address.for_display()} stopped: {failure}."


def not_recognized_sentence(address: PwrAddress) -> str:
    return (
        f"Something answers at {address.for_display()}, but it is not a Panda PWR this plugin "
        "knows. Check the address in the Bespok3d app."
    )
