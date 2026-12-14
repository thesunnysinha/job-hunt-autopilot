#!/usr/bin/env bash
# Every check a change must pass, in one command. Run it before asking for review; CI runs the same steps.
# Needs: pip install -r requirements.txt, Node 22, and the claude CLI for the plugin check (skipped if missing).
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n== %s\n' "$1"; }

step "ruff (lint)"
python3 -m ruff check .
step "validate.py (structure, personal data, version)"
python3 scripts/validate.py
step "pytest"
python3 -m pytest -q tests
step "JavaScript syntax"
for f in workflows/*.js codex-site/*.js codex-site/*.mjs; do node --check "$f"; done
step "Codex site build"
node codex-site/build.mjs >/dev/null
step "Codex site worker tests"
node --experimental-sqlite --test codex-site/worker.test.mjs >/dev/null
step "Plugin manifest (strict)"
if command -v claude >/dev/null 2>&1; then
  claude plugin validate --strict .
else
  echo "skipped: the claude CLI is not installed (CI runs it)"
fi
printf '\nAll checks passed.\n'
