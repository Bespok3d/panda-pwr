# Panda PWR plugin: design

The plan for this plugin, started on 2026-11-24 from desk research (Bespok3d handoff file 20). Every
claim is marked **read** (BIQU's docs and repo, Moonraker's docs), **measured** (seen on a device or
a printer, with the date) or **proposed**. Update it in the same change as the code it describes.
Rule Zero applies.

**State (2026-11-29): 0.0.15 is committed, pushed and installed on Mauricio's U1** (measured
2026-11-29, his screenshot: TCP keepalive holds a quiet V2's connection, a lost V2 reads "not
reachable" about 25 s later and its last values are shown as not current). Milestones 0, 1, 2 and 2b
passed on his V2. A stock V1 passed with Daniel (the USB switches on 0.0.10, 0.0.13's checks).
DragonPWR is read since 0.0.14. Read-only and USB-A web-mode acceptance passed on real hardware
with the original 0.0.16 candidate (Daniel, 2026-11-29). Integrated 0.0.20 hardware acceptance
on 2026-11-30 confirmed metering, authenticated USB-A switching, authentication refusal,
automatic reboot recovery, token retention and restored web-mode operation.
The transient stale/unreachable page during reboot was not captured and is deferred.
0.0.17 says plainly when a V2 has High Security on, and 0.0.19 logs in to one behind an
experimental setting (section 10); both passed on Mauricio's U1 on 2026-11-30,
and the login ships in 0.1.0 with its setting off by default (Mauricio, 2026-11-30).
**0.0.21 merged (2026-11-30):** Daniel's DragonPWR USB switch (PR #1) with the token setting
defaulting to `web`; the V2 regression and a settings save passed on Mauricio's U1, and Daniel's
DragonPWR rerun on the final branch passed. **0.1.0 written (2026-12-01), channel `testing`
(Mauricio): the first release.** The BIQU email went out on 2026-12-01 (Mauricio).
**What 0.1.0 waited for, all done (section 11):** upstream acceptance of the DragonPWR contribution
(PR #1, approved and merged 2026-11-30)
(the USB switch refused while printing and pruning by days were both seen on the
U1 on 2026-11-30, milestone table 2 and 2b),
and BIQU told that the plugin supports the community firmware (the email sent 2026-12-01). **Milestone 3 (0.2.0, section 5): written 2026-12-02, gate green, not committed or installed.**
Lucio's answer (5.1): no host shutdown; the cut takes the place of the U1's own switch, at a quiet
moment with the disks flushed. Channel `experiment` (Mauricio confirmed, 2026-12-02: it moves the
whole plugin off `testing` for now), off by default. From 2026-12-02, pull requests merge into
`dev`, and `dev` into `main` for a release (CONTRIBUTING 3). Next: the first real cuts on
Katana with nothing important on the output.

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
- The only path to "off" is story 3 (section 5): after a print, at a quiet moment (no print, no
  Klipper activity, heaters cooled, the disks flushed), the PWR's own countdown is armed, verified
  from its readings, and the PWR cuts mains when it ends. The U1 has no shutdown of its own and is
  switched off at the mains anyway (5.1, Lucio, 2026-12-02); the cut takes the place of that switch.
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
- **Daniel's second report, 0.0.10 on his stock V1, 2026-11-27** (his written summary; evidence
  on his side, not copied here): F01 to F03 passed. **USB switch passed** (12 of 12 checks, 16
  switches, about 44 ms per API answer, a power bank charging at about 3 W from the port; no
  unintended mains switching seen). Changing loads: complete, with a gap in his own collector
  (152.390 s), an unexplained SIGTERM on his side and a repeated window (D09) for us to review;
  `ele` still steps by about 0.001067 to 0.001068, unit still not confirmed. **Losing the V1 passed**
  (12 of 12): 214 s off mains, "not reachable" after 13.5 s, fresh readings 55 s after the network
  came back (69.5 s after power; the retry wait had grown to its 60 s cap), the same service process
  throughout, 128 reads and 128 stored samples, no made-up zeros. **After the outage the stock V1
  came back with mains ON and USB OFF** by itself (the plugin sent nothing). Not shown: the energy
  chart across a gap with the counter moving.
- **The V1's countdown, measured by Daniel, 2026-11-27** (his campaign report "PPWR-V1-CD01 R1";
  stock `V1.0.0.1 Mar  8 2025`, nothing on the output or USB, no printer bound; 12 `POST /set`
  commands, all from the test plan, never `power`; evidence on his side). Field types as before:
  `countdown_state` a number, `auto_poweroff` and `countdown` strings.
  - Arm (`countdown_val`, `countdown_ctl=1`, `auto_poweroff=1`): `countdown_state` 1, `auto_poweroff`
    1, the count falling at **about 1.0 counted second per second** (0.983 to 1.001; the V2 is about
    0.8).
  - Pause: `countdown_ctl` 2 and 3 both hold the count; resume (1) carries on from it.
  - **Stop (`countdown_ctl=0`): state 0 and the count back to the preset, but `auto_poweroff` stays
    1.** No cut in the 90 s watched. So a cancel is confirmed by `countdown_state` 0, never by
    `auto_poweroff`, and a nonzero `countdown` alone never means a running countdown.
  - At zero: reported OFF within about a second of the count's last value, state 0, `auto_poweroff`
    0, the count back to the preset.
  - **Unlike the V2, the count keeps running while the output is off**, and expires while off.
  - **Mains lost mid-countdown: back ON and armed.** Last read 94 left; first read after the outage
    (80 s without an answer) 114 left, state 1, `auto_poweroff` 1, output ON; with no command it cut
    114 s later. 114 against a 120 s preset fits **the countdown restarting from its preset at
    power-up** (his inference, not proven).
  - **After a completed cut, a mains cycle brought the output back ON**, disarmed (state 0,
    `auto_poweroff` 0). So a printer switched off by the plugin turns on again after any mains
    outage, as after Part C.
  - **Armed while off, then switched on by hand (his CD09 repeat, 2026-11-27):** the countdown carried
    on through the switch-on (79 left while off, 78 just after, no reset or pause) and cut at its end.
    So a printer switched on while a countdown runs is cut when it ends; step 9 (cancel at service
    start) covers that too, if the service starts first.
  - **Cancel, his focused test (2026-11-27):** `countdown_ctl=0` stopped it (state 0, the count back to
    the preset, no cut in 90 s, `auto_poweroff` still "1"); a separate `auto_poweroff=0` then cleared
    the flag (20 s verified disarmed, output ON). The two in one request were not tried.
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
  sends `sw_power` 0 (section 2).
- **The countdown, read from the V2's own page** (the page is a gzip inside the stock app image,
  read on 2026-11-27; not measured). "Start shutdown timer" sends `{"pwr_info":{"countdown_target_s":N}}`
  with N from 60 to 86400 and **nothing else**, so the firmware itself must start the countdown on
  that message (inferred). Stop sends `countdown_config` 0; pause sends 3 ("paused from the page");
  resume sends 1. `countdown_config` states: 0 stopped, 1 started, 2 paused, 3 paused from the page
  (who sets 2 is not known). The page shows a running countdown only when `countdown_config` is 1
  **and** `sw_auto_power_off` is 1; the page never sends `sw_auto_power_off`, so the firmware sets it
  (inferred). With no Bambu printer bound the page warns "There is no information of printer and the
  power of printer will be turned off after the countdown ends." and goes on; with one bound but not
  connected it refuses. Its info note suggests 30 minutes more for the nozzle to cool. "Shutdown
  after complete" (`sw_power_off_finished`) and "Shutdown upon Fire" (`sw_power_off_when_fire`) are
  plain toggles tied to the bound Bambu printer.
