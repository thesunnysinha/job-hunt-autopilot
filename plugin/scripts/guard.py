#!/usr/bin/env python3
"""PreToolUse hook: deterministic guardrails. Reads the hook JSON on stdin, prints a deny decision or nothing."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    event = json.load(sys.stdin)
except Exception:
    sys.exit(0)  # never break a session because the hook input could not be parsed
try:
    import guardscope
    reason = guardscope.decide(event)
except Exception:
    try:  # the scope could not be worked out, so every rule applies
        import guardlib
        reason = guardlib.check_tool(str(event.get("tool_name", "")), event.get("tool_input") or {}) \
            if str(event.get("tool_name", "")).startswith("mcp__") else None
    except Exception:
        sys.exit(0)
if reason:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": "job-hunt-autopilot guard: " + reason}}))
sys.exit(0)
