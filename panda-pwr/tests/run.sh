#!/bin/sh
# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# The plugin's tests, as CI runs them. Two callers: the b3-builder release Action runs
# `sh <plugin>/tests/run.sh` from the repository root after packing, and a non-zero exit stops the
# release; .github/workflows/tests.yml runs it on every pull request and push. On a development
# machine run scripts/check.sh instead, which runs these tests plus the linting and the guards.
#
# POSIX sh: the runner's sh is dash. It builds a throwaway virtualenv rather than reusing the gate's
# shared tool venv, and it refuses any Python but 3.11, the version the printer runs.
set -eu

# Importing the plugin would write __pycache__ beside its source, inside the tree the packer ships,
# and the daemon refuses a package holding a member the manifest does not list.
export PYTHONDONTWRITEBYTECODE=1

tests_dir="$(cd "$(dirname "$0")" && pwd)"
plugin_dir="$(dirname "$tests_dir")"

interpreter=""
for candidate in python3.11 python3 python; do
    command -v "$candidate" > /dev/null 2>&1 || continue
    "$candidate" --version 2>&1 | grep -q "^Python 3\.11\." || continue
    interpreter="$candidate"
    break
done

if [ -z "$interpreter" ] && command -v uv > /dev/null 2>&1; then
    uv python install 3.11 > /dev/null 2>&1 || true
    interpreter="$(uv python find 3.11 2> /dev/null || true)"
fi

if [ -z "$interpreter" ]; then
    echo "no Python 3.11 on PATH, which is the version the printer runs; refusing to test on" \
         "another interpreter" >&2
    exit 2
fi

workdir="$(mktemp -d)"
trap 'rm -rf "$workdir"' EXIT

"$interpreter" -m venv "$workdir/venv"
"$workdir/venv/bin/pip" install --quiet --upgrade pip
"$workdir/venv/bin/pip" install --quiet "pytest>=8.0" "pytest-timeout>=2.3"

cd "$plugin_dir"
"$workdir/venv/bin/pytest" --rootdir . -q -p no:cacheprovider --timeout 60 --timeout-method thread tests
