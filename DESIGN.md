# Panda PWR plugin: design

The plan for this plugin, started on 2026-11-24 from desk research (Bespok3d handoff file 20). Every
claim is marked **read** (BIQU's docs and repo, Moonraker's docs), **measured** (seen on a device or
a printer, with the date) or **proposed**. Update it in the same change as the code it describes.
Rule Zero applies.

**State (end of 2026-11-24): 0.0.1 written (milestone 0), committed and pushed (`a49320f`). Not yet
installed on a printer. Nothing measured on a Panda PWR yet.**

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

Read (BIQU's `pwr_api.md` in `bigtreetech/PandaPWR`, written for V1):

| Call | What it does |
| --- | --- |
| `GET http://<pwr>/update_ele_data` | JSON: `countdown_state`, `auto_poweroff`, `countdown`, `voltage`, `current`, `power`, `power_state`, `usb_state`, `ele` (energy) |
| `POST http://<pwr>/set`, raw form body | `power=0/1`, `usb=0/1`, `reset_usage=1`, `countdown_ctl=0/1/2/3`, `countdown_val=1..86400`, `auto_poweroff=0/1`, `factory=1`; several joined with `&` |
| `GET http://<pwr>/get_power` | The same values in a binary frame with a CRC16. Not used |

- **No authentication** on the device: anything on the LAN can switch it. The store page says so.
- **V2 is inferred, not confirmed** to answer the same calls (a newer firmware line in the same repo
  keeps them). Check 1 in section 9 settles it. If V2 differs, one `select` setting picks the model;
  if not, no setting.
- `factory=1` and `reset_usage=1` are never sent by the plugin (destructive). `power=0` is never sent
  (section 2). `power=1` is not needed (if the printer is running, it is on).

## 4. Scope by milestone

| Milestone | What | Proves | State |
| --- | --- | --- | --- |
| 0 | Installs; a supervised service serves `/panda-pwr/` and `/panda-pwr/health`; nothing talks to the PWR | The plugin's plumbing on a U1 | Written as 0.0.1. **Installed on Mauricio's U1 by 2026-11-25 (measured, his paste): `/panda-pwr/health` answered `{"service": "panda-pwr", "version": "0.0.1", "status": "ok"}`.** Not yet reported: the page's installed sentence, the service back after a power cycle, an uninstall that leaves nothing. Passed when those three are seen |
| 1 | The page shows live readings (story 1), refreshed every few seconds; "PWR not reachable" said plainly | The API on V1 and V2, from the printer's network | Not started |
| 2 | USB port as a Moonraker power device (story 2), `locked_while_printing: True` | Moonraker's `http` power type on the U1 | Not started |
| 3 | Safe power-off after a print (story 3), off by default | The whole hazard of section 2, on hardware, many times | Not started |
| Later | Energy per print (meter at start and at end, kept with the print's name); a Fluidd tile | | |

Milestone 3 is the only one with risk; it gets its own checks (section 9) and a long `experiment`
period.

## 5. Safe power-off after a print (milestone 3), step by step (proposed)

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
- **nginx location** `/panda-pwr/`: page and `/health` unguarded; every POST (Cancel, settings) an
  exact location behind a `panda-pwr-auth` subrequest to Moonraker's `/access/user`.
- **Moonraker fragment** (milestone 2), rendered from the user's host:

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

## 7. Settings (`config`, proposed)

| Key | Type | Default | Notes |
| --- | --- | --- | --- |
| `PANDA_PWR_HOST` | `address` | none, required | IP or `.local` name; the page says to reserve the IP in the router |
| `POWER_OFF_AFTER_PRINT` | `toggle` | off | Story 3 |
| `POWER_OFF_ALSO_AFTER_FAILED` | `toggle` | off | Also after `cancelled` and `error` (some want to inspect a failed print) |
| `POWER_OFF_GRACE_MINUTES` | `number` | 5 | |
| `POWER_OFF_COOL_BELOW_C` | `number` | 50 | |
| `POWER_OFF_CUT_DELAY_SECONDS` | `number` | 120 | Time from OS shutdown to the cut |

## 8. Tests

In 0.0.1 (30 tests, `panda-pwr/tests/`): the manifest promises, the forbidden device requests over
every shipped file, the page (no absolute path, no form-property names, escaping), and the running
service (routes, a POST body that does not poison the next request, a clean stop on SIGTERM).

From milestone 1 on, against stand-ins, no device and no printer: a pretend Panda PWR (a tiny HTTP server on loopback
answering `/set` and `/update_ele_data`, able to refuse, hang or answer oddly), a pretend Moonraker,
an injected clock.

- Manifest tests (the handoff's list), plus: no route or macro ever sends `power=0`, `factory=1` or
  `reset_usage=1`.
- Story 3 as data, one test per outcome: a `complete` seen at start-up does nothing; Cancel aborts;
  a new print in the grace period aborts; hot heaters wait and then give up; arming refused stops
  before shutdown; shutdown refused disarms; the PWR unreachable at any step means stay on.
- The Moonraker fragment renders with the host and nothing else; no `$` left unrendered.

## 9. Checks before code (read-only; Mauricio runs them, one per block)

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

- V2 vs V1 API (check 1). V2's rating (check 4).
- Exact countdown semantics: does `auto_poweroff=1` cut at zero, does a running countdown survive a
  PWR reboot, does `countdown_ctl=0` always cancel it.
- Does the V2's own Bambu-linked "power off after printing" stay inert with no Bambu printer bound?
- Does Moonraker on the U1 allow `machine/shutdown`, and does the U1 need anything before a cut
  (Snapmaker's own shutdown path, a `sync`)? If Moonraker cannot, this is an adapter (jinni) question
  for Lucio, not a script in the plugin.
- Story 4 (power on from the app): who owns it, and does the app have the PWR's address.