- **The countdown, measured 2026-11-27** (his V2, nothing on its output, no Bambu printer bound, the
  page's buttons, `pwr-countdown-watch.py`; times are the Mac's):
  - Start: `countdown_config` 1 and `countdown_current_s` = target at once, `sw_auto_power_off` 1 two
    seconds later. Started again with the same target, it starts (no target change is needed).
    Pushes every 2 s while counting.
  - **The count is slow**: about 0.8 counted seconds per second (126 in 151 s; 60 in 78 s; 165 in
    200 s). A countdown takes about 1.25 times the time asked.
  - Pause (3): the count holds (45 s at 474); resume (1) carries on from there.
  - Stop (0): `countdown_config` 0, `sw_auto_power_off` 0, the count back to the target. No cut.
  - At zero: the relay clicks, `sw_power` 0, the count back to the target, and 2 s later
    `countdown_config` 0 and `sw_auto_power_off` 0.
  - **Armed while the output is off, the count does not run** (36 s held at 180) and starts when the
    output is switched on (the device's button).
  - **A V2 power cycle mid-countdown: the countdown survives and the output comes back ON.** About 30 s
    off mains; back with `sw_power` 1, `countdown_config` 1 and the count at 165, where it had been 128
    when the pushes stopped (165 was the value about 47 s before), then it ran down and cut. **Read
    again after Daniel's V1 run (below):** 165 also fits the countdown **restarting from its full
    length (180) at power-up** and running about 15 counted seconds before the first push. **Told
    apart 2026-11-28 (his V2, nothing on its output, `pwr-countdown-watch.py`): it restarts from the
    full length.** A 60 s countdown unplugged at 31 came back at 57; a 120 s one unplugged at 30 came
    back at 115; both with `sw_power` 1, `countdown_config` 1, `sw_auto_power_off` 1, first push
    about 18 s after the last timeout (the off time was not written down), then counting on.
  - **After a countdown cut, a mains outage turns the output back ON** (measured 2026-11-28): a 120 s
    countdown cut at 21:26:03 (`sw_power` 0, the count reset, stopped 2 s later); unplugged, off
    about 3.5 minutes; back at 21:30:01 with `sw_power` 1, `countdown_config` 0, the count at the
    target. The countdown is not re-armed.
  - **With no client connected** (the watcher stopped 10 s after the start, the page closed), it cut
    at zero: found off, stopped, the count reset, 8 minutes later.
  - `sw_power_off_finished` and `sw_power_off_when_fire` stayed 0 throughout; `printer.state` reads 1
    with no printer bound (meaning not known).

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
| 1 | The page shows live readings (story 1) as the PWR pushes them; "PWR not reachable" and a stale reading said plainly | The V2's WebSocket from the printer's network; a stock V1 over HTTP | **Written as 0.0.2 (2026-11-26), gate green. Installed on Mauricio's U1 the same evening and reading his V2 (measured, his screenshot):** "Reading the Panda PWR.", the V2 found as "Panda PWR V2, BIQU firmware V1.0.0", 233.1 V, 0.003 A, 0.2 W (the meter's floor, nothing on its output), 0.000 kWh, printer power, USB-A and USB-C on. **With a load** (his pen plotter, idle): 230.6 V, 0.082 A, 5.7 W, so the readings follow a load. **Off mains** (load off, the V2 unplugged): after 55 s the page showed "These readings are 55 seconds old: not current." but still "Reading the Panda PWR." at the top, because the connection stays open when the V2 loses power and was only given up after 60 s of silence. **0.0.3** says at the top that the readings stopped, and gives up after 30 s (the stale limit), with a test for each. **0.0.3 on his U1, 2026-11-26 (his screenshots):** reading the V2 at 231.6 V; then off mains, at 37 s: "The Panda PWR is not reachable. Trying again.", "did not answer within 5 seconds", and "These readings are 37 seconds old: not current." The summary box stays green in that state; colouring it by state is a small polish for the next version. The readings coming back when the V2 returns was not reported. The firmware is recognized first (section 10). V2: one long-lived connection to `/ws`; from every message only `pwr_info` and `settings.fw_version` are kept, the rest dropped at once; the pushes taken; after 60 s of silence the connection is opened again (the dump on connect brings a fresh reading). Stock V1: `GET /update_ele_data` every 5 s. A reading older than 30 s is shown as stale; after a failure the next try waits 2, 4, 8 s and so on up to 60 s (**15 s from 0.0.13**: at 60 s a V1 back on the network was read again only 55 s later, Daniel's check, 2026-11-27); **measured on his V1 with 0.0.13, 2026-11-27: fresh readings 14.1 s after the V1 answered HTTP again** after a 224 s outage, the same process throughout, and `/metrics` without the energy counter in every answer). Read-only: nothing is sent but WebSocket control frames (a pong, a close). Community firmware: recognized, named, not read. `/status` serves the same as the page, as JSON. **On a stock V1 (Daniel, 2026-11-27, 0.0.9, read-only): recognized and read correctly** (section 3.1); losing it and a changing load not tested. **Passed on the V2** (his U1, 2026-11-26): the readings came back by themselves when the V2 returned (his screenshots: at 170 s off mains "could not be reached (OSError)", then reading again at 231.8 V). Polish for the next version: the summary box coloured by state, and the OSError sentence naming the cause (no route to the host, most likely) instead of the exception's class. **V1 passed** (Daniel, 0.0.10, 2026-11-27: losing the V1 and its return, 12 of 12; section 3.1). **DragonPWR read from 0.0.14** (`dragonpwr.py`: `GET /api/v2/state` every 5 s, only a `product` of `dragonpwr`, its `version` kept, read only on the V1 build by its capabilities; missing values stay missing; tested against a pretend DragonPWR and smoke-run against Daniel's simulator in every meter mode and the V2 profile, 2026-11-27; verified on real DragonPWR V1 hardware by Daniel, 2026-11-29 and 2026-11-30) **0.0.15 (2026-11-28): a quiet V2 told from a lost one.** Measured that day on his idle V2 (nothing on its output): it pushes only on a change, quiet for up to 56 s (13 spells over 30 s in 20 minutes), so 0.0.14 reconnected every few minutes for nothing (17 times in 70 minutes in his log); it ignores a WebSocket ping and resets the connection on a second one; with TCP keepalive (10 s idle, a probe every 5 s, 3 misses) a quiet connection held 20 minutes and an unplugged V2 was noticed 25 s after its last message. 0.0.15: keepalive on the V2 socket (`tcp_keepalive.py`); freshness kept apart from liveness (Daniel, 2026-11-28; `freshness.py`): a V2 reading current for 120 s, a polled one for 30 s, `/status` with `connection_live` and the reading's `stale_after_seconds`; the silence backstop at 120 s; a log line when reading starts on each connection; a test that nothing sends a ping. Five new tests proved failing on 0.0.14's code. **On his U1 (2026-11-28, his screenshots and log):** no reconnect logged from the start of 0.0.15 at 22:39 UTC to his check (0.0.14 had one every 1 to 7 minutes); unplugged, the page said not reachable after about 25 s; plugged back, reading again after about 14 s. **Found there:** the unreachable page showed the lost V2's last values with no word that they were old, because they were still fresh by age; `/metrics` would have published them as up for 2 minutes. Fixed in a second commit of 0.0.15 (the first was already committed; the version not yet released): a V2's reading is current only while its connection is alive (`reading_is_current`, the reading's `current` in `/status`, the page and `/metrics` on it); a polled reading as before. Four more tests, proved failing on the first build. **The fixed build on his U1 (2026-11-29): unplugged, "not reachable" with "These readings are 38 seconds old: not current." Passed** |
| 2 | USB port as a Moonraker power device (story 2), `locked_while_printing: True` | Moonraker's `http` power type on the U1 | **Written as 0.0.4 (2026-11-26); installed on his U1 the same evening (measured, his paste): Moonraker refused both devices, "Option 'response_template' encountered the following error while parsing: expected token ':', got '}'", and `/machine/device_power/devices` listed none.** Moonraker's templates write an expression in single braces (its docs' examples end in `{resp["state"]}`); the fragment had `{{ ... }}`. **0.0.5** writes it Moonraker's way, with a test that fails on the old fragment; the templates also rendered in the VM under Jinja2 with `{` `}` as expression delimiters (Moonraker's exact settings are inferred from its docs, not read from its source). Nothing was switched by 0.0.4. Two devices whatever the model (Mauricio's choice): `panda_pwr_usb_a` and `panda_pwr_usb_c`, both `type: http` against the service on 127.0.0.1:8098 (`GET /usb-a`, `POST /usb-a/on` and `/off`, the same for `usb-c`), `locked_while_printing: True` (the state answered from the snapshot, the device is not asked). V2: the command goes over the open WebSocket as a partial `pwr_info` (`sw_usba` or `sw_usbc`, the form its own page sends); V1: `POST /set` with `usb=0|1` as a form, then one read. For stock firmware, a switch counts only when a reading shows the new state within 5 s; otherwise 504 and Moonraker shows an error. Native switching uses serialized direct confirmation with identity checks, and uncertain outcomes return 502. On a V1, `usb_c` answers 409 (no such port). Through nginx the POSTs are guarded by Moonraker's `/access/user`. All commands are built in `usb_ports.py` from closed tables with no entry for the main output. **Not measured:** whether the V2 takes a command from a non-browser client (its page's form, so expected), whether a stock V1's `/set` wants this content type, and Moonraker's `http` type on the U1's Moonraker. **0.0.5 on his U1 (measured, his paste):** both devices loaded, `status` on for both, `locked_while_printing` true; Moonraker warned "Unparsed config option 'poll_interval: 10'", so the U1's Moonraker predates that option. **0.0.6** drops it, with a test; a switch made on the V2 itself then shows in Fluidd only when Moonraker next asks. **0.0.5 switching from Fluidd (measured, his screenshots and Moonraker's log):** "Error Setting Device Status: panda_pwr_usb_c to off" (and `usb_a`); the log shows the U1's Moonraker HTTP client (Tornado) refusing the request before sending it, "Body must not be None for method POST". Nothing reached the service, nothing was switched. **0.0.7** sends a small JSON body (`{"command": "off"}`, ignored by the service), with a test that fails without it; the template rendered under Jinja2 with single-brace delimiters in the VM. **0.0.7 on his U1 with his V2 (measured, his word, 2026-11-26): both ports switched on and off from Fluidd**, "with a small delay". **Measured the same evening on the U1 (curl to the service on loopback): a switch confirmed in 1.3 s (USB-C off) and 1.6 s (USB-C on)**, the time until the V2's reading showed the new state; Fluidd adds Moonraker's round trip on top. **A V1 passed** (Daniel, 0.0.10, 2026-11-27: 12 of 12, 16 switches; section 3.1). **DragonPWR: native USB-A integrated in 0.0.20** with an optional plain-text platform setting, explicit web mode, and session-bound confirmation. Missing device or boot identity permits readings but not switching. **Integrated hardware acceptance (Daniel, 2026-11-30):** eight physically witnessed USB transitions, two expected authentication refusals, no replay or fallback, median confirmation latency 144.233 ms, automatic recovery after reboot with token retention, and successful restoration of web mode after token revocation. Transient stale/unreachable presentation during reboot was not captured and remains deferred. No unintended mains commands. **Switching refused while printing, seen on his U1 (2026-11-30, 0.0.19, a print running, `print_stats` state `printing`, his pastes):** Fluidd greys both switches out; asked directly, Moonraker answers 400 "Unable to change power for panda_pwr_usb_a while printing" to `action=off` (10:41:03 UTC, from `power.py` `process_request`), so nothing reaches the service. A request for the state a port is already in is answered with that state before the lock is looked at, so only the other state tests the lock. **Passed when seen:** both V2 ports switched from Fluidd, switching refused while printing; a V1 by Daniel |
| 2b | Story 5: readings kept for a chosen number of days, charts and gauges on the page, a JSON API (section 12) | Storage on the U1 without wearing its flash | **After milestone 2, before 3** (his order, 2026-11-26); numbered 2b so the references to milestone 3 stay right. In two steps (his choice): **0.0.8**: storage, retention, `/history` JSON and `/metrics` Prometheus. **Measured on his U1 the same evening (his pastes):** `/metrics` and `/history` answered through nginx; the database file's time moved from 21:19:31 to 21:24:44, one burst in about 5 minutes; the rows were labelled 44 s late (the period started at now minus a day, mid-minute), fixed in 0.0.9 with a test. **0.0.9**: the page draws the history (power, voltage, current as average lines with a lowest-to-highest band; energy used per step as columns; periods 1 h, 6 h, 24 h, 7 days; hover and arrow-key tooltips; a table view; tiles for energy used, average and highest power), the live readings as tiles refreshed in place from `/live` every 5 s; scripts in `assets/`, served by a fixed list of names; drawn with SVG and no library; checked in a headless browser against seeded pretend data, light and dark, no console errors. **Installed on his U1 the same evening and working (his screenshot, dark mode): the live tiles, the period buttons, the energy and power tiles, the power and voltage charts from the rows kept since 0.0.8.** **Daniel's V1 check of 0.0.9 (2026-11-27) found three defects, fixed in 0.0.10 with a test each (F01 and F02 proved failing on 0.0.9's code):** F01, `/history` raised `ValueError` from `Path.as_uri()` once the database existed when the path was relative (by hand only; the printer's path is absolute): the path is now resolved. F02, a restart within a minute replaced that minute's stored row (8 readings became 1, `INSERT OR REPLACE`): a stored minute is now combined with the new part, on disk and in the rows served from memory. F03, the V1's unconfirmed energy unit was not said in the history: `/history` now carries `energy_unit_confirmed` and the page says it on the tile, chart, tooltip and table. **0.0.10 installed on his U1 (2026-11-27). A night of his Bambu P1S on the V2 (measured, his `/history` pull, 2026-11-26 22:14 to 11:40 Berlin time): 807 one-minute rows, no gap, idle at 9.0 W, the counter's 0.0090 kWh an hour matching the integrated power.** The V2's counter steps 0.000215 kWh, so one-minute energy columns are jagged on a small load (a polish idea, not decided). **A P1S Benchy on the V2 (measured 2026-11-27, his `/history` pull):** while printing, the rows' average power integrated to 43.0 Wh where the V2's counter rose 60.4 Wh (12:02 to 12:37 Berlin time), 29% low; on steady loads they agree. Cause not known (the pushes are not evenly spaced, or the V2's `power` is smoothed differently from its count). **0.0.11** takes average power from the counter (`average_power.py`): energy over time, over the 15 minutes around a step shorter than that (Mauricio's choice), a minute after a gap left out, the readings kept for the band; a V1 keeps the readings' average while its unit is not confirmed. Current's average had the same bias; 0.0.12 fixes it. **0.0.13:** `/metrics` leaves out the energy counter while its unit is not confirmed (a V1), Daniel's finding. **0.0.13 on his U1 (2026-11-27, 21:50 Berlin time, his screenshots and paste):** health 0.0.13; on the V2 `/metrics` still carries `panda_pwr_energy_kwh_total` (unit confirmed), `panda_pwr_switch_on{output="printer"} 0` (the output left off by the countdown checks); the 24-hour charts as before. A wrong address showed "not on the network right now (no route to it)" at once and the right one read again quickly, but a settings change most likely restarts the service, so this does not show the 15 s cap; that waits for the V2 off mains for a few minutes. **0.0.14:** missing values (DragonPWR) kept missing through the minute rows, each spread with its own count (Daniel's advice), the history file's layout 2 with a one-time upgrade at service start, every row kept and a copy of the old file beside it (`history_schema.py`), `/history` nulls, `/metrics` leaving them out, the charts leaving a gap; the page checked in a headless browser against Daniel's simulator with seeded rows, light and dark, no console errors. **0.0.14 on his U1 (2026-11-27, about 22:55 Berlin time, his screenshots and pastes):** the history file upgraded at start, layout 2 with 1480 rows, the copy `history.sqlite3.before-0.0.14` layout 0 with the same 1480; the 24-hour and 7-day charts as before (the Benchy, both 920 W spikes), `/metrics` unchanged on the V2. The upgraded file is twice the size (434 kB against 213 kB): the dropped old table's pages are left free inside it and reused by later rows, not returned (no VACUUM, to spare the flash). **Pruning by days seen on his U1 (2026-11-30, on 0.0.19, `HISTORY_DAYS` 2 since 2026-11-29, his pastes):** the live file held 2861 rows, oldest 2026-11-28 07:29 UTC, newest 2026-11-30 08:15 UTC; the 51 rows past the two-day cutoff are the hour the prune waits between runs (last run about 07:29 UTC). Against his copy of 2026-11-29 23:01 Berlin time (4393 rows, 2026-11-26 21:14 to 2026-11-29 22:58 UTC): the 2055 rows before 2026-11-28 07:29 UTC were dropped and the live file still holds all 2338 rows of the overlapping window, so nothing newer than the cutoff was lost. |
| 3 | Safe power-off after a print (story 3), off by default | The whole hazard of section 2, on hardware, many times | **Written as 0.2.0 (2026-12-02), gate green, not committed or installed.** Checks done 2026-11-27: the V2's countdown measured (3.2); Moonraker cannot shut the U1 down (5.1). Lucio, 2026-12-02: no host shutdown, cutting is usually safe on the read-only system; section 5 rewritten around a quiet moment (step 4). Modules: `countdown_reading.py`, `countdown_commands.py` (the only builder of countdown commands, a test holds it), `countdown_control.py`, `device_commands.py` (shared with the USB switch), `moonraker_reads.py`, `power_off_*.py`, `page_power_off.py`, `assets/after_print.js`; route `POST /after-print/cancel` (no route path says "power", an older test). Klipper busy holds the arming back instead of ending the grace period (end-of-print macros keep it busy for a moment). 40 new tests against a pretend V2, V1 and Moonraker; the timing ones 20 times over, 520 of 520. **Not yet seen on hardware.** |
| Later | Energy per print (meter at start and at end, kept with the print's name); a Fluidd tile; the ideas in section 4.1 | | |

Milestone 3 is the only one with risk; it gets its own checks (section 9) and a long `experiment`
period.

### 4.1 Later ideas (agreed 2026-11-29, Mauricio; proposed, not designed)

None of them ever asks the device to cut the main output: the hazard rules of section 2 stand. In
order; **1 and 2 first, after 0.2.0** (his agreement).

1. **Energy and cost per print.** The energy counter read at a print's start and end, kept with the
   file's name; a cost from a price per kWh setting. A V2's counter is accurate (the Benchy,
   section 4, 2b); a V1's unit is not confirmed yet, and DragonPWR counts no energy yet.
2. **USB ports that follow the print.** Moonraker's own power device options (switch on when a print
   is queued, off after it) offered as settings for `panda_pwr_usb_a` and `panda_pwr_usb_c`, for a
   light or a camera. Moonraker does the work; which options the U1's Moonraker knows is to be
   checked (it predates `poll_interval`, section 4, milestone 2).
