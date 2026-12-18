#!/usr/bin/env python3
"""PreToolUse hook: deterministic guardrails. Reads the hook JSON on stdin, prints a deny decision or nothing."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import guardscope
    event = json.load(sys.stdin)
    reason = guardscope.decide(event)
except Exception:
    sys.exit(0)  # never break a session because the guard itself failed to parse
if reason:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": "job-hunt-autopilot guard: " + reason}}))
sys.exit(0)
