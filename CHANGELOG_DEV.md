# Development changelog

Every build before the first public release, 0.0.1 to 0.0.21, kept as it was written at the time.
They were built by hand and installed on the maintainers' own printers and Panda PWRs while the
plugin was private. The public changelog, `panda-pwr/doc/CHANGELOG.md`, starts at 0.1.0 and is the
one that ships in the package; this file stays in the repository. `DESIGN.md` has the reasoning and
the measurements behind each change.

## 0.0.21

Saving the plugin's settings works again when you have no DragonPWR. 0.0.20 added a DragonPWR
control token setting that was empty by default, and the Bespok3d daemon on today's printers
refuses an empty text setting, so every save failed. The setting now starts as `web`, which
means no token and is what the plugin already sent to a DragonPWR without one. Leave it at `web`
unless a token is set on your DragonPWR, and do not leave it empty.

## 0.0.20

You can now switch a DragonPWR V1's USB-A port from Fluidd and Mainsail, with or
without a control token. If you set a token on the DragonPWR, enter the same token
in the plugin's Config tab. Without a token, anyone on your network who can reach
the DragonPWR can switch its USB port.

The plugin checks the device and confirms its new USB state. Refused or uncertain
commands are never replayed. If a DragonPWR is replaced with recognized stock firmware
at the same address, the plugin can detect the replacement without a service restart.

DragonPWR USB-C, DragonPWR firmware on V2 hardware, and DragonPWR's experimental
switching controls remain unsupported. Stock firmware support and the experimental
V2 High Security login and signed switching remain available.

DragonPWR USB switching was originally planned for 0.0.18.

## 0.0.19

The plugin can now read a Panda PWR V2 with High Security switched on. This is an experiment, off
by default: turn on "Log in with High Security on" in the plugin's settings in the Bespok3d app,
then enter the Panda PWR's password once on the plugin's page.

The password never goes through the Bespok3d app and is not kept. The page sends it to the plugin
on the printer, which tries it on the Panda PWR once, the same way the Panda PWR's own page logs in,
and keeps only a key made from it, in a file only the printer's administrator can read. A password
the Panda PWR refuses is not kept. If the Panda PWR later refuses the kept login, or its password
is changed, the plugin stops trying and the page asks for the password again, so it never locks
you out with repeated attempts. The plugin also checks that the device proves it knows the
password, so another device at the same address is not trusted, and the kept login is tied to the
Panda PWR it was entered for. Uninstalling the plugin removes the kept login; "Forget the kept
login" on the page does it at any time, and the plugin stops reading at once. The form takes
requests only from the plugin's own page, behind the printer's own login.

While logged in, the USB ports are switched with commands signed the way the Panda PWR's own page
signs them, which a V2 with High Security on requires.

Not yet seen on a real V2: how long the Panda PWR keeps a login before asking again.

The version number 0.0.18 belongs to the DragonPWR USB switch, which is being written in parallel.

## 0.0.17

A Panda PWR V2 with High Security switched on now gets a clear message instead of "not reachable".
With High Security on, the V2 shares nothing without a login: it still says what it is, but sends
no readings. This version of the plugin cannot log in, so its page now says that High Security is
on and that turning it off in the Panda PWR's Settings lets the plugin read it. Before, the page
said the connection was dropped and kept trying, which pointed at the network instead.

The plugin now asks the V2 whether High Security is on before connecting, and does not open the
connection at all while it is. It asks again at most 15 seconds apart, so turning High Security
off is picked up without a restart. `/panda-pwr/status` reports this as the state `login-required`.

The version number 0.0.16 belongs to the DragonPWR USB switch, which is being written in parallel.

## 0.0.15

A Panda PWR V2 with nothing switched on behind it no longer drops out every few minutes. An idle V2
sends a reading only when something changes, and was seen quiet for up to 56 seconds. The plugin
took 30 seconds of quiet as a lost connection, so it kept reconnecting, and the page briefly showed
the readings as not current. Now the connection is watched by the network itself (TCP keepalive),
which tells a quiet V2 from one that is gone: a V2 taken off mains is still noticed about 25
seconds after its last reading. A V2's reading now counts as current for up to 2 minutes while the
V2 is still connected, and no longer once it is lost; a V1's still for 30 seconds, because a V1 is
asked every 5 seconds.

`/panda-pwr/status` now says whether the connection is alive (`connection_live`) separately from
whether the reading is fresh (`stale`, with the limit in `stale_after_seconds`), and puts both
together in the reading's `current`. The plugin's log
also says when it starts reading the Panda PWR again after losing it, so a recovery can be timed.

