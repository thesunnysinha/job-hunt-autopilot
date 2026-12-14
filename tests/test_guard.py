import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
sys.path.insert(0, str(ROOT / "scripts"))
import guardlib  # noqa: E402


@pytest.fixture(autouse=True)
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path))


def test_send_needs_reply_gate_and_is_single_use():
    body = "Thanks, Tuesday works."
    tool = "mcp__Gmail__reply"
    assert guardlib.check_tool(tool, {"body": body})
    guardlib.ledger_allow(body)
    assert guardlib.check_tool(tool, {"thread": {"body": body}}) is None
    assert guardlib.check_tool(tool, {"body": body})  # consumed


def test_send_with_edited_text_is_denied():
    guardlib.ledger_allow("Approved text.")
    assert guardlib.check_tool("mcp__Gmail__send_message", {"body": "Approved text. Also 40 LPA."})


def test_forward_and_dashes_denied():
    assert guardlib.check_tool("mcp__Gmail__forward", {"body": "x"})
    guardlib.ledger_allow("a — b")
    assert guardlib.check_tool("mcp__Gmail__send_message", {"body": "a — b"})


def test_password_and_otp_typing_denied():
    assert guardlib.check_tool("mcp__x__form_input", {"label": "Password", "value": "hunter2"})
    assert guardlib.check_tool("mcp__x__javascript_tool", {"text": "document.querySelector('input[type=password]').value='x'"})
    assert guardlib.check_tool("mcp__x__form_input", {"ref": "e12", "value": "3.6"}) is None


def test_claude_cannot_self_approve_or_queue():
    w = "mcp__claude-artifacts__db_write"
    assert guardlib.check_tool(w, {"ops": [{"path": "inbox/t1", "data": {"draftStatus": "approved"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "queue/q1", "data": {"status": "pending"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "inbox/t1", "data": {"draftStatus": "sent"}}]}) is None


def test_memory_write_screened():
    w = "mcp__claude-artifacts__db_write"
    assert guardlib.check_tool(w, {"ops": [{"path": "memory/main", "data": {"text": "- 2026-12-09: login me@example.com"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "memory/main", "data": {"text": "- 2026-12-09: Naukri chatbot ends in 406"}}]}) is None


def test_hook_script_outputs_deny_json():
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "guard.py")], input=json.dumps(
        {"tool_name": "mcp__Gmail__forward", "tool_input": {}}), capture_output=True, text=True)
    out = json.loads(p.stdout)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "guard.py")], input="not json", capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout == ""


def test_memory_gate_rules():
    from jobhunt.gates.memory import MemoryInput, memory_gate

    ok = memory_gate(MemoryInput(entry="- 2026-12-09: LinkedIn Easy Apply summary field is required", current_size=100))
    assert ok.allow
    for bad in ["no date here", "- 2026-12-09: mail someone@example.com", "- 2026-12-09: call " + "7" + "0" * 9, "- 2026-12-09: a — b"]:
        assert not memory_gate(MemoryInput(entry=bad, current_size=0)).allow
    assert not memory_gate(MemoryInput(entry="- 2026-12-09: x", current_size=7999)).allow


def test_account_record_never_holds_secrets():
    w = "mcp__claude-artifacts__db_write"
    assert guardlib.check_tool(w, {"ops": [{"path": "accounts/contoso-com", "data": {"password": "x"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "accounts/contoso-com", "data": {"status": "created", "email": "a@example.com"}}]}) is None


def test_claude_cannot_write_user_reply_fields():
    w = "mcp__claude-artifacts__db_write"
    assert guardlib.check_tool(w, {"ops": [{"path": "applications/a1", "data": {"userAction": "done"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "applications/a1", "data": {"replyHandled": True, "handledNote": "verified"}}]}) is None


def test_send_with_attachment_needs_gate_that_allowed_a_file():
    body = "Hi, I've attached my resume."
    tool = "mcp__Gmail__send_message"
    guardlib.ledger_allow(body)
    assert guardlib.check_tool(tool, {"body": body, "attachments": [{"filename": "r.pdf"}]})  # no file allowed
    guardlib.ledger_allow(body, files=1)
    assert guardlib.check_tool(tool, {"body": body, "attachments": [{"filename": "r.pdf"}]}) is None
    guardlib.ledger_allow(body, files=1)
    assert guardlib.check_tool(tool, {"body": body, "attachments": [{"filename": "a.pdf"}, {"filename": "b.pdf"}]})


def test_old_ledger_entries_still_read(tmp_path):
    body = "Old style entry."
    (guardlib.ledger_dir()).mkdir(parents=True, exist_ok=True)
    (guardlib.ledger_dir() / guardlib.body_key(body)).write_text(str(int(__import__("time").time())))
    assert guardlib.check_tool("mcp__Gmail__reply", {"body": body}) is None
