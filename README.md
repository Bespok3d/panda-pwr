# panda-pwr

A Bespok3d plugin for BIQU's **Panda PWR** smart power controller (V1 and V2): the mains switch
with an energy meter and a switchable USB port that sits between the wall and the printer. It brings
the Panda PWR into the printer's own web interface, and never cuts the power to a running printer.

Bespok3d is a printer-agnostic plugin manager for Klipper printers on stock firmware. Plugins are
signed `.b3` packages that the Bespok3d desktop app installs through a daemon on the printer.

## Status

**0.1.0, the first release, in the `testing` channel.** Install it from the Bespok3d app's store.
Its page at `/panda-pwr/` shows the Panda PWR's live readings, its USB ports are switches in Fluidd
and Mainsail (locked while a print runs), and it keeps a minute-by-minute history with charts, a
JSON API and Prometheus metrics. It works with a Panda PWR V2, a V1 on BIQU's own firmware and a V1
on the DragonPWR community firmware, all checked on real hardware.

Next is milestone 3: switching the printer off safely after a print, once its computer has shut
down cleanly, off unless you turn it on. The plan, milestone by milestone, is
[DESIGN.md](DESIGN.md), with what each firmware speaks in its section 3. What each version changed
for users is in [panda-pwr/doc/CHANGELOG.md](panda-pwr/doc/CHANGELOG.md), and the builds before the
first release in [CHANGELOG_DEV.md](CHANGELOG_DEV.md).

## Layout

```text
panda-pwr/                  the plugin: what the builder packs
  manifest.json             the release contract
  files/bin/panda-pwr.py    the service's entry point
  files/lib/panda_pwr/      the service (Python standard library only)
  files/etc/nginx/locations/panda-pwr.conf
  doc/                      the store page, changelog and attributions
  tests/                    pytest suite, and run.sh for CI and the release Action
scripts/check.sh            the gate
package.json                pins @bespok3d/tooling, the shared gate helpers (`npm ci`)
DESIGN.md                   the plan and what has been measured
CLAUDE.md, AGENTS.md        the contract for AI assistants
CONTRIBUTING.md             setup, gate, build, release
CHANGELOG_DEV.md            the builds before the first release
```

## Working on it

Read [CONTRIBUTING.md](CONTRIBUTING.md), and [CLAUDE.md](CLAUDE.md) if you work with an AI
assistant. The user-facing page is [panda-pwr/doc/README.md](panda-pwr/doc/README.md).

Panda PWR is a product of BIQU / BIGTREETECH, who supplied the hardware this plugin is developed on.

## Licence

GNU Affero General Public License, version 3 or later. See [LICENSE](LICENSE).