The plugin never sends a WebSocket ping to the V2: the V2 does not answer one, and drops the
connection after the second.

## 0.0.14

A Panda PWR V1 on the DragonPWR community firmware is now read, through that firmware's own API.
Until now it was recognized and named, and nothing more. Its USB port is not switched yet: that
needs the firmware's control token as a setting, which comes in the next version.

DragonPWR can leave out a value it did not measure: it counts no energy yet, and its power metering
can be switched off. Such a value is now shown as "not measured", with the reason in a sentence
under the readings; the history keeps it missing and the charts leave a gap for it; the energy
chart says it is not counted; and `/panda-pwr/metrics` leaves it out. A missing value is never
shown as 0, and a real 0 is still shown as 0.

Because of that, the history file gains a new layout. On the first start of 0.0.14 the file is
brought to it once, every row kept, and a copy of the old file is kept beside it, ending in
`.before-0.0.14`, which you can delete once the history looks right.

Tested against a pretend DragonPWR in the plugin's tests and against Daniel's DragonPWR simulator,
not yet against a real DragonPWR.

## 0.0.13

`/panda-pwr/metrics` no longer publishes the energy counter as kWh when the Panda PWR's energy unit
is not confirmed. That is a V1 on BIQU's firmware for now, so on a V1 the counter is left out of
the metrics until its unit is known; the voltage, current, power and switches are still there. On a
V2 nothing changes.

When the Panda PWR has been out of reach for a while, the plugin now tries it again every 15 seconds
instead of every minute, so its readings come back sooner once it is on the network again. In a test
on a V1 they took 55 seconds to return.

Both found by the second check on a real Panda PWR V1, which otherwise passed: the USB port switched
on and off as it should, and losing the V1 and getting it back was handled without a restart.

## 0.0.12

The average current in the history now follows the energy counter too, as the average power did in
0.0.11: averaging the readings read it low in the same way while the load pulsed. The Panda PWR
counts no current, so the average current is the counted average power times the amps per watt the
readings show over the same 15 minutes.

The explanation under the power chart is gone: it sat between the charts and drew the eye. It is now
a small hint on the power and current charts, shown when you point at it.

The band from the lowest to the highest reading is easier to see, with a stronger fill and a thin
edge, so a short surge such as a bed heating up stands out now that the average line is smoothed.

`/panda-pwr/history` names where the averages come from `averages_from` (it was
`average_power_from` in 0.0.11), since it now covers current as well.

## 0.0.11

The average power in the history is now worked out from the Panda PWR's own energy counter, the
energy it counted divided by the time, instead of averaging the readings it sends. On a Bambu P1S
printing a Benchy, the readings' average showed 72 W where the counter showed 100 W: averaging the
readings reads low while the load pulses, as a heated bed does. On a steady load the two agree, so
nothing changes there.

The counter moves in small steps (about 13 W over a single minute on a V2), so on the shorter
periods each point of the power chart averages the 15 minutes around it, and the **Average power**
tile is the energy used over the whole period divided by its length. The band on the chart is still
the lowest and highest readings, so a short surge such as a bed heating up still shows. A note under
the power chart says where the average comes from. `/panda-pwr/history` carries
`average_power_watts` and `average_power_from` for tools that read it.

On a V1 the average is still taken from the readings, because its energy unit is not confirmed yet.

## 0.0.10

Three fixes, all found by the first check on a real Panda PWR V1 (stock BIQU firmware), which
otherwise recognized the V1 and matched its readings:

- The history no longer breaks when the service is run by hand with a database path relative to the
  current folder. The charts and `/panda-pwr/history` failed as soon as the first rows were written.
  On a printer the path is always absolute, so the printer was not affected.
- Stopping and starting the service within the same minute no longer replaces that minute's stored
  readings with the few taken after the restart: the two parts are combined.
- On a V1, whose energy unit is not yet confirmed, the history now says so too (the energy tile, the
  energy chart, its tooltip and the table), as the live reading already did. `/panda-pwr/history`
  carries `energy_unit_confirmed` for tools that read it.

## 0.0.9

The page now shows the history as charts: power, voltage and current (the average, with a band from
the lowest to the highest), and the energy used in each step, for the last hour, 6 hours, 24 hours
or 7 days. Hover a chart, or focus it and use the arrow keys, to read a value. Above them, the energy
used, the average power and the highest power in that period; below them, the same history as a
table. The live readings at the top are now large figures and refresh in place every 5 seconds
instead of reloading the whole page. A gap in the history, when the Panda PWR was off or out of
reach, shows as a gap. Without JavaScript the page still works as before, without the charts.

