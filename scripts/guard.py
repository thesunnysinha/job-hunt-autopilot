#!/usr/bin/env python3
"""Hook for PreToolUse and UserPromptSubmit: deterministic guardrails. Reads the hook JSON on stdin,
prints a deny decision or nothing. The mail and panel rules apply in job hunt sessions only, and the
guard applies every rule whenever it cannot tell (see guardlib)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import guardlib
    event = json.load(sys.stdin)
    session = str(event.get("session_id") or "")
    name = str(event.get("tool_name", ""))
    tool_input = event.get("tool_input") or {}
except Exception:
    sys.exit(0)  # never break a session because the hook input could not be parsed
try:
    slugs = guardlib.panel_slugs(event.get("cwd"))
    hunt = guardlib.starts_hunt(name, tool_input, slugs, str(event.get("prompt") or ""), str(event.get("agent_type") or ""))
    marked = guardlib.mark_session(session) if hunt else True
    if hunt and guardlib.DB_ANY.search(name) and guardlib.PANEL_PATH.search(json.dumps(tool_input, ensure_ascii=False)):
        guardlib.learn_panel(guardlib._slug_of(tool_input))
    guard_all = hunt or not marked or guardlib.guarded(name, tool_input, session, slugs)
except Exception:
    guard_all = True  # the scope could not be worked out: apply every rule
reason = None
if name:
    try:
        reason = guardlib.check_tool(name, tool_input) if guard_all else None  # out of scope only for mail and panel tools
    except Exception:
        reason = None
if reason:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": "job-hunt-autopilot guard: " + reason}}))
sys.exit(0)
