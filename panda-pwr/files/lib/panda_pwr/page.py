# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The plugin's page.

nginx publishes the service under /panda-pwr/ and strips that prefix before proxying, so the
service never learns what the browser called it. Every URL this page emits is therefore relative;
an absolute one tests fine against the service port and sends the user to the printer's dashboard
through nginx.
"""

from __future__ import annotations

from html import escape

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Panda PWR</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 40rem;
         padding: 0 1rem; line-height: 1.5; color: #1d1d1f; background: #fafafa; }}
  h1 {{ font-size: 1.5rem; margin-bottom: 0.25rem; }}
  .status {{ padding: 0.75rem 1rem; border-radius: 0.5rem; background: #e8f2ea; }}
  .note {{ color: #555; }}
</style>
</head>
<body>
<h1>Panda PWR</h1>
<p class="status">Version {version} is installed and running.</p>
<p class="note">This first version does not talk to your Panda PWR yet. Reading its power meter
comes next. Nothing here can switch your printer's power.</p>
<p class="note"><a href="health">Health check</a></p>
</body>
</html>
"""


def render_status_page(version: str) -> str:
    """The page as served, with the version escaped like anything else that is not ours."""
    return PAGE_TEMPLATE.format(version=escape(version))
