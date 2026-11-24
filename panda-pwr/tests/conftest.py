# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Test setup.

The package lives under `files/lib` because that is where it lands on the printer, so it goes on the
path here. Appended, never inserted, for the reason given in the entry point.
"""

from __future__ import annotations

import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
PLUGIN_LIB = PLUGIN_ROOT / "files" / "lib"

if str(PLUGIN_LIB) not in sys.path:
    sys.path.append(str(PLUGIN_LIB))
