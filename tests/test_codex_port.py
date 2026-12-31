import json
import subprocess
import sys
from pathlib import Path

import pytest

from codex_guard import reason_for


ROOT = (Path(__file__).resolve().parents[1] / "plugin")


def test_codex_manifest_and_hooks_are_separate():
    claude = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))
    codex = json.loads((ROOT / ".codex-plugin/plugin.json").read_text(encoding="utf-8"))
    assert claude["name"] == codex["name"]
    assert codex["hooks"] != "./hooks/hooks.json"
    hook = json.loads((ROOT / codex["hooks"]).read_text(encoding="utf-8"))
    assert "${PLUGIN_ROOT}" in hook["hooks"]["PreToolUse"][0]["hooks"][0]["command"]


@pytest.mark.parametrize("project", [ROOT, ROOT.parent], ids=["plugin folder", "checkout root"])
def test_codex_hook_denies_a_password_field_in_this_project(project):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/codex_guard.py")],
        input=json.dumps({
            "cwd": str(project),
            "tool_name": "mcp__playwright__browser_fill_form",
            "tool_input": {"fields": [{"name": "Password", "value": "fixture"}]},
        }),
        text=True, check=True, capture_output=True,
    )
    assert json.loads(result.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_codex_gmail_forwards_only_exact_reply_to_site_for_approval(monkeypatch):
    calls = []

    class FakeSite:
        def call(self, method, path, payload):
            calls.append((method, path, payload))
            return {"id": "thread"}

    monkeypatch.setattr("codex_guard.Site", FakeSite)
    message = {
        "reply_message_id": "original", "to": "original-sender",
        "subject": "Re: Interview",
        "payload": {"mime_type": "text/plain", "body": {"content": "Thank you."}},
    }
    name = "mcp__codex_apps__gmail_send_email"
    assert reason_for(name, message) is None
    assert calls == [("POST", "/api/replies/consume", {
        "messageId": "original", "to": "original-sender",
        "subject": "Re: Interview", "body": "Thank you.",
    })]
    assert reason_for(name, {**message, "bcc": "other-recipient"})
    assert reason_for(name, {**message, "reply_message_id": None})
    assert reason_for("mcp__codex_apps__gmail_send_draft", {"draft_id": "one"})
    assert reason_for("mcp__codex_apps__gmail_forward_emails", {"message_ids": ["one"]})
    assert len(calls) == 1


def test_codex_submission_claim_is_stable_across_boards_and_runs():
    from jobhunt_site import claim_submission

    class FakeSite:
        def call(self, method, path, payload, headers):
            assert method == "PUT"
            assert payload["state"] == "submit_pending"
            assert headers == {"If-None-Match": "*"}
            return path

    first = {"company": " Example Co ", "role": "Senior  Engineer",
             "url": "https://example.test/jobs/one", "runId": "one"}
    second = {"company": "example co", "role": "senior engineer",
              "url": "https://example.test/jobs/two", "runId": "two"}
    assert claim_submission(FakeSite(), first) == claim_submission(FakeSite(), second)


@pytest.mark.parametrize("command", [["create", "applications", "a1"], ["update", "applications", "a1", "r1"],
                                     ["patch", "applications", "a1", "r1"]])
def test_codex_site_writes_share_the_blocked_record_rule(command, monkeypatch, capsys):
    import io

    import jobhunt_site

    calls = []

    class FakeSite:
        def call(self, *args):
            calls.append(args)
            return {}

    monkeypatch.setattr(jobhunt_site, "Site", FakeSite)
    monkeypatch.setattr(sys, "argv", ["jobhunt_site.py", *command])
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"status": "blocked"})))
    assert jobhunt_site.main() == 1
    assert "nextStep" in capsys.readouterr().err and not calls
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"screenshotId": "s1"})))
    assert jobhunt_site.main() == 0 and calls
