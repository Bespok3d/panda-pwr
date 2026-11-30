# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's styles, light and dark. Chart colours come from the reference data-viz palette:
series slot 1 blue (#257de0 light, #338ced dark), hairline grid and axis greys, text inks."""

from __future__ import annotations

PAGE_STYLE = """
:root { color-scheme: light; --surface: #ffffff; --plane: #f9f9f9; --ink: #191919;
  --ink-2: #666666; --grid: #e7e7e7; --axis: #c2c2c2; --series-1: #257de0;
  --calm: #e8f2ea; --alarm: #fbeaea; --ring: rgba(11, 11, 11, 0.10); }
@media (prefers-color-scheme: dark) {
  :root { color-scheme: dark; --surface: #191919; --plane: #0b0b0b; --ink: #efefef;
    --ink-2: #9c9c9c; --grid: #303030; --axis: #474747; --series-1: #338ced;
    --calm: #1f2d22; --alarm: #3a1e1e; --ring: rgba(255, 255, 255, 0.10); }
}
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; margin: 2rem auto;
  max-width: 48rem; padding: 0 1rem; line-height: 1.5; color: var(--ink);
  background: var(--plane); }
h1 { font-size: 1.5rem; margin-bottom: 0.25rem; }
h2 { font-size: 1.15rem; margin: 2rem 0 0.5rem; }
.status { padding: 0.75rem 1rem; border-radius: 0.5rem; background: var(--calm); }
.problem { padding: 0.75rem 1rem; border-radius: 0.5rem; background: var(--alarm); }
.note { color: var(--ink-2); }
a { color: var(--series-1); }
.tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(9rem, 1fr));
  gap: 0.75rem; margin: 1rem 0; }
.tile { background: var(--surface); border: 1px solid var(--ring); border-radius: 0.5rem;
  padding: 0.75rem 1rem; }
.tile-label { color: var(--ink-2); font-size: 0.875rem; }
.tile-value { font-size: 1.5rem; font-weight: 600; }
.periods { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-bottom: 0.5rem; }
.periods button { font: inherit; color: var(--ink); background: var(--surface);
  border: 1px solid var(--ring); border-radius: 999px; padding: 0.25rem 0.9rem; cursor: pointer; }
.periods button[aria-pressed="true"] { border-color: var(--series-1); font-weight: 600; }
#history.refreshing .chart, #history.refreshing .tiles { opacity: 0.6; }
.chart { background: var(--surface); border: 1px solid var(--ring); border-radius: 0.5rem;
  margin: 0 0 0.75rem; padding: 0.75rem 0.75rem 0.25rem; }
.chart figcaption { color: var(--ink-2); font-size: 0.875rem; margin-bottom: 0.25rem; }
.chart .hint { float: right; color: var(--ink-2); font-size: 0.875rem; cursor: help; }
.plot { position: relative; }
.plot svg { display: block; overflow: visible; }
.plot svg:focus { outline: 2px solid var(--series-1); outline-offset: 2px; }
.axis-label { fill: var(--ink-2); font-size: 11px; font-variant-numeric: tabular-nums; }
.tip { position: absolute; pointer-events: none; background: var(--surface); color: var(--ink);
  border: 1px solid var(--ring); border-radius: 0.375rem; padding: 0.375rem 0.5rem;
  font-size: 0.8125rem; white-space: nowrap; box-shadow: 0 2px 8px rgba(0, 0, 0, 0.12); }
.tip strong { display: block; font-size: 0.9375rem; }
.tip span { color: var(--ink-2); display: block; }
.table-wrap { max-height: 24rem; overflow: auto; }
table { border-collapse: collapse; font-size: 0.875rem; font-variant-numeric: tabular-nums; }
th, td { text-align: right; padding: 0.25rem 0.75rem; border-bottom: 1px solid var(--grid); }
th:first-child, td:first-child { text-align: left; }
details { margin: 0.5rem 0 1rem; }
.panel { background: var(--surface); border: 1px solid var(--ring); border-radius: 0.5rem;
  padding: 0.75rem 1rem; }
.panel-state { margin: 0 0 0.5rem; font-weight: 600; }
.login-row { display: flex; flex-wrap: wrap; gap: 0.5rem; margin-top: 0.25rem; }
.login-row input { flex: 1 1 12rem; font: inherit; color: var(--ink); background: var(--plane);
  border: 1px solid var(--ring); border-radius: 0.375rem; padding: 0.35rem 0.6rem; }
.login-row input:focus { outline: 2px solid var(--series-1); outline-offset: 1px; }
.login-row button { font: inherit; color: var(--ink); background: var(--surface);
  border: 1px solid var(--ring); border-radius: 999px; padding: 0.3rem 1rem; cursor: pointer; }
.login-row button.primary { border-color: var(--series-1); font-weight: 600; }
#v2-login-message:empty { display: none; }
"""
