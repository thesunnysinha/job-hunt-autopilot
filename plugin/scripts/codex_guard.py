"""Adapt Codex MCP calls to the existing job hunt guard."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from guardlib import check_tool
from jobhunt_site import Site, SiteError


def configure_ledger() -> None:
    local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".codex")
    os.environ.setdefault("JOBHUNT_LEDGER_DIR", str(local / "job-hunt-autopilot" / "ledger"))


def consume_reply_approval(arguments: dict) -> str | None:
    payload = arguments.get("payload") or {}
    body = payload.get("body") or {}
    if (
        payload.get("mime_type") != "text/plain"
        or set(payload) - {"mime_type", "body", "charset"}
        or set(body) != {"content"}
        or not isinstance(body.get("content"), str)
        or not arguments.get("reply_message_id")
        or any(arguments.get(field) for field in (
            "cc", "bcc", "attachment_files", "reply_to", "from_address", "classification_label_values",
        ))
    ):
        return "Only one approved plain-text reply to the original Gmail message can be sent."
    try:
        Site().call("POST", "/api/replies/consume", {
            "messageId": arguments["reply_message_id"],
            "to": arguments.get("to"),
            "subject": arguments.get("subject"),
            "body": body["content"],
        })
    except (OSError, ValueError, RuntimeError, SiteError):
        return "The private Site could not verify and consume this exact Gmail approval."
    return None


def reason_for(name: str, arguments: dict) -> str | None:
    for prefix in ("mcp__codex_apps__gmail_", "mcp__gmail__"):
        if name.startswith(prefix):
            action = name.removeprefix(prefix)
            if action == "send_email":
                return consume_reply_approval(arguments)
            if action.startswith(("send", "forward", "reply")):
                return "Use the Gmail reply action with a Site-approved recipient and message."
    return check_tool(name, arguments)


def in_job_hunt_project(cwd: str) -> bool:
    # The plugin folder is the project; a checkout opened at its root counts too, so the guard stays on.
    for folder in (Path(cwd), Path(cwd) / "plugin"):
        try:
            data = json.loads((folder / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
            if data.get("name") == "job-hunt-autopilot":
                return True
        except (OSError, ValueError, AttributeError):
            continue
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
