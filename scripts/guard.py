#!/usr/bin/env python3
"""Hook for PreToolUse and UserPromptSubmit: deterministic guardrails. Reads the hook JSON on stdin,
prints a deny decision or nothing. The mail and panel rules apply in job hunt sessions only (see guardlib)."""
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
    slug = guardlib.panel_slug(event.get("cwd"))
    plugin_agent = str(event.get("agent_type") or "").startswith(guardlib.PLUGIN + ":")
    if plugin_agent or guardlib.starts_hunt(name, tool_input, slug, str(event.get("prompt") or "")):
        guardlib.mark_session(session)
    reason = None
    if name and guardlib.guarded(name, tool_input, session, slug):
        reason = guardlib.check_tool(name, tool_input)
except Exception:
    sys.exit(0)  # never break a session because the guard itself failed to parse
if reason:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": "job-hunt-autopilot guard: " + reason}}))
sys.exit(0)
