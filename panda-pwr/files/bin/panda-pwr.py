#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entry point, and nothing else.

The manifest names this file. Its name is a legal program and an illegal module, so it holds no
logic: it puts the plugin's own lib directory on the path and calls main.
"""

from __future__ import annotations

import sys
from pathlib import Path

PLUGIN_LIB = Path(__file__).resolve().parent.parent / "lib"

# Appended, never inserted: at the front it would shadow installed packages with whatever sits here.
if str(PLUGIN_LIB) not in sys.path:
    sys.path.append(str(PLUGIN_LIB))

from panda_pwr.cli import main  # noqa: E402  the path must be set up before this import

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
