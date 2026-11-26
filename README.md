# panda-pwr

A Bespok3d plugin for BIQU's **Panda PWR** smart power controller (V1 and V2): the mains switch
with an energy meter and a switchable USB port that sits between the wall and the printer. It brings
the Panda PWR into the printer's own web interface, and never cuts the power to a running printer.

Bespok3d is a printer-agnostic plugin manager for Klipper printers on stock firmware. Plugins are
signed `.b3` packages that the Bespok3d desktop app installs through a daemon on the printer.

## Status

**0.0.2, milestone 1, `experiment`.** The plugin's page at `/panda-pwr/` shows the Panda PWR's live
readings, read-only: a V2 over its WebSocket, a V1 on BIQU's firmware over HTTP. A V1 on the
community firmware is recognized, not read yet. Written and gated; not yet installed on a printer
(0.0.1 was, on a Snapmaker U1). The plan, milestone by milestone, is [DESIGN.md](DESIGN.md), with
what each firmware speaks in its section 3.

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
lib_bespok3d/               submodule: the shared gate tooling
DESIGN.md                   the plan and what has been measured
CLAUDE.md, AGENTS.md        the contract for AI assistants
CONTRIBUTING.md             setup, gate, build, release
```

## Working on it

Read [CONTRIBUTING.md](CONTRIBUTING.md), and [CLAUDE.md](CLAUDE.md) if you work with an AI
assistant. The user-facing page is [panda-pwr/doc/README.md](panda-pwr/doc/README.md).

Panda PWR is a product of BIQU / BIGTREETECH, who supplied the hardware this plugin is developed on.

## Licence

GNU Affero General Public License, version 3 or later. See [LICENSE](LICENSE).
