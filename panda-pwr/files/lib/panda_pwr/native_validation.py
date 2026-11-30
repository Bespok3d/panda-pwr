# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Shared validation of opaque native protocol identifiers and control tokens."""

from __future__ import annotations

MIN_PRINTABLE = 33
MAX_PRINTABLE = 126
MAX_TOKEN_LENGTH = 64
MAX_IDENTITY_LENGTH = 128


def printable_nonspace(value: object, maximum: int) -> bool:
    return isinstance(value, str) and 0 < len(value) <= maximum and all(
        MIN_PRINTABLE <= ord(character) <= MAX_PRINTABLE for character in value
    )
