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
| git 2.23 or newer | cloning with the submodule |
| Python 3.11 | the printer's runtime; the gate and `tests/run.sh` refuse other versions (or install `uv`, which provisions 3.11) |
| Node 20 or newer | the shared detectors and the builder |
| shellcheck | the gate lints the shell scripts |

The plugin has **no runtime dependencies**: standard library only, nothing to `pip install`, no
wheels to bake. Keep it that way unless a dependency earns a venv on the printer.

## 2. Clone with the submodule

```sh
git clone --recurse-submodules git@github.com:Bespok3d/panda-pwr.git
```

Already cloned, or the gate says `gate-lib.sh` is missing:

```sh
git submodule sync --recursive && git submodule update --init --recursive
```

## 3. Branch, change, gate

Work happens on a branch, merged by pull request. Keep `panda-pwr/doc/README.md`,
`panda-pwr/doc/CHANGELOG.md` and `DESIGN.md` current in the same change, and add a regression test.

```sh
bash scripts/check.sh
```

It runs ruff, mypy and pytest over the plugin's Python, then the shared detectors (release trigger,
manifest origin, workflow pinning, the em-dash guard, shellcheck). Fix the cause of a failure; a
detector genuinely wrong about one line gets a justified `# gate-allow <metric>: <reason>`, never a
mute. Check that shellcheck actually ran: where it is missing the summary still says all passed.

CI runs `panda-pwr/tests/run.sh` (the tests alone) on every pull request and push as the `tests`
check. That is not the whole gate: run `scripts/check.sh` yourself.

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

Not yet. The repo is private while the plugin is young, and a release needs it public: the app
downloads `.b3` files from release assets, and on GitHub's free plan the org's signing secrets do not
reach a private repo. When it goes public: add `.github/workflows/release.yml` (tag trigger only,
actions pinned to commit SHAs) and `scripts/tag_version_guard.sh`, check that the org secrets
`REGISTRY_SIGNING_KEY` and `MAIN_INDEX_TOKEN` include this repo, protect `plugin-*` tags with a
ruleset, then release by pushing one tag, `plugin-panda-pwr-v<version>`, at a time.

## Signing off your work

Every commit carries a `Signed-off-by` line under the Developer Certificate of Origin
(<https://developercertificate.org/>):

```sh
git commit -s -m "your message"
```

## Licence

GNU Affero General Public License, version 3 or later ([LICENSE](LICENSE)). By contributing you
agree that your contribution is licensed under those terms. You keep the copyright in what you write.
