#!/usr/bin/env bash
# SessionStart hook: installs pydantic into the plugin data folder when it is missing.
# Repeatable and quiet. Never fails the session: the skills fall back to written rules.
set -u
PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || exit 0
"$PY" -c "import pydantic" 2>/dev/null && exit 0
DATA="${CLAUDE_PLUGIN_DATA:-}"
[ -n "$DATA" ] || exit 0
SITE="$DATA/site"
"$PY" -c "import sys; sys.path.insert(0, '$SITE'); import pydantic" 2>/dev/null && exit 0
mkdir -p "$SITE"
"$PY" -m pip install --quiet --disable-pip-version-check --target "$SITE" -r "${CLAUDE_PLUGIN_ROOT}/requirements-runtime.txt" >/dev/null 2>&1 || true
exit 0
