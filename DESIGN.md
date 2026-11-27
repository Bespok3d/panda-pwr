# Panda PWR plugin: design

The plan for this plugin, started on 2026-11-24 from desk research (Bespok3d handoff file 20). Every
claim is marked **read** (BIQU's docs and repo, Moonraker's docs), **measured** (seen on a device or
a printer, with the date) or **proposed**. Update it in the same change as the code it describes.
Rule Zero applies.

**State (2026-11-26, evening): 0.0.2 (milestone 1, live readings) is written and the gate is
green, and it is **installed on Mauricio's U1 and reading his V2** (measured 2026-11-26, his
screenshots: idle, with a load, and off mains). 0.0.3 fixes what the off-mains test showed (section
4, milestone 1) and is installed on his U1, where the fix was seen. Milestone 0 passed; milestone 1
passed on the V2. 0.0.7 (milestone 2, the USB ports as Moonraker power devices) switches both of
his V2's ports from Fluidd; the lock while printing is still to see. 0.0.8 and 0.0.9 (milestone 2b:
the history, `/history`, `/metrics`, the charts) work on his U1. The plugin recognizes the firmware
at the address it is given (section 10), reads a V2 over its WebSocket (3.2) and a V1 on BIQU's
firmware over HTTP (3.1), and switches only the USB ports. A V1 on the community firmware is recognized and named, not read. Everything about the
V1 is tested against pretend devices only; the check sheet for Daniel's V1 is outside the repo, in
`b3_shared/biqu/panda-pwr-v1-check/`. 0.0.1 (milestone 0) is installed on Mauricio's U1.**

## 1. What it is

A Bespok3d plugin for BIQU's Panda PWR smart power controller (V1 and V2), the mains switch with an
energy meter and a switchable USB port that sits between the wall and the printer. Name and title
follow BIQU's product: plugin `panda-pwr`, title "Panda PWR". Lives under the Bespok3d org (BIQU
supplied the hardware). Mauricio has a V2; Daniel has a V1.

User stories (proposed):

1. As a printer owner, I want to see the printer's voltage, current, power and energy use in the
   printer's own web interface, so I know what a print costs without another app.
2. As a printer owner, I want the Panda PWR's USB port as a switch in Fluidd and Mainsail (and in
   macros), so a light or a small accessory follows the printer.
3. As a printer owner, I want the printer to switch itself off at the wall after a print has finished
   and cooled down, **without ever cutting power to a running printer computer**, so it does not sit
   idle all night.
4. Later, not in this plugin: switching the printer back ON from the Bespok3d app (the printer cannot
   do that, it is off). An app feature, Lucio's call.
5. As a printer owner, I want the readings kept for a number of days I choose, as charts (voltage,
   current, power, energy) and live gauges on the page, and as JSON anyone can fetch (Grafana, say),
   so I can see how my printers use power over time. (Mauricio, 2026-11-26; section 12.)

## 2. The one hazard that shapes everything

**The Panda PWR powers the whole U1, its computer included.** Cutting the main output while the U1
runs kills Klipper, Moonraker and the Bespok3d daemon mid-write and risks the U1's flash storage. So:

- The main output is **never** registered as a Moonraker power device and **never** has an "off"
  button, in Fluidd, in a macro or on our page.
- The only path to "off" is story 3: the PWR's own countdown is armed first, verified, and only then
  is the U1's operating system shut down cleanly; the PWR cuts mains after the host is already down.
- Any doubt aborts toward "stay on". A printer left on overnight costs a few cents; a cut during a
  write can cost the printer.

## 3. How it talks to the Panda PWR

### 3.1 The V1 (read; stock firmware measured 2026-11-26)

