import json
import re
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



CHROME = "mcp__claude-in-chrome__"
CARD = "4111 1111 1111 1111"  # a published test card number


def test_chrome_computer_typing_is_screened():
    # Claude in Chrome types with its computer tool (action "type" or "key"), which the guard screens too.
    for name in (CHROME + "computer", "mcp__Claude_in_Chrome__computer"):
        assert guardlib.check_tool(name, {"action": "type", "text": "my password is hunter2", "tabId": 1})
    assert guardlib.check_tool(CHROME + "computer", {"action": "type", "text": "OTP 482913", "tabId": 1})
    assert guardlib.check_tool(CHROME + "computer", {"action": "type", "text": CARD, "tabId": 1})
    assert guardlib.check_tool(CHROME + "computer", {"action": "key", "text": " ".join(CARD.replace(" ", "")), "tabId": 1})
    assert guardlib.check_tool(CHROME + "computer", {"action": "type", "text": "482913", "tabId": 1,
                                                     "action_summary": "Types the verification code"})
    assert guardlib.check_tool(CHROME + "computer", {"action": "type", "text": "Springfield", "tabId": 1}) is None


def test_chrome_clicks_and_reads_are_not_screened():
    click = {"action": "left_click", "ref": "ref_3", "tabId": 1, "action_summary": "Opens the Forgot password link"}
    assert guardlib.check_tool(CHROME + "computer", click) is None
    assert guardlib.check_tool(CHROME + "computer", {"action": "key", "text": "Tab Return", "tabId": 1}) is None
    batch = {"actions": [
        {"name": "navigate", "input": {"url": "https://example.com/reset-password", "tabId": 1}},
        {"name": "find", "input": {"query": "password field", "tabId": 1}},
        {"name": "computer", "input": click},
    ]}
    assert guardlib.check_tool(CHROME + "browser_batch", batch) is None


def test_chrome_batch_typing_is_screened():
    batch = {"actions": [
        {"name": "computer", "input": {"action": "left_click", "ref": "ref_4", "tabId": 1}},
        {"name": "computer", "input": {"action": "type", "text": "verification code 1234", "tabId": 1}},
    ]}
    assert guardlib.check_tool(CHROME + "browser_batch", batch)
    fill = {"actions": [{"name": "form_input", "input": {"ref": "ref_9", "value": "x", "tabId": 1,
                                                          "action_summary": "Fills the password box"}}]}
    assert guardlib.check_tool(CHROME + "browser_batch", fill)
    ok = {"actions": [{"name": "computer", "input": {"action": "type", "text": "7 years", "tabId": 1}}]}
    assert guardlib.check_tool(CHROME + "browser_batch", ok) is None


def test_card_number_refused_in_any_typing_tool():
    assert guardlib.check_tool("mcp__x__form_input", {"ref": "e3", "value": CARD.replace(" ", "")})
    assert guardlib.check_tool("mcp__x__form_input", {"ref": "e3", "value": "Order 1234567890123"}) is None


def test_typing_check_runs_outside_job_hunt_work():
    # Typing rules hold even when mail and panel rules are scoped off.
    assert guardlib.check_tool(CHROME + "computer", {"action": "type", "text": "card number 4111"},
                               mail_rules=False, panel_rules=False)


def test_hook_script_denies_chrome_computer_secret():
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "guard.py")], input=json.dumps(
        {"tool_name": CHROME + "computer", "tool_input": {"action": "type", "text": "passcode 0000"}}),
        capture_output=True, text=True)
    assert json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_card_number_shapes():
    for text in ("4111 1111 1111 1111 123", "4242424242424242 123", "4111 1111 1111 1111 12 27",
                 "3782 822463 10005 1234", "4111  1111  1111  1111", "4111.1111.1111.1111", "4111\u00a01111\u00a01111\u00a01111"):
        assert guardlib._has_card(text), text
    for text in ("1734512345678", "Order 1234567890123", "1234509876 2019", "3.6"):
        assert not guardlib._has_card(text), text


def test_numeric_card_value_refused():
    assert guardlib.check_tool(CHROME + "form_input", {"ref": "ref_9", "value": 4111111111111111, "tabId": 1})
    assert guardlib.check_tool(CHROME + "form_input", {"ref": "ref_9", "value": 7, "tabId": 1}) is None


def test_chrome_batch_fails_closed_and_joins_pieces():
    as_text = json.dumps([{"name": "computer", "input": {"action": "type", "text": "verification code 1234"}}])
    assert guardlib.check_tool(CHROME + "browser_batch", {"actions": as_text})
    assert guardlib.check_tool(CHROME + "browser_batch", {"actions": 5, "note": "password"})
    pieces = {"actions": [{"name": "computer", "input": {"action": "type", "text": g, "tabId": 1,
                                                          "action_summary": "Types into the next box"}}
                          for g in CARD.split()]}
    assert guardlib.check_tool(CHROME + "browser_batch", pieces)
    assert guardlib.check_tool(CHROME + "fill", {"value": "my password"})


