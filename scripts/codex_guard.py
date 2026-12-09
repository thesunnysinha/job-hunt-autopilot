"""Adapt Codex MCP calls to the existing job hunt guard."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from guardlib import check_tool


def configure_ledger() -> None:
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".codex")
    os.environ.setdefault("JOBHUNT_LEDGER_DIR", str(local / "job-hunt-autopilot" / "ledger"))


def reason_for(name: str, arguments: dict) -> str | None:
    for prefix in ("mcp__codex_apps__gmail_", "mcp__gmail__"):
        if name.startswith(prefix):
            action = name.removeprefix(prefix)
            if action.startswith("forward") or action == "send_draft":
                return "Use the approved plain-text reply workflow."
            if action == "send_email":
                payload = arguments.get("payload") or {}
                body = (payload.get("body") or {}).get("content")
                if (payload.get("mime_type") != "text/plain" or not isinstance(body, str)
                        or payload.get("parts") or arguments.get("attachment_files")
                        or arguments.get("cc") or arguments.get("bcc") or not arguments.get("reply_message_id")):
                    return "Only a plain-text reply to the original message can pass the job hunt reply gate."
                return check_tool("Gmail__reply", {"body": body})
    return check_tool(name, arguments)


def in_job_hunt_project(cwd: str) -> bool:
    marker = Path(cwd) / ".codex-plugin" / "plugin.json"
    try:
        return json.loads(marker.read_text(encoding="utf-8")).get("name") == "job-hunt-autopilot"
    except (OSError, ValueError, AttributeError):
        return False


def main() -> None:
    try:
        event = json.load(sys.stdin)
        if not in_job_hunt_project(event.get("cwd", "")):
            return
        configure_ledger()
        reason = reason_for(event["tool_name"], event.get("tool_input") or {})
    except (AttributeError, KeyError, TypeError, ValueError):
        reason = "The job hunt guard could not validate this tool invocation."
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}))


if __name__ == "__main__":
    main()
