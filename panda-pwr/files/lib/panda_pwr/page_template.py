# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's HTML around the parts `page.py` fills in. Every URL in it is relative."""

from __future__ import annotations

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="{refresh_seconds}">
<title>Panda PWR</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 40rem;
         padding: 0 1rem; line-height: 1.5; color: #1d1d1f; background: #fafafa; }}
  h1 {{ font-size: 1.5rem; margin-bottom: 0.25rem; }}
  .status {{ padding: 0.75rem 1rem; border-radius: 0.5rem; background: #e8f2ea; }}
  .problem {{ padding: 0.75rem 1rem; border-radius: 0.5rem; background: #fbeaea; }}
  .note {{ color: #555; }}
  table {{ border-collapse: collapse; margin: 1rem 0; }}
  th, td {{ text-align: left; padding: 0.25rem 1.5rem 0.25rem 0; }}
  th {{ font-weight: normal; color: #555; }}
</style>
</head>
<body>
<h1>Panda PWR</h1>
<p class="{summary_class}">{summary}</p>
{problem}
{device}
{readings}
{history}
<p class="note">This page only reads your Panda PWR. Its USB ports can be switched from Fluidd and
Mainsail; nothing in this plugin can switch your printer's power. It refreshes every
{refresh_seconds} seconds.</p>
<p class="note">Version {version} is installed and running.
<a href="status">Status as JSON</a> &middot; <a href="health">Health check</a></p>
</body>
</html>
"""