Read (BIQU's `pwr_api.md` in `bigtreetech/PandaPWR`, written for V1):

| Call | What it does |
| --- | --- |
| `GET http://<pwr>/update_ele_data` | JSON: `countdown_state`, `auto_poweroff`, `countdown`, `voltage`, `current`, `power`, `power_state`, `usb_state`, `ele` (energy) |
| `POST http://<pwr>/set`, raw form body | `power=0/1`, `usb=0/1`, `reset_usage=1`, `countdown_ctl=0/1/2/3`, `countdown_val=1..86400`, `auto_poweroff=0/1`, `factory=1`; several joined with `&` |
| `GET http://<pwr>/get_power` | The same values in a binary frame with a CRC16. Not used |

- **No authentication** on the device: anything on the LAN can switch it. The store page says so.
- ~~V2 is inferred to answer the same calls~~: **wrong, measured 2026-11-26** (3.2).
- **Measured on a friend's V1 on 2026-11-26, which runs community firmware, not BIQU's**
  (`pwr-probe.py`, read-only, relayed by Mauricio). Its page says firmware `0.0.1rc1`, and an
  inactive slot holding `dragonpwr` (a build id follows); no public source for it was found. So
  what follows is what that firmware does, which may differ from BIQU's stock V1 firmware in
  anything below: `GET /update_ele_data` answers JSON with exactly the documented keys,
  **mixed types**: `countdown_state`, `power_state`, `usb_state` and the readings are numbers,
  `auto_poweroff` and `countdown` are **strings** (`"0"`). All readings were 0 with `power_state` 1
  (whether it was on mains or carried a load was not said). **Every other path read
  (`/device-info`, `/auth/status`, `/get_state`, `/get_power`, `/`) answers 200 with the same
  49558-byte HTML page**: a catch-all serving the web UI, so `/get_power` gave no binary frame on a
  GET. `/ws` answers **400 Bad Request** to a WebSocket handshake (something is there, or the
  catch-all refuses an upgrade; not known). `/set` was not tried (it writes). The friend, who knows
  that firmware, adds (his report, not measured here): on it `voltage`, `current`, `power` and
  `ele` in `/update_ele_data` are **placeholders, not measured zeros**, and its own read-only API is
  `/api/v2/info` and `/api/v2/state`.
- **Measured on the same V1 after reflashing BIQU's stock firmware, 2026-11-26** (`pwr-probe.py`,
  read-only; the friend's written report, relayed by Mauricio). Firmware `V1.0.0.1 Mar  8 2025`:

  | Request | Answer |
  | --- | --- |
  | `GET /update_ele_data` | 200 JSON, the documented keys, the same mixed types (`auto_poweroff` and `countdown` strings); real readings (voltage 118 on US mains; `ele` 0.242313, its unit not established); `power_state` 1, `usb_state` 0 |
  | `GET /get_state` | 200 JSON: `fw_version`, `connected` (a string), `ap_ssid`, **`ap_pwd` (its setup hotspot's password, in plain text)**, `sta_ip` |
  | `GET /get_power` | 200 `application/octet-stream`, 67 bytes: `AA 01 3C 00`, the device's address as text padded to 19 bytes, then little-endian 32-bit floats: 118.44 (voltage), 0, 0, 0.2423 (energy, matching `ele`), 58.83 (inferred: the frequency), then the switch bytes. Decoded here from the first 63 bytes only; the end of the frame and its check were not seen |
  | `GET /device-info`, `GET /auth/status` | 302 to `/` |
  | `GET /` | 200, the dashboard (26,913 bytes) |
  | WebSocket `/ws` | 302, not upgraded |

- **Measured by Daniel with 0.0.9 on his stock V1, 2026-11-27** (his acceptance report, read-only,
  load an idle Bambu X1C at about 8 W, 362 readings over 30 minutes): the plugin recognized it as
  "Panda PWR V1, BIQU firmware", version `V1.0.0.1 Mar  8 2025 09:10:07`; `/device-info` and
  `/api/v2/info` answer **302 to `/`** ("Redirect to the captive portal"); `/get_state` and
  `/update_ele_data` answer **`Content-Type: application/json`**; `voltage` and `power` are
  **integers** (118, 8), `current` a float; the plugin's readings matched the device's within 3%
  (current only; asynchronous sampling). `ele` rose 0.004270 in 30 minutes against 0.004011 kWh
  integrated from the reported power (6.5% apart, in coarse steps of about 0.00107): **consistent with
  kWh**, not an independent confirmation at that low load, so the unit stays "not yet confirmed".
  Not tested by him (his read-only scope): the USB switch, a changing load, losing the V1, DragonPWR.
  He found three defects in 0.0.9, fixed in 0.0.10 (section 4, milestone 2b).
- `factory=1` and `reset_usage=1` are never sent by the plugin (destructive). `power=0` is never sent
  (section 2). `power=1` is not needed (if the printer is running, it is on).

### 3.2 The V2 (measured 2026-11-26 on Mauricio's V2, firmware V1.0.0, API version 4)

Measured from the Mac and from the U1, with the V2 first on USB alone, then on its setup hotspot, then
on his Wi-Fi, then on mains with nothing on its output. Details and the raw notes are in Bespok3d
handoff file 20 (2026-11-26 sections). No real address, serial or credential is copied here.

**The hardware.** ESP32-C3 (QFN32, revision 1.1, 4 MB flash in the package) behind a WCH CH340-family
USB-serial bridge (USB 1a86:7522) on its USB-C port; macOS needs WCH's own driver for it. Secure Boot
and Flash Encryption are **off** and no key is burned: a full flash read gives the plain image. A
verified backup of his unit's stock flash exists, private, outside every repo (it holds his Wi-Fi
credentials). Partitions: `nvs`, `otadata`, `app0` and `app1` of 1.9 MB each (OTA), `spiffs` 64 kB.
The running app is BIQU's `panda_pwr` on ESP-IDF 5.3.5, built 2026-10-12.

**Not the V1's API.** `GET /update_ele_data` answers 302 (the setup portal's redirect); no `/set`
in the firmware's strings.

**HTTP, no login needed (High Security off, the default):**

| Call | What it answers |
| --- | --- |
| `GET /device-info` | JSON `uuid`, `device_type` (`urn:bigtree-tech-com:device:PandaPWRV2:1`), `model` (`PandaPWRV2`), `sn`, `mac`, `fw_version`, `api_version` |
| `GET /auth/status` | JSON with `enabled` (High Security on or off), `authenticated`, `password_min` 8, `password_max` 64, `language`, `session_id`, `channel_ready` |

Other paths in the firmware, not tried: `/login`, `/auth/web_challenge`, `/auth/config`,
`/auth/challenge`, `/pairing/challenge`, `/bind_confirm`, `/unbind` (Panda Touch pairing, signed),
`/get_power`, `/cmd`, `/ota`, `/generate_204`.

