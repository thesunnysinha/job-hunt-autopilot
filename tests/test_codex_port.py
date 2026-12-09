import json
import subprocess
import sys
from pathlib import Path

from codex_guard import configure_ledger, reason_for
from guardlib import ledger_allow


ROOT = Path(__file__).resolve().parents[1]


def test_codex_manifest_and_hooks_are_separate():
    claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    codex = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    assert claude["name"] == codex["name"]
    assert codex["hooks"] != "./hooks/hooks.json"
    hook = json.loads((ROOT / codex["hooks"]).read_text(encoding="utf-8"))
    assert "${PLUGIN_ROOT}" in hook["hooks"]["PreToolUse"][0]["hooks"][0]["command"]


def test_codex_hook_denies_a_password_field_in_this_project():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/codex_guard.py")],
        input=json.dumps({
            "cwd": str(ROOT),
            "tool_name": "mcp__playwright__browser_fill_form",
            "tool_input": {"fields": [{"name": "Password", "value": "fixture"}]},
        }),
        text=True, check=True, capture_output=True,
    )
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_codex_mail_requires_and_consumes_exact_approval(monkeypatch, tmp_path):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path))
    configure_ledger()
    message = {
        "reply_message_id": "original", "to": "recruiter",
        "payload": {"mime_type": "text/plain", "body": {"content": "Thank you."}},
    }
    name = "mcp__codex_apps__gmail_send_email"
    assert reason_for(name, message)
    ledger_allow("Thank you.")
    assert reason_for(name, message) is None
    assert reason_for(name, message)
    assert reason_for("mcp__codex_apps__gmail_send_draft", {"draft_id": "one"})
    assert reason_for("mcp__codex_apps__gmail_forward_emails", {"message_ids": ["one"]})
