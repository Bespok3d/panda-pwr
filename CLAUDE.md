# panda-pwr: instructions for AI assistants

You are working in a Bespok3d plugin repo. Bespok3d is a printer-agnostic plugin manager for Klipper
printers that runs on stock firmware, with no custom-firmware flashing. This repo publishes the
`panda-pwr` plugin as a signed `.b3` package that the Bespok3d desktop app installs onto a printer
through the on-printer daemon. This file is the contract for any LLM or agent that edits this repo.
Contributors here often work with AI assistance, so the rules and the design intent are written down
and enforced in the gate, not left implicit. The human reviewer rejects a PR that ignores them.

If you are a non-Claude tool, `AGENTS.md` points you here.

## What this repo ships

A plugin for BIQU's **Panda PWR** smart power controller, **V1 and V2 alike**: the mains switch with
an energy meter and switchable USB that sits between the wall and the printer. A small supervised
Python service, standard library only, reads the Panda PWR over the LAN and shows it in the printer's
web interface. The two models speak differently: the V1 the HTTP interface BIQU documents (read,
never measured yet), the V2 JSON over a WebSocket at `/ws` (measured on 2026-11-26; `DESIGN.md`
section 3 has both). Neither is the "real" one: the plugin supports both, and a change for one model
says what it does on the other. The plan, milestone by
milestone and with every claim marked measured, read or proposed, is `DESIGN.md`. Read it before
changing anything.

**The hazard that shapes everything here: the Panda PWR powers the printer's own computer.**
Cutting its main output while the printer prints, heats or writes kills Klipper, Moonraker and the
Bespok3d daemon mid-job and can spoil the print or a file being written. So:

- Nothing in this repo ever asks the device to cut the main output, reset itself or wipe its energy
  count: on the V1 `power=0`, `factory=1`, `reset_usage=1`; on the V2 `sw_power` set to 0,
  `set.factory_reset`, `reset_usage`. Nor does it ever write the V2's Wi-Fi, hotspot, broker or
  printer settings. The main output is never registered as a Moonraker power device or given an
  "off" button anywhere. A test enforces the forbidden requests over every shipped file.
- **The V2's first WebSocket message carries the user's Wi-Fi password in plain text** (and other
  credentials). The plugin keeps only the readings from it and drops the rest at once: never logged,
  stored, shown or served. A test holds this with fake secrets.
- The only path to "off" is the opt-in power-off after a print in `DESIGN.md` section 5: never
  while printing, heating or writing. After a print, at a quiet moment (no print, Klipper idle,
  heaters cooled), the service flushes the disks, arms the device's own countdown and verifies it
  from the device's readings; the device cuts mains when it ends. The U1 has no shutdown of its own
  and is switched off at the mains anyway (Lucio, 2026-12-02), so the cut takes the place of that
  switch. Countdown commands are built in one module only, and a test holds that.
- Any doubt aborts toward "stay on". A printer left on costs cents; a cut during a write can cost
  the printer.

Read `CONTRIBUTING.md` for the repo's layout, build, and release mechanics.

## The model: a plugin declares WHAT, never HOW

A Bespok3d plugin is declarative. The plugin's `manifest.json` declares WHAT the printer should end
up with (files placed at a destination `class`, a supervised service, a `restart` hook), never a
path, a raw shell command, or a setup script that runs on the printer. The daemon realizes it.

- **No plugin scripts.** No shell script, no `postinstall`, no code meant to run on the printer to
  do setup. If the daemon cannot express what the plugin needs declaratively, that is a daemon or
  adapter change, not a script smuggled into the plugin. (Shutting the printer's OS down for the
  power-off feature goes through Moonraker; if Moonraker cannot, that is an adapter question.)
- **Plugin isolation.** The plugin owns its own directory under `/userdata/bespok3d/` and integrates
  by symlink. Teardown removes its own files and leaves the user's data intact.
- **The printer is never left broken.** The daemon's auto-deactivate safety net peels off a plugin
  that breaks Klipper or Moonraker; do not defeat it.
- **`manifest.json` is the release contract.** Bump its `version` to cut a release, there only: the
  service reads its version from the manifest. Do not hand-edit `index.json`, the `.atom.json`,
  `index.json.sig`, the manifest's `files`, or anything under `dist/`: the builder makes them.
- **Documentation alone does not earn a version bump.** It rides the current version.
- **Every version bump writes its own `panda-pwr/doc/CHANGELOG.md` entry, in the same change**,
  saying what changed for somebody using the plugin and why. A test checks the entry exists.
  The public changelog starts at 0.1.0, the first release. `CHANGELOG_DEV.md` at the repository root
  is the history before it, 0.0.1 to 0.0.21: frozen, never added to and never packaged.

## The non-negotiables