3. **Watching for odd readings, alerts only.** Power drawn while the printer is idle (a heater left
   on), mains voltage dips; logged and announced, never acted on. Dips kept next to failed prints
   could explain them.
4. **Power in Fluidd and Mainsail's own panels.** Moonraker can show external sensors and record
   per print values in its job history; whether that works on the U1's Moonraker without an MQTT
   broker is not checked: a check first.
5. **Notifications.** Print done with the energy used, through noon92's notification plugin if it
   ships on B3, or Home Assistant.
6. **More than one Panda PWR.** A second one (a filament dryer, say) read on the same page.

## 5. Safe power-off after a print (milestone 3), step by step

Rewritten on 2026-12-02 (Mauricio's yes) after Lucio's answer (5.1): there is no host shutdown on the
U1 and none is coming, and switching the U1 off at the mains is how it is switched off today. So the
PWR's cut takes the place of the user's own switch, and the care moves from "shut the OS down
first" to "cut only at a quiet moment". Steps 1 to 3 and 8 to 11 are as before. The V1's calls (3.1)
are given beside the V2's. **DragonPWR has no countdown this plugin knows, so the power-off is not
offered on it** (the page says so).

1. **Only a transition the service saw itself counts.** `print_stats.state` going from `printing` to
   `complete` (and, if the user opted in, to `cancelled` or `error`) while the service was running and
   watching. On the U1 `complete` and `cancelled` stay latched until someone dismisses them on the
   screen (measured for Print Scheduler), so a service that starts up into `complete` (after an update,
   a reinstall, a reboot) must **not** act on it.
2. **Grace period** (setting, default 5 minutes): the page shows the time left and Cancel. A new
   print or Cancel aborts. Klipper activity (`idle_timeout.state` = `Printing`) does not: end-of-print
   macros keep it busy for a moment, so it holds the arming back instead (step 4).
3. **Cool-down**: every heater Moonraker lists (`heaters.available_heaters`: the extruders and the bed)
   below a threshold (setting, default 50 C) **and with no target set**, so the hotend fans can stop
   without heat creep. Wait, with a cap (30 minutes); past the cap, give up and stay on. **Read
   closed** (Daniel's review, 2026-12-02): no heater list, a print or Klipper state not in Klipper's
   own lists, or a temperature or target that is not a finite number counts as Moonraker not
   answering, never as cool or idle.
4. **A quiet moment, then flush** (replaces the host shutdown): right before arming, Klipper is idle
   (`idle_timeout.state` not `Printing`, `print_stats.state` not `printing` or `paused`), and the
   service calls `os.sync()` from its own process, so what is already written reaches the flash.
   **Then an ARMING phase is published, with the Panda PWR it is for, before anything is sent**
   (Daniel's second review). The next tick reads the settings and the printer afresh (the flush can
   take a while): a print started meanwhile ends the power-off, anything not quiet goes back to the
   cool-down. Then it checks the Panda PWR is still the same one, writes the record (a record that
   cannot be written means nothing is armed), and only then sends the arm, **checking once more,
   under the command lock and just before sending, that the Panda PWR followed is the one in the
   record** (Daniel's third review): an address change after the record was written arms nothing
   anywhere, and since nothing went out, the record says so and the power-off ends. From ARMING on,
   anything else that goes wrong, an error included, is handled as a countdown that may be armed. A
   write that starts after this (Moonraker's database, a log line) can still be cut, but a printer
   switched off by hand has the same exposure, and Lucio counts it usually safe (5.1).
5. **Arm the PWR.** V2: `{"pwr_info":{"countdown_target_s":<delay>}}`, which alone starts it, even
   when the value equals the stored one (measured). V1: `POST /set` with
   `countdown_val=<delay>&countdown_ctl=1&auto_poweroff=1` (measured by Daniel). Delay a setting,
   **default 60**, at least 60 (the V2's page never sends less; below that not measured), at most 600.
   No OS shutdown has to fit inside it any more; it only has to outlast the U1's boot until the
   service starts (step 10). The V2's count runs about 1.25 times slower than the clock (measured),
   which only adds margin; the plugin never relies on the count's timing.
6. **Verify** from the device's own readings, within 10 s: V2 `countdown_config` 1 and
   `sw_auto_power_off` 1 (it followed 2 s after the start, measured), `countdown_current_s` at most
   the delay; V1 `countdown_state` 1 and `auto_poweroff` "1" (polled, so allow two polls). If not:
   cancel (step 8), record why, stay on.
7. **Watch while it counts.** A new print, Klipper waking up, a heater given a target or above the
   threshold, Moonraker not answering, or Cancel on the page cancels it (step 8). **Told to stop**
   (an update, an uninstall, a daemon restart), the service cancels the countdown before it stops
   following the Panda PWR; the wait for a tick in flight, every request and every confirmation
   share one 15 s deadline, each request taking what is left of it when it starts (a stock V1's
   POST and the read after it included, Daniel's third review). A request's timeout is the socket's
   limit on silence, not on the request's length, so the stop also holds the deadline as wall-clock
   time itself: past it, the cancel is abandoned. A cancel it cannot confirm in time leaves the
   record counting, for step 9 at the next start (Daniel's reviews). **While it counts, only the
   Panda PWR it was armed on can say the countdown stopped** (stopped on the device): its reading
   counts only when it is current, the Panda PWR followed is that target, and the connection did not
   change while looking. Another Panda PWR reading "stopped" after an address change leaves the
   countdown, its target and its record as they are (Daniel's third review). **Measured from the adapter (read 2026-12-02):** the U1's init
   script stops a service with `start-stop-daemon -K`, which sends SIGTERM and does not wait, and a
   restart starts the next process 1 s later. So the service frees its port first (the web server
   stops before the cancel), and the process stays alive until the cancel is done. Whether the
   init script should wait for the process (`--retry`) is a question for Lucio. The PWR cuts its main output when its count ends (measured: the relay
   clicks, `sw_power` 0, the countdown back to stopped) **with no client connected** (measured), so
   a service that dies during the count does not stop the cut: that is now the intended outcome, not
   a hazard. Next boot, the page shows the last power-off with its time and how it ended (kept in the
   declared `data` directory).
8. **Cancel**: V2 `{"pwr_info":{"countdown_config":0}}` (measured: stopped, `sw_auto_power_off` 0,
   the count reset, no cut); V1 `countdown_ctl=0`, confirmed by `countdown_state` 0, **then**
   `auto_poweroff=0`, confirmed by the flag at "0" (both measured by Daniel, as two requests; the
   stop alone leaves the flag at 1, which did nothing in the 90 s watched). Confirmed by readings,
   never by the count, and only from the connection the command went to (a reconnect or a new
   address while waiting refuses the confirmation, as for a USB switch), **and only on the Panda PWR
   the countdown was armed on**: its address and model, and for a V2 the hash of its own uuid and MAC
   (a stock V1 has no identity of its own). After an address change, another Panda PWR saying
   "stopped" never clears what is owed to the first; the page says the countdown is still owed
   there (Daniel's second review). **A cancel that cannot be
   confirmed, an arm that was not confirmed, or a record that could not be written after arming all
   move to a cancelling phase** that tries again every tick, whatever else happens, until the readings
   show the countdown stopped; the page says plainly the printer may still switch off (Daniel's
   review). An error inside a step is logged and handled the same way, never left to end the loop.
9. **At service start, a running countdown is cancelled** (decided 2026-11-27, Mauricio), because
   **both the V2 and the V1 keep a countdown across a power cycle and restore their main output ON**
   (measured on each): after a mains outage during step 7, the U1 boots on the restored power and
   would be cut mid-boot when the restarted count ends. **Only while "Power off after print" is on**
   (Mauricio, 2026-12-02): with it off, the V2's own timer is left exactly as BIQU ships it. With it
   on, a cut a user armed on the V2's own page is cancelled too; the page and the log say so.
10. **Then, finish an interrupted power-off** (his idea, 2026-11-27): the service keeps a record of
    each power-off in its `data` directory (when it was armed, how it ended). If at start it finds
    **both** a running countdown **and** its own record of a power-off still counting, armed less than
    an hour ago, the power-off was interrupted before the cut: after step 9's cancel it starts again
    from step 2 (the grace period, so the user sees "Finishing a power-off a power cut interrupted.
    Switching off in 4:12, Cancel"; the cool-down passes at once on a cold printer), with a fresh
    countdown. With no running countdown, the cut happened (or someone stopped it) and the printer
    was switched on again on purpose: nothing is resumed. Only a record armed on the same Panda PWR is
    resumed. **A start-up cancel not confirmed by the end of the wait, or no reading at all while the
    record says a power-off of ours may be counting, stays owed** in the cancelling phase rather than
    being given up (Daniel's second review). **The record comes first, before the setting**
    (Daniel's third review): a record of ours still counting is settled whether "Power off after
    print" is on or off now, and only by the Panda PWR it names. Its countdown read stopped there
    closes the record; running there is cancelled there (and resumed only with the setting on);
    not read, read without a countdown, or another Panda PWR followed keeps it owed in the
    cancelling phase once the wait is over. With no record of ours, step 9 applies as before.
    **What this cannot fix:** when the restarted count is shorter than the boot until the service
    starts, the PWR cuts the U1 mid-boot before the service can cancel. Both models restart the
    countdown from its full length at power-up (measured on the V2 2026-11-28; Daniel's inference
    for the V1, 3.1), so **a delay longer than the U1's boot until the service starts closes the
    window**. Lucio's estimate is 25 to 30 s for the boot; the service start after it is to be
    measured. 60 s is the floor for that reason too.
11. **After a completed power-off, any mains outage turns the printer on again** (both models restore
    the output ON, measured on the V1 by Daniel and on the V2 on 2026-11-28; the V2 does not re-arm
    its countdown). Not a hazard (the U1 then boots normally), but a surprise: the README says so.

Every abort and every success is recorded with a reason, as Print Scheduler records refusals. A
record that cannot be written is said on the page; it never stops the sequence.

**The limit of a countdown the device runs (Daniel's review, 2026-12-02):** once armed, the
countdown belongs to the Panda PWR. If the plugin cannot reach it (its Wi-Fi drops, the service
crashes or is killed, the U1 hangs), nothing can cancel it, and it cuts when it ends: a print
started in that last minute from the screen or the slicer would be cut with it. The window is the
countdown's length, 60 s by default, after a quiet moment the plugin has checked. A device that
held the output ON when its client went silent would close it; neither the V1 nor the V2 does
that (measured: it cuts with no client connected).

### 5.1 How the U1 can shut down (read 2026-11-27, his pastes; Lucio's answer 2026-12-02)

- Moonraker's machine `provider` is `none`, `shutdown_action` `poweroff`, no `sudo_password`;
  `available_services` is empty. Its `BaseProvider.shutdown` (the U1's own
  `/home/lava/moonraker/moonraker/components/machine.py`, line 1170) runs `systemctl poweroff` through
  its sudo helper. **The U1 has no `systemctl`, no `sudo` and no `shutdown`** (`command -v`), and its
  PID 1 is `init` (Buildroot, `/etc/init.d` scripts). So `POST /machine/shutdown` cannot work on the U1
  (read from the code and the binaries; not called). The U1 has BusyBox-style `/usr/sbin/poweroff`
  and `/usr/sbin/halt`.
- So the shutdown is a daemon and jinni capability (the realm law: the device fact, which command
  and which stop scripts, belongs in the U1's jinni), never a script in the plugin. For Lucio.
- **Lucio, 2026-11-30:** Snapmaker's screen has no shut-down path of its own, and the U1's root
  filesystem is read-only by default (the writable parts are `/oem` and `/userdata`, `u1-facts.md`);
  a boot takes about 25 to 30 s. **His answer on a host shutdown (relayed by Mauricio, 2026-12-02):
  cutting power is usually safe on the U1 because its system is read-only, and the screen has no safe
  shutdown path either.** So no host shutdown is coming from the daemon and jinni, and switching the
  U1 off at the mains is how it is switched off today anyway. What stays writable is `/userdata` and
  `/oem` (Moonraker's database, Klipper's and our files, the logs, uploaded prints), so a cut during a
  write there can still spoil that one file. Step 6 is to be redesigned around that (proposed,
  2026-12-02; not decided).
- Not known yet: how long `poweroff` takes on the U1 until it is safe to cut, and whether the U1's
  board stays powered after `poweroff`.

## 6. Shape (proposed)

Repo `Bespok3d/panda-pwr` (private while unreleased; public before the first release, see
`CONTRIBUTING.md`). The plugin lives in `panda-pwr/` (manifest, `files/`,
`doc/`, `tests/`), `scripts/check.sh` on `@bespok3d/tooling` from npm (on the `lib_bespok3d`
submodule until 2026-12-13), `CLAUDE.md`, `AGENTS.md`, `CONTRIBUTING.md`,
and the release setup copied from Bespok3d/panda-breath on 2026-12-02 (Mauricio's call): `pr-gate.yml`
(the whole gate on every pull request), `pr-build.yml` and `pr-build-comment.yml` (a package to
download for every pull request, never published), `release.yml` (b3-builder's managed release on a
`plugin-panda-pwr-v<version>` tag, then the atom registered in the org's main index) and
`scripts/tag_version_guard.sh`. The repo goes public for the first release (org secrets do not reach
a private repo on GitHub's free plan, and the app cannot download a private repo's release assets). Brought up to panda-breath's
shape again on 2026-12-13: every action pinned to a commit, b3-builder 0.2.0 (main-index now
refuses an entry that leaves out a field the builder derives from the signed package), the current
index registration. Licence: AGPL-3.0-or-later (Mauricio, 2026-11-24; nothing vendored).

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
| `POWER_OFF_CUT_DELAY_SECONDS` | `number` | 60 | The countdown armed on the PWR, 60 to 600; longer than the U1's boot until the service starts (section 5, step 10) |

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
- ~~Whether High Security on closes `/ws` and `/device-info` to a client with no login.~~
  **Measured 2026-11-29 (his V2, firmware V1.0.0, API 4, High Security switched on by him,
  `pwr-probe.py`):** `/device-info` still answers 200 with no login (model, firmware, API version);
  `/auth/status` answers `enabled: true`, `authenticated: false`, `channel_ready: false`; every data
  path (`/update_ele_data`, `/get_state`, `/api/v2/info`, `/api/v2/state`, `/`) redirects 302 to
  `/login`, `/get_power` answers 401; `/ws` still upgrades (101) but sends **nothing in 30 s**: no
  first message, no pushes. So High Security closes the Wi-Fi password leak to a client with no
  login. The plugin (0.0.15) still names the V2 and its firmware, then shows "not reachable" and
  "the connection to the Panda PWR was dropped" with the last readings marked not current (his
  screenshot): right that it reads nothing, wrong about why. **0.0.17 (written 2026-11-29):** a
  recognized V2 is asked `/auth/status` before `/ws` (`high_security.py`, `recognition.py`); with
  `enabled` true and `authenticated` not true the state is `login-required`, the page says High
  Security is on and how to turn it off, `/ws` is not opened, and it is asked again on the usual
  retry (at most 15 s apart); any other answer follows as before. Only the two flags are read (the
  answer also carries a session id). **0.0.17 on his U1 (2026-11-29, 23:47 Berlin, his
  screenshot): with High Security on, the page shows the sentence, names the V2 and firmware, and
  keeps the history. High Security off again: read again with no restart (his word).** Full support means the V2's login (challenge, salted rounds,
  `PWRSESSION` cookie), worked out from the device, not published: after 0.1.0, and asked of BIQU.
  **Read from the V2's own page and measured on his V2 (2026-11-30, handoff file 20):** the login
  works from Python's standard library (PBKDF2-SHA256, 20000 rounds, then HMAC proofs both ways);
  with the `PWRSESSION` cookie on its handshake `/ws` sends the first message and the pushes as with
  High Security off, and the cookie works for a second connection. The salt stayed the same between
  challenges, so the derived verifier could be kept in place of the password (proposed). Where the
  credential is kept (a setting, or the plugin's own page, his idea) is not decided.
  **Decided 2026-11-30 (Mauricio): the plugin's own page.** **0.0.19 (written 2026-11-30):** a toggle
  `V2_HIGH_SECURITY_LOGIN`, off by default (an experiment, to hide or remove before 0.1.0 if not
  ready; **decided 2026-11-30 (Mauricio): it ships in 0.1.0 as it is, the toggle off by default**); with it on, the page shows a form (`POST /v2-login`, `POST /v2-login/forget`, both behind
  Moonraker's auth in nginx). The password is tried on the V2 once and never kept: the verifier,
  salt and rounds go to `$BESPOK3D_PLUGINS/panda-pwr/v2-login.json` (mode 600; the plugin's own
  directory, which an update keeps and an uninstall removes, read in the daemon's extraction and
  uninstaller, 2026-11-30). One login per follow; a refused login, a changed salt or a V2 that
  cannot prove the verifier marks the file refused and nothing is tried until a new password is
  entered; `/ws` then carries the cookie and an Origin. Modules: `v2_auth_protocol.py`,
  `v2_auth_http.py`, `v2_login.py`, `v2_credential.py`, `v2_login_setting.py`,
  `v2_high_security_access.py`, `v2_login_routes.py`, `page_v2_login.py`, `assets/v2_login.js`.
  Tested against a pretend V2 whose login is written separately in the tests.
  **The first build on his U1 (2026-11-30, his screenshots and pastes):** with the setting off it
  reads and says so; the form shows when on; the password was accepted and the V2 read; the file
  is `-rw------- root root` in `/userdata/bespok3d/usr/local/plugins/panda-pwr/`, so the service
  writes there; **a USB switch from Fluidd failed** ("Error Setting Device Status"); after "Forget"
  the file was gone but the page kept reading (the open session stayed up); the banner kept the
  old state until the next retry; the form looked bare. **Fixed in the same 0.0.19 (not
  released):** commands are signed while logged in (`v2_signed_commands.py`: `seq` from 1,
  `payload`, `mac` = HMAC(session key, `PWR-WEB-WS-V1:<seq>:<payload>`), as the V2's page does);
  saving or forgetting drops the connection and follows again at once (`PwrMonitor.follow_again`),
  showing "Logging in" meanwhile; the page's look. **Daniel's advice (2026-11-30), taken:** the
  login is tied to the device (`v2_identity.py`, a SHA-256 of `/device-info`'s uuid and mac); the
  routes refuse requests from other sites (a header only the page's script sends, and the Origin's
  host must be the page's own); atomic writes and forget were already there; refusals are told
  apart from network failures. **The fixed 0.0.19 passed on his U1 (2026-11-30, his word):** the
  login with the banner following it, USB switched from Fluidd while logged in, Forget back to
  asking for the password, everything off again afterwards. Not measured: the session's lifetime, a login blocked for too many
  attempts (retried on the usual wait, at most 15 s).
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
- **DragonPWR, from Daniel's source review (2026-11-27, against DragonPWR `main` at f87ee2b; his
  advice, not measured with the plugin):** read `GET /api/v2/state`; its `/update_ele_data` answers
  compatibility zeros, not measurements. Readings can be **partly null** (valid RMS voltage and
  current with power, frequency or energy null; energy not implemented yet), and today's reading
  parser rejects the whole reading then: partial readings have to be carried through the model, the
  history and `/metrics`, keeping a real zero apart from a missing value, honouring `meter.status`
  and `meter.reasons`, with sample counts per quantity. USB-A: `POST /api/v2/command` with
  `{"output":"usb1","on":true}` (or false) and the header `X-Dragon-Auth`, `web` when no control
  token is set, else the token; the answer is the state snapshot. **The token is not limited to USB**,
  so the plugin never logs or serves it. The platform stores and returns the text setting unmasked. Gate on the advertised `usb_switch`
  capability, keep the USB-only command tables, refuse USB-C locally, and do not enable DragonPWR's
  experimental V2 controls. Also: validate the product identity, keep the reported firmware version.
  Live DragonPWR testing is his next step, under separate authorization. **Reading done in 0.0.14** (above);
  the USB switch with the token is 0.0.16 (moved from 0.0.15, Daniel, 2026-11-28). Not yet: an API version to refuse (`/api/v2/info` has none;
  `ui.schema` is the UI's; Daniel confirmed, 2026-11-27, and will propose a top-level `api_version`
  in DragonPWR with a documented compatibility contract).
- ~~**`/metrics` exports the energy counter as kWh even when `energy_unit_confirmed` is false**~~
  (Daniel, 2026-11-27): **fixed in 0.0.13**, the counter is left out until its unit is confirmed.
  Leaving out a missing value rather than publishing a zero comes with DragonPWR's partial readings.
- **`pwr-probe.py`'s redaction is incomplete** (Daniel, 2026-11-27): which field slipped is in his
  evidence, not yet read here.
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
- ~~**The V2's countdown:** which `pwr_info` fields arm the cut, whether `sw_auto_power_off` cuts at
  zero, whether it survives a PWR reboot~~: measured 2026-11-27 (3.2). It survives a power cycle,
  which brings step 9 of section 5 (cancel at service start), not decided.
- **Stock V1, `/get_state`:** it gives the setup hotspot's password to anything on the LAN. The
  plugin never reads `/get_state` beyond `fw_version`, and never logs it (as with the V2's dump).
- **The security of the V2's open page:** the Wi-Fi password in the WebSocket's first message, and
  firmware upload from the page, both open to the LAN while High Security is off. Tell BIQU (the
  thank-you message in handoff file 19 is still unsent). If the plugin is to work with High
  Security on, it needs the login (a salted challenge, a proof, a session cookie; not studied).
- **Other routes on the V2, not chosen:** its Home Assistant MQTT client (needs a broker the PWR
  connects to), and the Bambu MQTT client (emulating a Bambu printer on the U1, the last resort).
- **Liveness and freshness are two things** (Daniel, 2026-11-28): whether the connection to the
  Panda PWR is alive (the monitor's state, TCP keepalive on a V2) and whether its last value is
  current (`freshness.py`, a limit per firmware family) are reported apart in `/status`. A V2 that
  stays connected and sends nothing for 120 s is reconnected anyway; `/metrics` and the USB switch
  use the freshness rule.
- **A standard-library WebSocket client** is needed here and by Layer Intervalometer's open question
  7. With a third user it goes into `lib_bespok3d`; with two, each keeps its own (rule of three).
  Written for 0.0.2: `websocket_handshake.py` and `websocket_connection.py` (reading only; it sends
  nothing but a pong and a close).
- ~~`CLAUDE.md` V1-only~~: updated on 2026-11-26 at Mauricio's word ("It was never supposed to be
  V1 only"): both models, the V2's forbidden requests, the first message's secrets. The forbidden
  list test (`test_manifest.py`) now holds the V2's forms too, with tests of the patterns themselves.
- ~~Exact countdown semantics on the V1~~: measured by Daniel, 2026-11-27 (3.1). Still open: whether
  `auto_poweroff=0` with the stop clears the flag, and whether the countdown restarts from its preset
  at power-up (inferred).
- ~~Does the V2's own Bambu-linked "power off after printing" stay inert with no Bambu printer
  bound?~~ Stayed off (0) with none bound, through every countdown (2026-11-27).
- ~~Does Moonraker on the U1 allow `machine/shutdown`?~~ It cannot (5.1). **For Lucio: a host
  shutdown offered by the daemon and the U1's jinni**, which the plugin requests and which reports
  failure. Still open: Snapmaker's own shutdown path, how long it takes, the board after `poweroff`.
- Story 4 (power on from the app): who owns it, and does the app have the PWR's address.

### 0.0.20 native USB integration (originally planned for 0.0.18)

**0.0.21: the token setting defaults to `web` (found by Mauricio on his U1, 2026-11-30, during the
V2 check of 0.0.20):** saving any of the plugin's settings in the B3 app failed with
`daemon 400: Variable 'DRAGONPWR_CONTROL_TOKEN' allows only letters, numbers, spaces, and
. , - : / _ @. Got: ''`. The app sends every field, and the daemon on the printer refuses an
empty text value. **Daemon 0.15.0 accepts one** (released 2026-11-30; on his U1 the field emptied
and saved, and the page kept reading), but the plugin declares `min_daemon_version` 0.14.0, so the
default stays. `web` is what the plugin already sends when no token is set, so the
default changes nothing on the device; the page treats `web` and empty alike as no token. A test
holds that no optional text setting defaults to empty. With `web` typed in, the V2 check passed:
readings, USB-A and USB-C from Fluidd, the High Security login, switching while logged in, Forget,
and reading again with everything off.

Native discovery retains the device and boot identifiers and USB capability. The USB-only
transport accepts an explicit control header, sends one request, and never follows redirects or
replays a refusal. The existing USB routes now dispatch native USB-A explicitly, with a serialized identity and
state check before and after the command. The optional printer-scoped text setting is read from
user_vars.json at use time; empty selects web mode, with no fallback on refusal. The platform
stores and returns this value unmasked; the plugin does not publish it. The native API does not
provide an atomic conditional command, so the identity checks cannot eliminate the race between
verification and dispatch. Native polls and commands share a lock, confirmed state is published immediately, and a changed
boot identity ends the native follower for rediscovery.

The 0.0.20 integration retains upstream 0.0.19 recognition, High Security blocked states,
login/logout and signed V2 commands. Readable DragonPWR uses the shared-lock native follower,
never the generic reader. Identityless devices remain readable but cannot switch.

Native recognition is retained across ambiguous replies, authentication refusals and network
failures. A native endpoint returning HTTP 302 or 404 permits read-only investigation of a
replacement. A second native probe must agree that the native endpoint is absent before a stock
replacement is accepted. Contradictory replies veto the replacement. The remembered native
address is cleared only after another supported family identifies itself.

Generation transitions and USB dispatch share a command lock, separate from the native
polling lock. Native commands acquire the command lock before the polling lock. Native polling
alone acquires only the polling lock, so firmware recognition can proceed while polling is
blocked. A new follower starts without a reading from its predecessor. Commands require a
current reading from the recognized family, and confirmation is checked against the dispatch
generation. Stock and V2 reading callbacks do not acquire the command lock.
Login, Forget and follower transitions can wait behind an in-flight USB command, bounded
by the device request timeouts and the command confirmation timeout.

The original native implementation passed software, read-only and web-mode USB hardware checks
on 2026-11-29. The integrated 0.0.20 implementation subsequently passed independent software
review with nonblocking recommendations and hardware checks on 2026-11-30: metering,
eight physically witnessed USB transitions, two expected authentication refusals, automatic
reboot recovery, token retention and restoration of web mode after token revocation.
The transient stale/unreachable page during reboot was not captured and remains deferred.

The replacement-recognition change is a maintainer review follow-up, not part of the earlier
physical acceptance campaign. Integrated V2 regression remains for Mauricio's acceptance.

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

Made on 2026-11-27 (Mauricio), on what the versions mean:

- **0.1.0 is the first release**, tied to what is shipped and checked, not to answers: live readings
  (milestone 1), the USB switches (2) and the history (2b) on the V2, a stock V1 and a V1 on
  DragonPWR. Before it (the USB switch refused while printing and history pruning by days were both
  seen on the U1 on 2026-11-30): upstream acceptance of the integrated DragonPWR contribution, and BIQU told that the plugin supports the
  community firmware (section 10). The V2 High Security login ships in it, its toggle off by default
  (Mauricio, 2026-11-30).
- **0.2.0 is the safe power-off** (milestone 3, section 5), in the `experiment` channel, off by
  default. It needs many cuts on hardware, so it was kept out of 0.1.0. **No host shutdown (2026-12-02,
  Mauricio, after Lucio's answer, 5.1):** the cut takes the place of the U1's own switch, at a quiet
  moment with the disks flushed (section 5, step 4); the countdown's default delay is 60 s.

Agreed with Daniel on 2026-11-27 (Mauricio and Daniel), on DragonPWR:

- Daniel reviews 0.0.14's DragonPWR part (`dragonpwr.py`, the detection) and qualifies it on a real
  DragonPWR. **Daniel owns 0.0.16, the USB switch with the control token; Mauricio reviews it**
  (it was 0.0.15; Daniel gave 0.0.15 to the V2 keepalive change, 2026-11-28).
  His `feat/dragonpwr-native` branch was preparation only, nothing to reconcile.

Made on 2026-11-29 (Mauricio), on the DragonPWR control token for 0.0.16 (asked by Sara, Daniel's
AI assistant):

- The platform has no secret setting today (types text, number, select, toggle, http-port, address,
  url; values kept in plain text in `user_vars.json` and served back unmasked by the daemon's
  `GET /plugins/<id>/config`; values limited to letters, numbers, spaces and `. , - : / _ @`; read in
  `Bespok3d-desktop` and `daemon` on 2026-11-29). The token is an optional plain `text` setting,
  `DRAGONPWR_CONTROL_TOKEN`, as material-tags takes its keys; read from `user_vars.json` at use time,
  never referenced by a template or command, never logged or served, held by a test with a fake
  token. The README says it is stored unencrypted. No credential mechanism of the plugin's own; a
  secret setting type is a platform question for Lucio, not a blocker.
- Tokenless mode is supported: no token means `X-Dragon-Auth: web`. A set token never falls back to
  `web`; a refusal is reported and nothing is switched. With no token set in the plugin, the page
  warns without claiming the device has none (an empty setting does not prove the device has no token;
  Sara's point, 2026-11-29).
- Token characters (Sara, 2026-11-29, read from DragonPWR): 1 to 64 printable ASCII characters, no
  space, punctuation such as `+` and `=` allowed. The daemon's setting allowlist accepts only a subset,
  so the README documents the subset that works; DragonPWR's token contract is not changed. A wider
  character set is part of the secret setting question for Lucio.
- Sara builds 0.0.16 on the 0.0.15 baseline (transport and identity already on Daniel's private
  branch) and sends it through Daniel after validation.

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
