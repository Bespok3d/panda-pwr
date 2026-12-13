#!/usr/bin/env bash
# SPDX-FileCopyrightText: Copyright (C) 2026 Mauker and the Bespok3d contributors
# SPDX-License-Identifier: AGPL-3.0-or-later
# This repo's gate. Exits non-zero on any failure. Run it from anywhere; it works from its own root
# and reaches into no sibling checkout.
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# The shared gate helpers come from the @bespok3d/tooling dev dependency pinned in package.json.
# This is the one line that knows where they are.
B3D_TOOLING="${B3D_TOOLING:-$(cd "$REPO_ROOT" && npx --no-install b3d-tooling-path 2> /dev/null)}"
if [ ! -f "$B3D_TOOLING/gate-lib.sh" ]; then
    echo "The shared gate helpers are missing: @bespok3d/tooling is not installed." >&2
    echo "Run this once from the repo root, then try again:" >&2
    echo "  npm ci" >&2
    echo "See CONTRIBUTING.md for the full environment setup." >&2
    exit 2
fi
# shellcheck source=/dev/null
. "$B3D_TOOLING/gate-lib.sh"

cd "$REPO_ROOT" || exit 1

PLUGIN_DIR="$REPO_ROOT/panda-pwr"
# The package lives under files/lib because that is where it lands on the printer.
export MYPYPATH="$PLUGIN_DIR/files/lib"
# Importing the plugin must not leave __pycache__ under files/, which would then be packed.
export PYTHONDONTWRITEBYTECODE=1

echo ""
echo "panda-pwr gate"

b3d_python_tools

# Scoped to the plugin, never the repo root: at the root these would walk node_modules.
run_check "ruff"   ruff_in_dir   "$PLUGIN_DIR" files tests
run_check "mypy"   mypy_in_dir   "$PLUGIN_DIR" files/lib/panda_pwr tests
run_check "pytest" pytest_in_dir "$PLUGIN_DIR" tests

release_trigger_check "$REPO_ROOT"
manifest_origin_check "$REPO_ROOT"
workflow_pinning_check "$REPO_ROOT"

# --suffix .conf for the nginx location file and .yml for the workflows; the guard's defaults stop
# at the formats most repos author. notes/ and _trash/ are absent on purpose: never committed.
em_dash_check \
    "$PLUGIN_DIR" \
    "$REPO_ROOT/scripts" \
    "$REPO_ROOT/README.md" \
    "$REPO_ROOT/CLAUDE.md" \
    "$REPO_ROOT/AGENTS.md" \
    "$REPO_ROOT/CONTRIBUTING.md" \
    "$REPO_ROOT/DESIGN.md" \
    "$REPO_ROOT/CHANGELOG_DEV.md" \
    "$REPO_ROOT/SECURITY.md" \
    "$REPO_ROOT/.github" \
    --suffix .conf \
    --suffix .yml

shellcheck_repo "$REPO_ROOT/scripts" "$PLUGIN_DIR"

gate_summary || exit 1
