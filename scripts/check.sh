#!/usr/bin/env bash
# Every check a change must pass, in one command. Run it before asking for review; CI runs the same steps.
# Needs: pip install -r requirements.txt, Node 22, and the claude CLI for the plugin check (skipped if missing).
set -euo pipefail
cd "$(dirname "$0")/.."

skipped=0

step() { printf '\n== %s\n' "$1"; }

step "ruff (lint)"
python3 -m ruff check .
step "validate.py (structure, personal data, version)"
python3 scripts/validate.py
step "pytest"
python3 -m pytest -q tests
step "JavaScript syntax"
# plugin/workflows/*.js are workflow-runtime bodies (top-level return), not plain scripts; tests/test_hunt_workflow.py runs them.
git ls-files -z '*.js' '*.mjs' ':!plugin/workflows/' | xargs -0 -n1 node --check
step "Codex site build"
out=$(node plugin/codex-site/build.mjs 2>&1) || { echo "$out"; exit 1; }
step "Codex site worker tests"
out=$(node --experimental-sqlite --test --test-reporter=tap plugin/codex-site/worker.test.mjs 2>&1) || { echo "$out"; exit 1; }
grep -E "^# (pass|fail)" <<<"$out"
step "Plugin manifest (strict)"
if command -v claude >/dev/null 2>&1; then
  claude plugin validate --strict . && claude plugin validate --strict plugin
else
  echo "skipped: the claude CLI is not installed (CI runs it)"
  skipped=1
fi
if [[ $skipped == 1 ]]; then
  printf '\nAll checks that ran passed; the plugin manifest check was skipped.\n'
else
  printf '\nAll checks passed.\n'
fi
