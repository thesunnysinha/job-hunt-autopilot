#!/usr/bin/env bash
# Every check a change must pass, in one command. Run it before asking for review; CI runs the same steps.
# Needs: pip install -r requirements.txt, Node 22, and the claude CLI for the plugin check (skipped if missing).
set -euo pipefail
cd "$(dirname "$0")/.."

# --clean-tree (used by the pre-push hook): refuse when files are uncommitted, since the checks read the working tree.
if [[ "${1:-}" == "--clean-tree" && -n "$(git status --porcelain)" ]]; then
  echo "Uncommitted changes: commit or stash them first, so the checks test what you push." >&2
  exit 1
fi
skipped=0

step() { printf '\n== %s\n' "$1"; }

step "ruff (lint)"
python3 -m ruff check .
step "validate.py (structure, personal data, version)"
python3 scripts/validate.py
step "pytest"
python3 -m pytest -q tests
step "JavaScript syntax"
git ls-files -z '*.js' '*.mjs' | xargs -0 -n1 node --check
step "Codex site build"
out=$(node codex-site/build.mjs 2>&1) || { echo "$out"; exit 1; }
step "Codex site worker tests"
out=$(node --experimental-sqlite --test codex-site/worker.test.mjs 2>&1) || { echo "$out"; exit 1; }
grep -E "^# (pass|fail)" <<<"$out"
step "Plugin manifest (strict)"
if command -v claude >/dev/null 2>&1; then
  claude plugin validate --strict .
else
  echo "skipped: the claude CLI is not installed (CI runs it)"
  skipped=1
fi
if [[ $skipped == 1 ]]; then
  printf '\nAll checks that ran passed; the plugin manifest check was skipped.\n'
else
  printf '\nAll checks passed.\n'
fi