**The WebSocket, `ws://<pwr>/ws`, which the device's own page uses.** No Origin check and no login
for a plain client (measured: Python's standard library, from the Mac and from the U1).

- On connect the V2 sends **one full state dump**, top-level keys `wifi`, `sta`, `ap`, `printer`,
  `settings`, `ha`, `pwr_info`. **That dump carries the Wi-Fi password in plain text** (`wifi`), the
  setup hotspot's password (`ap`), the MQTT broker's password field (`ha`) and the Bambu printers it
  found on the LAN (`printer`). The plugin keeps `pwr_info` and `settings.fw_version` from it and
  drops the rest at once, never logged, stored or shown (a rule for milestone 1, with a test).
- After that, **on mains, `pwr_info` alone arrives unasked every 4 to 12 s** (measured over 60 s).
  Off mains nothing arrived in 40 s.
- `pwr_info`: `sw_power` (the main output), `sw_usba`, `sw_usbc`, `sw_power_off_when_fire`,
  `sw_power_off_finished`, `countdown_config`, `sw_auto_power_off` (0 or 1 each); `voltage` (V),
  `current` (A), `power` (W), `eng_usage` (kWh); `countdown_target_s` (1800 by default),
  `countdown_current_s`. Measured with no load: about 231 V, 0.0028 A, 0.17 W (the meter's floor).
- **A command is a partial `pwr_info`**: the page sends `{"pwr_info":{"sw_usba":0}}` to switch USB-A
  off and `1` to switch it on; the V2 answers with the whole `pwr_info`. A press on the device shows
  up in the pushes (at once or at the next regular one, not known).
- **By the same shape, `{"pwr_info":{"sw_power":0}}` would cut the main output.** The plugin never
  sends `sw_power` 0 (section 2). Which countdown fields arm the V2's own power-off, and how, is not
  known yet (section 5 is written for the V1's calls).

**Its own features** (the page and the firmware's strings): a High Security switch (a password and a
login session for the page's controls and firmware updates); **a firmware update by uploading a
`.bin` from the page**, open to anything on the LAN while High Security is off; a factory reset;
SSDP discovery on 239.255.255.250 port **2022**; a Home Assistant MQTT client ("Bind a Broker": IP,
port, user, password; discovery topics `homeassistant/...`, commands like
`{"sequence_id":"0","command":"set.panda_pwr_v2","data":{"usba":true}}`); a Bambu MQTT client that
follows a bound Bambu printer's `gcode_state` for "power off after printing"; a host name, default
`PandaPWRV2`, announced as `PandaPWRV2.local`.

**From the U1 (measured):** `GET /device-info` by address answers 200; **`PandaPWRV2.local` does not
resolve on the U1.** The U1's system Python runs a standard-library WebSocket client as it is.

## 4. Scope by milestone

| Milestone | What | Proves | State |
| --- | --- | --- | --- |
| 0 | Installs; a supervised service serves `/panda-pwr/` and `/panda-pwr/health`; nothing talks to the PWR | The plugin's plumbing on a U1 | Written as 0.0.1. **Installed on Mauricio's U1 by 2026-11-25 (measured, his paste): `/panda-pwr/health` answered `{"service": "panda-pwr", "version": "0.0.1", "status": "ok"}`.** The page's installed sentence seen on 0.0.2 (2026-11-26, his screenshot: "Version 0.0.2 is installed and running."). **Power cycle, measured 2026-11-26:** the U1 rebooted with 0.0.2 installed; the page answered 502 at first (nginx up before the service) and worked on a refresh. A friendlier "starting" answer is an idea, not planned (an nginx change, untestable in the VM). **Uninstall, measured 2026-11-26:** no `panda-pwr` process left (`pgrep`); `/panda-pwr/health` through nginx answered 200, which proves nothing: with the location gone, the request falls through to Fluidd's page (he was sent to Fluidd in a browser). The right checks are that the answer is Fluidd's HTML, not our JSON, that nothing listens on 8098, and that the plugin's directory is gone. **Seen 2026-11-26 (his pastes):** Fluidd's HTML on `/panda-pwr/health`, nothing on 8098, and under `/userdata/bespok3d` only `var/log/panda-pwr.log`, the daemon's log of the service, which stays by design for now (whether an uninstall should offer to remove a plugin's data and logs is a Bespok3d team question). **Passed** |
| 1 | The page shows live readings (story 1) as the PWR pushes them; "PWR not reachable" and a stale reading said plainly | The V2's WebSocket from the printer's network; a stock V1 over HTTP | **Written as 0.0.2 (2026-11-26), gate green. Installed on Mauricio's U1 the same evening and reading his V2 (measured, his screenshot):** "Reading the Panda PWR.", the V2 found as "Panda PWR V2, BIQU firmware V1.0.0", 233.1 V, 0.003 A, 0.2 W (the meter's floor, nothing on its output), 0.000 kWh, printer power, USB-A and USB-C on. **With a load** (his pen plotter, idle): 230.6 V, 0.082 A, 5.7 W, so the readings follow a load. **Off mains** (load off, the V2 unplugged): after 55 s the page showed "These readings are 55 seconds old: not current." but still "Reading the Panda PWR." at the top, because the connection stays open when the V2 loses power and was only given up after 60 s of silence. **0.0.3** says at the top that the readings stopped, and gives up after 30 s (the stale limit), with a test for each. **0.0.3 on his U1, 2026-11-26 (his screenshots):** reading the V2 at 231.6 V; then off mains, at 37 s: "The Panda PWR is not reachable. Trying again.", "did not answer within 5 seconds", and "These readings are 37 seconds old: not current." The summary box stays green in that state; colouring it by state is a small polish for the next version. The readings coming back when the V2 returns was not reported. The firmware is recognized first (section 10). V2: one long-lived connection to `/ws`; from every message only `pwr_info` and `settings.fw_version` are kept, the rest dropped at once; the pushes taken; after 60 s of silence the connection is opened again (the dump on connect brings a fresh reading). Stock V1: `GET /update_ele_data` every 5 s. A reading older than 30 s is shown as stale; after a failure the next try waits 2, 4, 8 s and so on up to 60 s. Read-only: nothing is sent but WebSocket control frames (a pong, a close). Community firmware: recognized, named, not read. `/status` serves the same as the page, as JSON. **On a stock V1 (Daniel, 2026-11-27, 0.0.9, read-only): recognized and read correctly** (section 3.1); losing it and a changing load not tested. **Passed on the V2** (his U1, 2026-11-26): the readings came back by themselves when the V2 returned (his screenshots: at 170 s off mains "could not be reached (OSError)", then reading again at 231.8 V). Polish for the next version: the summary box coloured by state, and the OSError sentence naming the cause (no route to the host, most likely) instead of the exception's class. **Still open on the V1:** Daniel's check sheet |
| 2 | USB port as a Moonraker power device (story 2), `locked_while_printing: True` | Moonraker's `http` power type on the U1 | **Written as 0.0.4 (2026-11-26); installed on his U1 the same evening (measured, his paste): Moonraker refused both devices, "Option 'response_template' encountered the following error while parsing: expected token ':', got '}'", and `/machine/device_power/devices` listed none.** Moonraker's templates write an expression in single braces (its docs' examples end in `{resp["state"]}`); the fragment had `{{ ... }}`. **0.0.5** writes it Moonraker's way, with a test that fails on the old fragment; the templates also rendered in the VM under Jinja2 with `{` `}` as expression delimiters (Moonraker's exact settings are inferred from its docs, not read from its source). Nothing was switched by 0.0.4. Two devices whatever the model (Mauricio's choice): `panda_pwr_usb_a` and `panda_pwr_usb_c`, both `type: http` against the service on 127.0.0.1:8098 (`GET /usb-a`, `POST /usb-a/on` and `/off`, the same for `usb-c`), `locked_while_printing: True` (the state answered from the snapshot, the device is not asked). V2: the command goes over the open WebSocket as a partial `pwr_info` (`sw_usba` or `sw_usbc`, the form its own page sends); V1: `POST /set` with `usb=0|1` as a form, then one read. A switch counts only when a reading shows the new state within 5 s; otherwise 504 and Moonraker shows an error. On a V1, `usb_c` answers 409 (no such port). Through nginx the POSTs are guarded by Moonraker's `/access/user`. All commands are built in `usb_ports.py` from closed tables with no entry for the main output. **Not measured:** whether the V2 takes a command from a non-browser client (its page's form, so expected), whether a stock V1's `/set` wants this content type, and Moonraker's `http` type on the U1's Moonraker. **0.0.5 on his U1 (measured, his paste):** both devices loaded, `status` on for both, `locked_while_printing` true; Moonraker warned "Unparsed config option 'poll_interval: 10'", so the U1's Moonraker predates that option. **0.0.6** drops it, with a test; a switch made on the V2 itself then shows in Fluidd only when Moonraker next asks. **0.0.5 switching from Fluidd (measured, his screenshots and Moonraker's log):** "Error Setting Device Status: panda_pwr_usb_c to off" (and `usb_a`); the log shows the U1's Moonraker HTTP client (Tornado) refusing the request before sending it, "Body must not be None for method POST". Nothing reached the service, nothing was switched. **0.0.7** sends a small JSON body (`{"command": "off"}`, ignored by the service), with a test that fails without it; the template rendered under Jinja2 with single-brace delimiters in the VM. **0.0.7 on his U1 with his V2 (measured, his word, 2026-11-26): both ports switched on and off from Fluidd**, "with a small delay". **Measured the same evening on the U1 (curl to the service on loopback): a switch confirmed in 1.3 s (USB-C off) and 1.6 s (USB-C on)**, the time until the V2's reading showed the new state; Fluidd adds Moonraker's round trip on top. **Still to see:** switching refused while printing; a V1 by Daniel. **Passed when seen:** both V2 ports switched from Fluidd, switching refused while printing; a V1 by Daniel |
| 2b | Story 5: readings kept for a chosen number of days, charts and gauges on the page, a JSON API (section 12) | Storage on the U1 without wearing its flash | **After milestone 2, before 3** (his order, 2026-11-26); numbered 2b so the references to milestone 3 stay right. In two steps (his choice): **0.0.8**: storage, retention, `/history` JSON and `/metrics` Prometheus. **Measured on his U1 the same evening (his pastes):** `/metrics` and `/history` answered through nginx; the database file's time moved from 21:19:31 to 21:24:44, one burst in about 5 minutes; the rows were labelled 44 s late (the period started at now minus a day, mid-minute), fixed in 0.0.9 with a test. **0.0.9**: the page draws the history (power, voltage, current as average lines with a lowest-to-highest band; energy used per step as columns; periods 1 h, 6 h, 24 h, 7 days; hover and arrow-key tooltips; a table view; tiles for energy used, average and highest power), the live readings as tiles refreshed in place from `/live` every 5 s; scripts in `assets/`, served by a fixed list of names; drawn with SVG and no library; checked in a headless browser against seeded pretend data, light and dark, no console errors. **Installed on his U1 the same evening and working (his screenshot, dark mode): the live tiles, the period buttons, the energy and power tiles, the power and voltage charts from the rows kept since 0.0.8.** **Daniel's V1 check of 0.0.9 (2026-11-27) found three defects, fixed in 0.0.10 with a test each (F01 and F02 proved failing on 0.0.9's code):** F01, `/history` raised `ValueError` from `Path.as_uri()` once the database existed when the path was relative (by hand only; the printer's path is absolute): the path is now resolved. F02, a restart within a minute replaced that minute's stored row (8 readings became 1, `INSERT OR REPLACE`): a stored minute is now combined with the new part, on disk and in the rows served from memory. F03, the V1's unconfirmed energy unit was not said in the history: `/history` now carries `energy_unit_confirmed` and the page says it on the tile, chart, tooltip and table. **0.0.10 installed on his U1 (2026-11-27). A night of his Bambu P1S on the V2 (measured, his `/history` pull, 2026-11-26 22:14 to 11:40 Berlin time): 807 one-minute rows, no gap, idle at 9.0 W, the counter's 0.0090 kWh an hour matching the integrated power.** The V2's counter steps 0.000215 kWh, so one-minute energy columns are jagged on a small load (a polish idea, not decided). **A P1S Benchy on the V2 (measured 2026-11-27, his `/history` pull):** while printing, the rows' average power integrated to 43.0 Wh where the V2's counter rose 60.4 Wh (12:02 to 12:37 Berlin time), 29% low; on steady loads they agree. Cause not known (the pushes are not evenly spaced, or the V2's `power` is smoothed differently from its count). **0.0.11** takes average power from the counter (`average_power.py`): energy over time, over the 15 minutes around a step shorter than that (Mauricio's choice), a minute after a gap left out, the readings kept for the band; a V1 keeps the readings' average while its unit is not confirmed. Current's average had the same bias; 0.0.12 fixes it. **Still to see:** pruning by days on the U1 (after 7 days, or with a smaller setting) |
| 3 | Safe power-off after a print (story 3), off by default | The whole hazard of section 2, on hardware, many times | Not started |
| Later | Energy per print (meter at start and at end, kept with the print's name); a Fluidd tile | | |

Milestone 3 is the only one with risk; it gets its own checks (section 9) and a long `experiment`
period.

## 5. Safe power-off after a print (milestone 3), step by step (proposed)

Written for the V1's calls (3.1). On the V2 the countdown is `countdown_config`,
`countdown_target_s`, `countdown_current_s` and `sw_auto_power_off` in `pwr_info` (3.2); how to arm
and verify it there is not known, and steps 4 to 6 are to be rewritten once it is measured, with
nothing plugged into the main output.

1. **Only a transition the service saw itself counts.** `print_stats.state` going from `printing` to
   `complete` (and, if the user opted in, to `cancelled` or `error`) while the service was running and
   watching. On the U1 `complete` and `cancelled` stay latched until someone dismisses them on the
   screen (measured for Print Scheduler), so a service that starts up into `complete` (after an update,
   a reinstall, a reboot) must **not** act on it.
2. **Grace period** (setting, default 5 minutes): the page shows "Switching off in 4:12, Cancel". Any
   new print, any Klipper activity (`idle_timeout.state` = `Printing`), or Cancel aborts.
3. **Cool-down**: every heater (all extruders and the bed) below a threshold (setting, default 50 C),
   so the hotend fans can stop without heat creep. Wait, with a cap; past the cap, give up and stay on.
4. **Arm the PWR**: `POST /set` with `countdown_val=<delay>&countdown_ctl=1&auto_poweroff=1` (delay a
   setting, default 120 s, long enough for the U1 to shut down fully).
5. **Verify** with `GET /update_ele_data` that the countdown is running and auto power-off is on. If
   not, stop here, record why, stay on.
6. **Shut the printer's OS down** through Moonraker (`POST /machine/shutdown`). If that call fails,
   **immediately disarm** (`countdown_ctl=0`) so the PWR does not cut a running host, record why.
7. The PWR cuts mains when its countdown ends. Next boot, the page shows the last power-off with its
   time and the reason it happened (kept in a declared `data` directory).

Every abort and every success is recorded with a reason, as Print Scheduler records refusals.

## 6. Shape (proposed)

Repo `Bespok3d/panda-pwr` (private while unreleased; public before the first release, see
`CONTRIBUTING.md`). The plugin lives in `panda-pwr/` (manifest, `files/`,
`doc/`, `tests/`), `scripts/check.sh` on `lib_bespok3d`, `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`,
`tests.yml`. A tag-triggered `release.yml` and `scripts/tag_version_guard.sh` come when the repo goes
public (org secrets do not reach a private repo on GitHub's free plan, and the app cannot download a
private repo's release assets). Licence: AGPL-3.0-or-later (Mauricio, 2026-11-24; nothing vendored).

- **A supervised standard-library Python service** (`/usr/bin/python3`, no wheels), bound to
  127.0.0.1, port **8098** (read 2026-11-24: no published Bespok3d manifest or nginx location uses it;
  measured 2026-11-24: nothing listens on it on Mauricio's U1). It polls the PWR and
  Moonraker, serves the page, and runs story 3. Not a Klipper extra: a slow or hung HTTP call to a
  Wi-Fi gadget must never stall Klipper's reactor.
- **nginx location** `/panda-pwr/`: page, `/status`, the USB states and `/health` unguarded; every
  POST an exact location behind a `panda-pwr-auth` subrequest to Moonraker's `/access/user` (since
  0.0.4: the four USB switches).
- **Moonraker fragment** (milestone 2): **as shipped in 0.0.4** it is `files/moonraker/panda-pwr.cfg`,
  two devices calling the service on loopback (section 4, milestone 2), placed as-is, no rendering.
  The first sketch, below, called a V1 directly and is kept only as history:

  ```ini
  [power panda_pwr_usb]
  type: http
  on_url: http://$PANDA_PWR_HOST/set
  off_url: http://$PANDA_PWR_HOST/set
  status_url: http://$PANDA_PWR_HOST/update_ele_data
  locked_while_printing: True
  request_template:
    {% if command in ["on", "off"] %}
      {% do http_request.set_method("POST") %}
      {% do http_request.set_body("usb=1" if command == "on" else "usb=0") %}
    {% endif %}
    {% do http_request.send() %}
  response_template:
    {% if command in ["on", "off"] %}
      {% do http_request.reset() %}
      {% do http_request.set_url(urls.status) %}
      {% do http_request.send() %}
    {% endif %}
    {% set state = http_request.last_response().json() %}
    {{ "on" if state["usb_state"] == 1 else "off" }}
  ```

  Untested; Moonraker's `set_body` accepts a string (read). Whether `usb_state` comes back as a
  number or a string, and whether the device needs a content type, is check 2.
- **Manifest sketch**: `category` `system`, `channel` `experiment`, `printer_specific` false,
  `requires.capabilities` `klipper-generic`, `min_daemon_version` `0.14.0`, permissions
  `web-location`, `managed-service`, `moonraker-config`, `restart`; restart `web` and `moonraker`;
  `install.data` `["panda-pwr"]` for the power-off record.

## 7. Settings (`config`; `PANDA_PWR_HOST` since 0.0.2, the rest proposed)

| Key | Type | Default | Notes |
| --- | --- | --- | --- |
| `PANDA_PWR_HOST` | `text`, scope `printer` | none, required | An IP address. **A `.local` name does not resolve on the U1** (measured 2026-11-26), so the hint asks for the address and says to reserve it in the router. Declared as `text` because published manifests use it; the app shows any key ending in `_HOST` as its host-and-port field anyway (read in `Bespok3d-desktop`, `data/plugin-config.ts`, 2026-11-26). So the service accepts `address`, `address:port` and `http://address[:port]/`, and says plainly when a value cannot be used. Read from the daemon's `user_vars.json` on every use (as Print Scheduler does), so a change needs no restart |
| `POWER_OFF_AFTER_PRINT` | `toggle` | off | Story 3 |
| `POWER_OFF_ALSO_AFTER_FAILED` | `toggle` | off | Also after `cancelled` and `error` (some want to inspect a failed print) |
| `POWER_OFF_GRACE_MINUTES` | `number` | 5 | |
| `POWER_OFF_COOL_BELOW_C` | `number` | 50 | |
| `POWER_OFF_CUT_DELAY_SECONDS` | `number` | 120 | Time from OS shutdown to the cut |

## 8. Tests

In 0.0.1 (30 tests, `panda-pwr/tests/`): the manifest promises, the forbidden device requests over
every shipped file, the page (no absolute path, no form-property names, escaping), and the running
service (routes, a POST body that does not poison the next request, a clean stop on SIGTERM).

In 0.0.2 (82 tests): `pretend_pwr.py` and `pretend_frames.py` are a pretend Panda PWR on loopback
(HTTP answers by path, and a scripted WebSocket on `/ws` that records every frame the client
sends); `fake_devices.py` shapes it as each firmware family after the 2026-11-26 measurements, with
fake secrets wherever a real device keeps one. Tested: the address setting; each family's answer
made into a reading (missing values mean no reading, never a zero); detection of each family and of
a device that is none of them; the WebSocket client (dump, pushes, a message arriving with the
handshake, fragments, a ping answered, a timeout mid-frame losing nothing, a close, a refusal); the
monitor end to end (V2 and stock V1 read, community firmware named and its `/update_ele_data`
never asked, not set up, unusable address, unreachable, a silent V2 reconnected, a changed address
followed without a restart); stale readings; the page's escaping and units. The fake secrets are
searched for in `/status`, the page, the log and the settings directory, and the device is checked
to have received no text frame and only GETs.

In 0.0.3 (84): the stale summary and the 30 s silence. In 0.0.4 (106): the commands (one USB key
each, never the main output, the exact form the V2's page sends), switching end to end against a
pretend V2 that answers commands as the real one does and a pretend stock V1 that takes `POST /set`
(confirmed, not confirmed, a V1's missing USB-C, nothing switchable), the routes as Moonraker calls
them, a sent text frame masked and short, the Moonraker fragment (two devices, locked while
printing, every URL a served route on the declared port), the summary's colour, the no-route
sentence. Mutation-proved: dropping one guarded nginx location, and mapping a port to `sw_power`.

In 0.0.8 (135): the days setting, a minute's row, writes in bursts (counted), stopping writes the
minute in progress, 0 days keeps nothing, pruning, a row read back, the query (defaults, ISO and
Unix, whole minutes, at most 10,000 rows, refusals), grouping with weighted averages and an energy
counter reset, the metrics (live, stale left out), and the routes. Mutation-proved: a reset counted
as negative use, and a write on every reading.

Still proposed for later milestones: a pretend Moonraker. For the V2 the pretend PWR is a small WebSocket server: the
handshake on `/ws`, a first dump that carries fake secrets in `wifi`, `ap` and `ha`, pushes of
`pwr_info`, a ping, a close, a hang, a refusal. (One like it, standard library only, was used on
2026-11-26 to test `ws-peek.py`, the read-only listener in `b3_shared/biqu/panda-pwr-v2/`.) For the
V1, a tiny HTTP server answering `/set` and `/update_ele_data`, able to refuse, hang or answer oddly.

- The secrets of the first dump never reach a log, a file, the page or `/status`: the fake values
  are searched for in all of them.

- Manifest tests (the handoff's list), plus: no route or macro ever sends `power=0`, `factory=1` or
  `reset_usage`; **for the V2 (in the test since 2026-11-26)** `sw_power` set to 0 or false and
  `factory_reset`. Still proposed: a test against any write to the V2's `wifi`, `ap`, `ha` or
  `printer` keys, once the plugin writes anything at all.
- Story 3 as data, one test per outcome: a `complete` seen at start-up does nothing; Cancel aborts;
  a new print in the grace period aborts; hot heaters wait and then give up; arming refused stops
  before shutdown; shutdown refused disarms; the PWR unreachable at any step means stay on.
- The Moonraker fragment renders with the host and nothing else; no `$` left unrendered.

## 9. Checks before code (read-only; Mauricio runs them, one per block)

**Results of 2026-11-26 (measured on the V2):** check 1, no (302; it speaks the WebSocket of 3.2
instead); check 2, the U1 reaches the V2 by address (200 on `/device-info`), not by `.local` name;
checks 2b and 3 not run; check 4, firmware V1.0.0 on its Settings page, rating not seen yet.

Still to run, read-only unless said:

- ~~A V1 on BIQU's stock firmware~~: measured 2026-11-26 (3.1), idle. Still open on the stock V1:
  readings under a load, and the countdown calls (write; only with nothing on the main output).
  On the community firmware: what `/api/v2/info` and `/api/v2/state` answer.
- The V2 on mains with nothing on its output: which button was pressed besides A-1 and C-1 on
  2026-11-26 (`sw_power` stayed 1 in every push), and whether a press is pushed at once or at the
  next push (note the press times).
- Whether High Security on closes `/ws` and `/device-info` to a client with no login (changes a
  setting: his call).
- The V2's rating against the U1's peak draw (check 4).

1. Does the V2 speak the documented API? From the Mac (replace the address):

   ```
   curl -s http://<pwr-v2-ip>/update_ele_data
   ```

   Daniel runs the same on his V1, so both answers can be compared field by field.
2. From the U1: can it reach the PWR, and which Moonraker is it?

   ```
   ssh U1 'curl -s http://<pwr-v2-ip>/update_ele_data'
   ```

   ```
   ssh U1 'curl -s http://127.0.0.1:7125/server/info'
   ```

3. How Moonraker would shut the U1 down (provider and permissions):

   ```
   ssh U1 'curl -s http://127.0.0.1:7125/machine/system_info'
   ```

4. By eye: the V2's rated current or power (label or spec sheet) against the U1's peak draw, and the
   V2's firmware version on its web page.

Not read-only, so only later and only with his yes: one USB on and off from the Mac, one countdown
armed and cancelled with nothing plugged into the main output.

## 10. Open questions

- ~~V2 vs V1 API (check 1)~~: answered 2026-11-26, they differ (3.2). V2's rating (check 4).
- **V1 and V2 in one plugin:** tell them apart by `GET /device-info` (answers on the V2) or by a
  `select` setting. Proposed: by `/device-info`, so nobody has to know which one they have.
  **Measured 2026-11-26: a V1 on community firmware (3.1) answers `/device-info` with 200** (its
  HTML catch-all) **and stock V1 with 302**, so the test is "200 with JSON whose `model` is
  `PandaPWRV2`", never the status code alone. Then: `GET /get_state` answering JSON with a
  `fw_version` means stock V1; `/api/v2/info` answering means the community firmware (its format not
  seen yet). **Done in 0.0.2**, in the order V2, community firmware, stock V1, so the community
  firmware's placeholders can never pass for a stock V1's readings. Changed from the proposal: an
  answer counts when it is a 200 **whose body parses as a JSON object**, not when its `Content-Type`
  is JSON, because the V1's `Content-Type` on its JSON answers was never recorded (`pwr-probe.py`
  parses whatever comes) and an HTML page never parses as a JSON object. Redirects are not followed
  (`http.client`, not `urllib`). Daniel's check records the `Content-Type` too.
- ~~A V1 on community firmware: in this plugin or its own?~~ Decided 2026-11-26: in this plugin
  (section 11).
- **Telling BIQU** that `panda-pwr` also supports the community firmware on the V1, before it ships
  that support, since the plugin carries their product's name under a sponsorship. Mauricio sees it
  as a chance to talk to BIQU about that firmware too.
- **A daemon request for the B3 team (milestone 2):** the Moonraker fragment is fixed at install,
  before the plugin knows the model, so a V1 shows a `usb_c` device that always errors. Mauricio
  asked whether the render could be updated once the model is known. Not within the contract: the
  daemon owns placed files and the Moonraker restart, and a service rewriting them would be a
  plugin script. What would allow it: a `variants` `when` dimension over a user setting (the
  daemon's variant engine today matches device facts only: adapter, firmware range, arch, board
  class, kernel), with the plugin's page offering to set it from what it detected, or a daemon
  call for a plugin to report a fact and have its placement re-resolved. For Lucio.
- **The V2's countdown:** which `pwr_info` fields arm the cut, whether `sw_auto_power_off` cuts at
  zero, whether it survives a PWR reboot. Measured only with nothing on the main output.
- **Stock V1, `/get_state`:** it gives the setup hotspot's password to anything on the LAN. The
  plugin never reads `/get_state` beyond `fw_version`, and never logs it (as with the V2's dump).
- **The security of the V2's open page:** the Wi-Fi password in the WebSocket's first message, and
  firmware upload from the page, both open to the LAN while High Security is off. Tell BIQU (the
  thank-you message in handoff file 19 is still unsent). If the plugin is to work with High
  Security on, it needs the login (a salted challenge, a proof, a session cookie; not studied).
- **Other routes on the V2, not chosen:** its Home Assistant MQTT client (needs a broker the PWR
  connects to), and the Bambu MQTT client (emulating a Bambu printer on the U1, the last resort).
- **A standard-library WebSocket client** is needed here and by Layer Intervalometer's open question
  7. With a third user it goes into `lib_bespok3d`; with two, each keeps its own (rule of three).
  Written for 0.0.2: `websocket_handshake.py` and `websocket_connection.py` (reading only; it sends
  nothing but a pong and a close).
- ~~`CLAUDE.md` V1-only~~: updated on 2026-11-26 at Mauricio's word ("It was never supposed to be
  V1 only"): both models, the V2's forbidden requests, the first message's secrets. The forbidden
  list test (`test_manifest.py`) now holds the V2's forms too, with tests of the patterns themselves.
- Exact countdown semantics: does `auto_poweroff=1` cut at zero, does a running countdown survive a
  PWR reboot, does `countdown_ctl=0` always cancel it.
- Does the V2's own Bambu-linked "power off after printing" stay inert with no Bambu printer bound?
- Does Moonraker on the U1 allow `machine/shutdown`, and does the U1 need anything before a cut
  (Snapmaker's own shutdown path, a `sync`)? If Moonraker cannot, this is an adapter (jinni) question
  for Lucio, not a script in the plugin.
- Story 4 (power on from the app): who owns it, and does the app have the PWR's address.

## 11. Decisions

Made on 2026-11-26 (Mauricio):

- **One plugin for every Panda PWR firmware family**, not one plugin per firmware: BIQU's stock V1
  (HTTP, 3.1), the V2 (WebSocket, 3.2), and the V1 on community firmware (`dragonpwr`, its own
  `/api/v2`, 3.1). An exception to the B3 habit of giving a replaced firmware its own plugin (as
  Dragon Breath), for these reasons: the safe power-off and its hazard rules exist once, never in
  two copies that can drift; firmware detection is needed for V1 against V2 anyway; a user need not
  know what is on the device; and the community firmware's maintainer is at hand to review its part.
- **Shape (proposed with the decision):** one shared core (service, page, settings, the power-off
  sequence and its refusals) over one small protocol module per firmware family, each saying what
  it can do; the page shows only the controls the detected firmware supports, and names the
  firmware it found. Detection as in section 10. Community firmware support is marked experimental
  while that firmware is a release candidate, and refuses an API version it does not know.
  The community firmware's maintainer reviews its module.
- **When to split after all:** if a firmware grows features the others cannot express, so that the
  page and settings diverge a lot, it gets its own plugin on the same shared core.

## 12. History, charts, gauges and an API (story 5, milestone 2b; storage and API written as 0.0.8)

Mauricio's idea (2026-11-26): keep the readings, chart them (voltage, current, power, energy), show
live gauges, make the number of days kept a setting, and open an API so people can fetch the data
as JSON, for Grafana for example. His choices the same evening: two steps (storage and API first,
then charts and gauges), JSON and Prometheus, 7 days by default, one row a minute. **As written in
0.0.8** (the list below was the proposal; differences are noted): `minute_rollup.py`,
`history_store.py` (SQLite, `INSERT OR REPLACE`, one transaction per burst), `history_recorder.py`
(writes every 5 minutes and on stop, prunes hourly, 0 days keeps none and deletes what was kept),
`history_settings.py` (`HISTORY_DAYS`, 0 to 366, an unusable value said on the page and replaced by
7), `history_query.py` and `history_document.py` (`/history`), `metrics.py` (`/metrics`: gauges for
voltage, current, power, `panda_pwr_energy_kwh_total` as a counter, `panda_pwr_switch_on` per output,
`panda_pwr_up`; a stale reading left out). The rows not yet written are served from memory, so the
API is never five minutes behind. The database is `$BESPOK3D/var/lib/panda-pwr/history.sqlite3`,
the plugin's declared data directory; the daemon creates it and does not remove it on uninstall
(read in `core/intent.py` and the installer), so the history survives an uninstall. **0.0.9 (the page):** the "gauges" are stat tiles (one live number each), not dials, following the data-viz guidance that a single current value is a tile; one quantity per chart, never two axes; colours from the reference palette (series blue, hairline greys), light and dark. Not yet handled:
a different Panda PWR at the same setting (its energy counter would read as a jump).

- **What is kept.** Not every push (every 4 to 12 s on the V2): one row a minute with the minimum,
  average and maximum of voltage, current and power, and the energy counter at the end of the
  minute, plus the switch states. At 30 days that is 43,200 rows, a few megabytes.
- **Where.** In the plugin's declared data directory (`install.data`, kept across updates, removed
  with the plugin). `sqlite3` from Python's standard library: **the U1's Python has it, SQLite 3.44.2
  (measured 2026-11-26)**.
- **The flash.** The U1 stores on flash, so writes are batched: rows are held in memory and written
  every few minutes, not on every push. A power cut loses at most those minutes. Measure the
  write rate on the printer before shipping.
- **Setting:** `HISTORY_DAYS` (`number`, default 7 proposed, 0 for none). Pruned once an hour.
- **API**, read-only GETs, unguarded like the page (they show what the page shows):
  `/panda-pwr/history?from=<iso>&to=<iso>&step=<seconds>` answers JSON rows; `/status` already gives
  the live reading. For Grafana, a JSON API needs a plugin such as Infinity; a Prometheus-style
  `/panda-pwr/metrics` (the live values as text, Prometheus keeps the history) is worth offering
  next to it, since that is what most Grafana setups scrape. His call.
- **Charts and gauges** drawn by the page itself (inline SVG and a little script, no libraries from
  the internet), reading `/history` and `/status`. The page stops reloading itself and fetches
  instead.
- **Energy counter resets.** The V2's `eng_usage` and the V1's `ele` can drop to zero (a reset from
  the device's own page or BIQU's app). Usage over a period is summed from the increases, so a
  reset does not show as negative use.
- **Tests:** rows from pushes, pruning by days, a counter reset, the API's shape and limits, and the
  write rate (no write per push).
- **Average power (0.0.11):** from the energy counter, not the readings' mean, as measured on a P1S
  print (milestone 2b above). `/history` says which in `averages_from` (`average_power_from` in
  0.0.11) and gives the period's `average_power_watts`. **0.0.12:** average current too, as the
  counted power times the readings' amps per watt over the same window (assumes the readings' bias
  hits current and power alike; not measured), and the page's explanation became a hint on the
  power and current charts (Mauricio found the paragraph distracting).
- **Fits with "Later":** energy per print is a query over the same history.