def test_approved_text_cannot_be_rewritten_by_claude():
    w = "mcp__claude-artifacts__db_write"
    for path in ("inbox/t1", "referral_asks/r1", "outreach/o1"):
        for field in ("approvedBody", "approvedAt", "approvedKind", "approvedTo"):
            op = {"ops": [{"op": "merge", "path": path, "data": {"draft": "new text", field: "new text"}}]}
            assert guardlib.check_tool(w, op), (path, field)
    sr = "mcp__claude-artifacts__db_str_replace"
    for field, old, new in (("approvedBody", "Thanks", "Other"), ("draftStatus", "un", ""), ("userAction", "a", "b")):
        assert guardlib.check_tool(sr, {"path": "inbox/t1", "field": field, "old_str": old, "new_str": new}), field
    assert guardlib.check_tool(sr, {"path": "recipes/r1", "field": "password", "old_str": "x", "new_str": "y"})
    assert guardlib.check_tool(sr, {"path": "memory/main", "field": "text", "old_str": "a", "new_str": "b"})
    assert guardlib.check_tool(sr, {"path": "inbox/t1", "field": "draft", "old_str": "Tuesday", "new_str": "Wednesday"}) is None
    assert guardlib.check_tool(w, {"ops": [{"op": "merge", "path": "inbox/t1",
                                            "data": {"draft": "new text", "draftStatus": "proposed"}}]}) is None


DBW = "mcp__claude-artifacts__db_write"
BLOCKED = {"status": "blocked", "blockedKind": "form", "reason": "the form needs a box only you may tick",
           "nextStep": "you tick the box on the page"}


def _app(data, op="merge"):
    return guardlib.check_tool(DBW, {"ops": [{"op": op, "path": "applications/a1", "data": data}]})


@pytest.mark.parametrize("op", ["set", "merge", "update"])
@pytest.mark.parametrize("status", ["blocked", "failed"])
def test_blocked_application_write_must_be_complete(op, status):
    assert _app({**BLOCKED, "status": status}, op) is None
    for key in ("blockedKind", "reason", "nextStep"):
        for value in (None, "", "  ", {"__delete__": True}):
            data = {**BLOCKED, "status": status, key: value}
            assert key in _app(data, op), (key, value)
        assert key in _app({k: v for k, v in {**BLOCKED, "status": status}.items() if k != key}, op)


@pytest.mark.parametrize("kind", ["needs_answer", "answers", "Answer"])
def test_unknown_blocker_kind_is_refused_and_the_message_names_the_right_ones(kind):
    reason = _app({**BLOCKED, "blockedKind": kind})
    assert "blockedKind" in reason and "'answer'" in reason and "waitingOn" in reason and "applications/a1" in reason


def test_time_budget_is_a_kind():
    assert _app({**BLOCKED, "status": "failed", "blockedKind": "time_budget"}) is None


def test_writes_that_leave_status_alone_or_are_not_blocked_are_allowed():
    assert _app({"screenshotId": "s1"}) is None
    assert _app({"reason": "answer saved, retry"}) is None
    assert _app({"blockedKind": "needs_answer"}) is None
    assert _app({"status": "applied"}, "set") is None
    assert _app({"status": "skipped", "reason": "x"}) is None
    assert _app({"status": "expired"}) is None
    assert guardlib.check_tool(DBW, {"ops": [{"op": "delete", "path": "applications/a1"}]}) is None
    assert guardlib.check_tool(DBW, {"ops": [{"op": "merge", "path": "queue/q1", "data": {"status": "blocked"}}]}) is None


def test_every_shape_of_an_application_write_is_checked():
    bad = {"status": "blocked"}
    good = {"op": "set", "path": "applications/a1", "data": BLOCKED}
    batch = guardlib.check_tool(DBW, {"ops": [good, {"op": "merge", "path": "applications/a2", "data": bad},
                                             {"op": "set", "path": "/applications/a3", "data": bad}]})
    assert "applications/a2" in batch and "applications/a3" in batch and "applications/a1" not in batch
    assert guardlib.check_tool(DBW, {"path": "applications/a1", "data": bad})
    assert guardlib.check_tool(DBW, {"ops": json.dumps([{"op": "merge", "path": "applications/a1", "data": bad}])})
    assert guardlib.check_tool(DBW, {"ops": [{"op": "merge", "path": "applications/a1", "data": json.dumps(bad)}]})
    assert guardlib.check_tool(DBW, {"ops": '[{"path": "applications/a1", broken'})
    assert guardlib.check_tool("mcp__claude-artifacts__db_write_files", {"files": [{"path": "applications/a1", "file_path": "x.json"}]})


def test_partial_edit_cannot_spoil_a_blocked_record():
    tool = "mcp__claude-artifacts__db_str_replace"
    edit = lambda field, new, path="applications/a1": guardlib.check_tool(  # noqa: E731
        tool, {"path": path, "field": field, "old_str": "answer", "new_str": new})
    assert edit("blockedKind", "needs_answer")
    assert edit("nextStep", "") and edit("reason", " ")
    assert edit("nextStep", "you answer it in the panel") is None
    assert edit("blockedKind", "x", "leads/l1") is None


def test_the_reason_record_answers_tells_to_merge_passes_the_guard_and_the_run_check():
    skill = (Path(__file__).resolve().parents[1] / "plugin" / "skills" / "record-answers" / "SKILL.md").read_text()
    step = next(line for line in skill.splitlines() if line.startswith("5. Jobs waiting on that answer"))
    reason = re.search(r'"([^"]+)"', step).group(1)
    assert len(reason.split()) >= 5 and "merge" in step and "`status`" in step
    assert not re.search(r"\b(answer|question|years of|skill years|rounding|screening)\b", reason, re.I)  # run check's pattern
    assert _app({"reason": reason}) is None
