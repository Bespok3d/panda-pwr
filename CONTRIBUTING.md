# Contributing

Thanks for working on a Bespok3d plugin. This repo publishes `panda-pwr`, a plugin for BIQU's Panda
PWR smart power controller, as a signed `.b3` package that the Bespok3d desktop app installs onto a
printer through the on-printer daemon.

## Before you write code

Read [CLAUDE.md](CLAUDE.md), the contract for changes here, and [DESIGN.md](DESIGN.md), the plan.
Two things above all: a plugin declares WHAT the printer should end up with and never runs a script
on it, and **this plugin never cuts the power to a running printer** (the Panda PWR feeds the
printer's own computer). If you use an AI assistant, point it at `CLAUDE.md`.

The platform documentation lives with the build tool:
[Bespok3d/b3-builder/doc](https://github.com/Bespok3d/b3-builder/blob/main/doc/README.md).

## 1. Tools

| Tool | Why |
| --- | --- |
| git 2.23 or newer | `git switch` |
| Python 3.11 | the printer's runtime; the gate and `tests/run.sh` refuse other versions (or install `uv`, which provisions 3.11) |
| Node 20.11 or newer | the shared gate helpers (from npm) and the builder |
| shellcheck | the gate lints the shell scripts |

The plugin has **no runtime dependencies**: standard library only, nothing to `pip install`, no
wheels to bake. Keep it that way unless a dependency earns a venv on the printer.

## 2. Clone and install the gate helpers

```sh
git clone git@github.com:Bespok3d/panda-pwr.git
cd panda-pwr
npm ci
```

The gate's shared helpers come from the public npm package `@bespok3d/tooling`, pinned in
`package.json`. Seeing `The shared gate helpers are missing`? Run `npm ci` once from the repo
root; run it again when a pull moves the pin in `package.json`.

## 3. Branch, change, gate

Work happens on a branch off `dev`, merged into `dev` by pull request. `dev` is where changes
gather and are tried on printers; `main` holds what is released, and takes `dev` by pull request
when a version is ready (Mauricio, 2026-12-02). Keep `panda-pwr/doc/README.md`,
`panda-pwr/doc/CHANGELOG.md` and `DESIGN.md` current in the same change, and add a regression test.

```sh
bash scripts/check.sh
```

It runs ruff, mypy and pytest over the plugin's Python, then the shared detectors (release trigger,
manifest origin, workflow pinning, the em-dash guard, shellcheck). Fix the cause of a failure; a
detector genuinely wrong about one line gets a justified `# gate-allow <metric>: <reason>`, never a
mute. Check that shellcheck actually ran: where it is missing the summary still says all passed.

CI runs the same gate on every pull request and on pushes to `dev` and `main` (`pr-gate.yml`), and
builds the package for every pull request without publishing it (`pr-build.yml`): the pull request
gets a comment with the link, and the `.b3` can be dragged onto the Bespok3d app to try it.

## 4. Run the service without a printer

```sh
PYTHONDONTWRITEBYTECODE=1 python3.11 panda-pwr/files/bin/panda-pwr.py --port 8098
```

Then open `http://127.0.0.1:8098/` and `http://127.0.0.1:8098/health`. `PYTHONDONTWRITEBYTECODE=1`
keeps `__pycache__` out of `panda-pwr/files/`, which would otherwise be packed and refused.

Since 0.0.2 the service reads a Panda PWR over the LAN, at the address in a settings file shaped
like the daemon's `user_vars.json`:

```sh
echo '{"PANDA_PWR_HOST": "192.0.2.10"}' > /tmp/panda-pwr-settings.json
```

```sh
PYTHONDONTWRITEBYTECODE=1 python3.11 panda-pwr/files/bin/panda-pwr.py --port 8098 --settings /tmp/panda-pwr-settings.json
```

It only reads, so pointing it at a real Panda PWR is safe. The tests use the pretend devices in
`tests/` (`pretend_pwr.py`, `fake_devices.py`), never a real one. **Never test switching with a
printer plugged into the Panda PWR.**

## 5. Build and install locally

Install the builder into its own prefix (`npx` can pick a stale cached copy; a plain `npm install`
here would install into the nearest `package.json` above this repo):

```sh
npm install --prefix ~/.b3-builder github:Bespok3d/b3-builder
```

```sh
~/.b3-builder/node_modules/.bin/b3-builder build --source ./panda-pwr --out dist --atom-repo Bespok3d/panda-pwr
```

Look inside before installing; nothing may be in the archive that `files[]` does not list:

```sh
unzip -l dist/panda-pwr-<version>.b3
```

Drag the `.b3` onto the Bespok3d app window to install it on a printer. It shows as coming from an
unknown publisher, which is correct for a local build. Bump the patch version for every build you
put on a printer.

## 6. Release

A release is published by pushing one tag, `plugin-panda-pwr-v<version>`, at a time, from `main`,
after `dev` with the version bump and its changelog entry is merged into `main`.
`.github/workflows/release.yml` (the org's release shape, copied from Bespok3d/panda-breath) builds,
tests, signs and releases the package, then registers it in the org's main index.
`scripts/tag_version_guard.sh` refuses a tag whose version the manifest does not declare.

A tag push publishes live. A draft or a prerelease is only for a version ending in `-pre` (for
example `0.2.0-pre`), started by hand from the Actions tab with the tag, the plugin's name and the
exact commit; b3-builder refuses a live release of a `-pre` version and a draft of any other.

The release needs the repo public (the app downloads `.b3` files from release assets, and on
GitHub's free plan the org's secrets do not reach a private repo), the secrets
`REGISTRY_SIGNING_KEY` and `MAIN_INDEX_TOKEN` available to this repo, and the `plugin-*` tags
protected by a ruleset.

## Signing off your work

Every commit carries a `Signed-off-by` line under the Developer Certificate of Origin
(<https://developercertificate.org/>):

```sh
git commit -s -m "your message"
```

## Licence

GNU Affero General Public License, version 3 or later ([LICENSE](LICENSE)). By contributing you
agree that your contribution is licensed under those terms. You keep the copyright in what you write.