Also fixed: the times in `/panda-pwr/history` were off by up to a minute (a period starting 44
seconds into a minute labelled every row 44 seconds late). The history can now also be asked for
as `last=<seconds>`, a period ending now by the printer's clock.

## 0.0.8

The readings are now kept: one row a minute with the lowest, average and highest voltage, current
and power, the energy counter and the switches, for 7 days unless you choose otherwise with the new
**Days of history** setting (0 keeps none). They are written to the printer's storage every five
minutes rather than on every reading, to spare its flash. Two new addresses serve them:

- `/panda-pwr/history`: the rows as JSON, for any period (`from` and `to` as Unix seconds or ISO
  times, `step` in seconds), with the energy used in each step. A reset of the Panda PWR's energy
  counter is not counted as negative use. Grafana reads it through its Infinity plugin.
- `/panda-pwr/metrics`: the live reading in Prometheus' format, which most Grafana setups scrape.

Charts and gauges on the page come next. The history stays on the printer if you uninstall the
plugin.

## 0.0.7

Switching a USB port from Fluidd or Mainsail failed with "Error Setting Device Status": Moonraker
on the Snapmaker U1 will not send a switch request without a body, so the request never left the
printer. The switches now send one. Nothing was ever switched by the earlier versions.

## 0.0.6

Removes a setting from the USB switches that the Moonraker on a Snapmaker U1 does not know, and
warned about at every start (and says it will one day refuse to start over). Without it, a USB port
switched on the Panda PWR itself shows in Fluidd and Mainsail only when Moonraker next asks for the
state, not within 10 seconds as intended. Switching from Fluidd and Mainsail is unchanged.

## 0.0.5

The USB switches from 0.0.4 did not appear in Fluidd and Mainsail: Moonraker refused to load them,
because their templates were written in a form Moonraker does not read. They are written its way
now, so `panda_pwr_usb_a` and `panda_pwr_usb_c` load. Nothing else changed.

## 0.0.4

Your Panda PWR's USB ports are now switches in Fluidd and Mainsail, named `panda_pwr_usb_a` and
`panda_pwr_usb_c`, so a light or a small accessory can follow the printer, by hand or from a macro.
Switching is locked while a print runs, and a switch only counts once the Panda PWR reports the new
state; if it does not, Fluidd shows the device in error instead of guessing. On a V1, `usb_a` is its
only USB port and `usb_c` shows as an error, because the V1 has no second port. There is still no
switch for the printer's own power, and there never will be.

Also: the box at the top of the page turns red when something is wrong, not only the details below
it, and a Panda PWR that has dropped off the network is now said to be "not on the network right
now" instead of a bare "OSError".

## 0.0.3

When a Panda PWR stops sending readings, the page now says so at the top instead of still saying
"Reading the Panda PWR." above readings it has marked as old, and the plugin gives up on the silent
connection after 30 seconds instead of 60, so a Panda PWR that lost its power is reported as not
reachable about half a minute sooner. Both were seen on a real Panda PWR V2 taken off the mains.

## 0.0.2

Live readings. Enter your Panda PWR's IP address in this plugin's settings, and its page shows the
voltage, current, power and energy used, and whether the printer's power and the USB ports are on,
refreshed every few seconds. A reading that stops arriving is marked as not current, and a Panda PWR
that cannot be reached is said to be unreachable, with the reason.

The plugin finds out by itself which Panda PWR it is talking to: a V2, a V1 on BIQU's firmware, or a
V1 on the community firmware. The V2 and the V1 on BIQU's firmware are read. The community firmware
is recognized and named but not read yet, because its own interface has not been seen yet; it is
never shown with made-up numbers. Support for the V1 has been tested against a pretend device only
so far, not on a real one.

It only reads. Nothing in this version can switch anything. The V2 sends your Wi-Fi password to
anything that connects to it; the plugin keeps only the readings and the firmware version from that
message and drops the rest at once, without logging, storing or showing it.

## 0.0.1

The foundation. The plugin installs a small service that serves a page at `/panda-pwr/` and a
health check at `/panda-pwr/health`, and nothing else: it does not talk to your Panda PWR yet and
cannot switch anything. It exists to prove the plumbing on a printer before any feature rests on
it. Reading the power meter comes next.