1. **RULE ZERO: no em-dash or en-dash, anywhere** (code, comments, docs, commit messages, text
   handed over to paste). Use a comma, colon, semicolon, parentheses, or two sentences. A hyphen in a
   compound word is fine. The gate's em-dash guard fails the build on a violation.
2. **Every identifier carries domain meaning.** No `a`/`b`, `tmp`, `data`, single letters.
3. **Nesting beyond one level is suspicious.** Guard clauses, early returns, extracted named
   functions, a named lookup instead of a nested ternary.
4. **Separation of concerns.** One responsibility per file and function; about 150 lines per module
   is the ceiling.
5. **Rule of three.** The third copy of a block, shape, or constant gets extracted.
6. **Never commit a real secret or a real LAN value.** No real IP addresses, hostnames, serial
   numbers or tokens. Fixtures use documentation addresses (`192.0.2.x`) and `.example` names.

## How to work a change

1. **Understand first.** Read `DESIGN.md`, the manifest, `files/` and `doc/README.md`. If the intent
   is unclear, ask one specific question and stop.

   **Treat this repo's own prose as a lead, not as a fact.** Re-derive a recorded finding from the
   code or the data before acting on it, and correct the record in the same change. Rank sources:
   what runs on the printer and the device, then a reference plugin, then the platform docs, then
   anything written here. BIQU's API document was written for the V1; what the V2 answers is
   measured, not assumed.
2. **Scope it to a user story** from `DESIGN.md`. Implement only what the story needs.
3. **Write the change** to the rules above.
4. **Run the gate and make it green:** `bash scripts/check.sh` (it needs the shared helpers
   from the `@bespok3d/tooling` npm package pinned in `package.json`: `npm ci` once from the repo
   root). It runs ruff, mypy and pytest over the
   plugin's Python, and the shared detectors: release-trigger, manifest-origin, workflow-pinning,
   the em-dash guard and shellcheck.

   **A green gate is not always a green gate.** `shellcheck_repo` prints `skipped (not installed)`
   where shellcheck is missing and the summary still says all passed. Say which checks actually ran.
5. **On a gate failure, fix the cause.** A detector genuinely wrong about one line gets a
   per-instance justified allow (`# gate-allow <metric>: <reason>`), never a blanket mute.
6. **Add a regression test in the same change** that fails on the old behaviour (prove it) and passes
   on the new. Talking to the device is tested against a pretend Panda PWR on loopback, never a real
   one.
7. **Keep the docs current**: `panda-pwr/doc/README.md`, the changelog, and `DESIGN.md` (its
   milestone table and what was measured).

## Hard constraints

- **Git: read, never write.** An assistant may run git commands that only read: `status`, `log`,
  `diff`, `show`, `blame`, `branch` or `tag` to list, `remote -v`, `ls-files`, `check-ignore` and
  the like, so it can see the history and the working tree for itself instead of spending a round
  asking. Nothing that writes: not `add`, `commit`, `push`, `pull`, `fetch`, `checkout`, `switch`,
  `restore`, `reset`, `stash`, `merge`, `rebase`, `rm`, `mv`, `clean`, `tag` or `branch` to create
  or delete, and nothing that edits the config, the refs or the index. The maintainer commits and
  pushes; hand over exact commands instead, one per code block.
  On the maintainer's machine the repo is reached over a mount that refuses unlinks, so a read that
  refreshes the index (`status`, `diff`) can leave an empty `.git/index.lock` behind, and a stale one
  blocks the maintainer's next commit with `Unable to create index.lock: File exists`. After any git
  command, clear it by moving it rather than deleting it:
  `mkdir -p _trash/git-locks && mv -f .git/index.lock .git/modules/*/index.lock _trash/git-locks/`
  (both paths, and neither existing is fine).
  When a change bumps the manifest version, the commit title starts with it:
  `0.0.2: read the power meter`. Commits are signed off (`git commit -s`).
- **Never delete a file outright. Move it to `_trash/`** (git-ignored) and say what went there.
- **Never write an assistant session link or id into the repo**, and **no attribution trailer**: no
  `Co-Authored-By`, no "Generated with" footer, in commits, PRs, files or text handed over to paste.
  This file already says the repo is worked on with AI assistance.
- **Never touch a live printer or a live Panda PWR without explicit per-action authorization.**
  Read-only diagnosis (on the V1 `GET /update_ele_data`; on the V2 `GET /device-info` and listening
  on `/ws` without writing; Moonraker reads) is fine. Anything that switches,
  arms a countdown or shuts something down is proposed, and the maintainer runs it. Never test the
  main output with a printer plugged into it.
- **Performance numbers come from the printer**, never from a development machine.
- **The gate must be green** before a change is considered done.

## When you are unsure

Ask one specific question and stop. Do not guess and implement. The architecture is the
maintainer's; your job is to implement it to the rules above.
