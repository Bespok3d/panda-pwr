# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
"""The page's HTML around the parts `page.py` fills in. Every URL in it is relative.

Without scripts the page still works: it reloads itself every few seconds (the `noscript` refresh)
and shows the live readings, with no charts. With scripts, `assets/live.js` refreshes the live part
in place and `assets/history.js` draws the history.
"""

from __future__ import annotations

PAGE_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<noscript><meta http-equiv="refresh" content="{refresh_seconds}"></noscript>
<title>Panda PWR</title>
<style>{style}</style>
</head>
<body>
<h1>Panda PWR</h1>
<div id="live" aria-live="polite">{live}</div>
{history}
{v2_login}
<p class="note">Its USB ports can be switched from Fluidd and Mainsail. Your printer's power is
never switched from here: only the power-off after a print, if you turn it on in the settings, has
the Panda PWR switch it off, at a quiet moment after the print.</p>
<p class="note">Version {version} is installed and running.
<a href="status">Status as JSON</a> &middot; <a href="health">Health check</a></p>
<script src="assets/live.js"></script>
<script src="assets/charts.js"></script>
<script src="assets/chart_kinds.js"></script>
<script src="assets/history.js"></script>
<script src="assets/v2_login.js"></script>
<script src="assets/after_print.js"></script>
</body>
</html>
"""

# A hint, not a paragraph (Mauricio, 2026-11-27: the explanation above the charts distracted).
# Shown only while the averages come from the energy counter; history.js decides.
AVERAGE_HINT = (
    '<span class="hint average-hint" hidden role="note" title="{text}" aria-label="{text}">'
    "&#9432;</span>"
).format(
    text="The average comes from the Panda PWR's own energy count, which stays right when the load"
    " pulses, as a heated bed does. On the shorter periods each point averages the 15 minutes"
    " around it. The band is the lowest and highest readings."
)

HISTORY_TEMPLATE = """<section id="history" aria-labelledby="history-title">
<h2 id="history-title">History</h2>
<div class="periods" role="group" aria-label="Period">
<button type="button" data-period="3600" data-step="60">Last hour</button>
<button type="button" data-period="21600" data-step="60">6 hours</button>
<button type="button" data-period="86400" data-step="300" aria-pressed="true">24 hours</button>
<button type="button" data-period="604800" data-step="1800">7 days</button>
</div>
<p class="note" id="history-message" hidden></p>
<div class="tiles" id="history-tiles"></div>
<figure class="chart" data-quantity="power_watts" data-unit="W" data-decimals="1"
 data-from-zero="true">{average_hint}<figcaption>Power, watts: average, with the lowest and highest
 in each step</figcaption><div class="plot"></div></figure>
<figure class="chart" data-quantity="voltage_volts" data-unit="V" data-decimals="1"
 data-from-zero="false"><figcaption>Voltage, volts</figcaption><div class="plot"></div></figure>
<figure class="chart" data-quantity="current_amps" data-unit="A" data-decimals="3"
 data-from-zero="true">{average_hint}<figcaption>Current, amps</figcaption>
<div class="plot"></div></figure>
<figure class="chart" data-quantity="energy_used_kwh" data-unit="kWh" data-decimals="3"
 data-kind="bars"><figcaption>Energy used in each step, kWh</figcaption>
<div class="plot"></div></figure>
<p class="note" id="energy-unit-note" hidden>This Panda PWR's energy unit is not yet confirmed:
kWh is assumed.</p>
<details><summary>The history as a table</summary><div class="table-wrap">
<table id="history-table"></table></div></details>
<noscript><p class="note">The charts need JavaScript.</p></noscript>
<p class="note">Readings are kept for {days} days, one row a minute:
<a href="history">as JSON</a> &middot; <a href="metrics">for Prometheus</a>.</p>
</section>
""".replace("{average_hint}", AVERAGE_HINT)
