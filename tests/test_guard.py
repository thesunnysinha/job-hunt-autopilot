import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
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


def _hook(event):
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "guard.py")], input=json.dumps(event), capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)["hookSpecificOutput"]["permissionDecision"] if p.stdout.strip() else "allow"


def test_mail_and_panel_rules_apply_only_in_hunt_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    (tmp_path / "job-hunt-config.md").write_text("dashboard: panel-123\n")
    cwd = {"cwd": str(tmp_path)}
    mail = {"tool_name": "mcp__Gmail__send_message", "tool_input": {"body": "See you at 7"}, **cwd}
    other = {"tool_name": "mcp__claude-artifacts__db_write", "tool_input": {"slug": "notes", "ops": [{"path": "memory/m1", "data": {"text": "- 2026-12-13: ask a@example.com"}}]}, **cwd}
    # a personal session that never touched the hunt
    assert _hook({**mail, "session_id": "personal"}) == "allow"
    assert _hook({**other, "session_id": "personal", "tool_input": {"slug": "notes", "ops": [{"path": "notes/n1", "data": {"text": "a — b"}}]}}) == "allow"
    # a write that names the panel's collections is panel work in any session, on any artifact
    assert _hook({**other, "session_id": "personal"}) == "deny"
    # no session id: every rule applies
    assert _hook(mail) == "deny"
    # a session that starts a plugin skill, agent, script or command is guarded from then on
    for i, start in enumerate([
        {"tool_name": "Skill", "tool_input": {"skill": "job-hunt-autopilot:check-inbox"}},
        {"tool_name": "Skill", "tool_input": {"skill": "check-inbox"}},
        {"tool_name": "Agent", "tool_input": {"subagent_type": "job-hunt-autopilot:gmail-handler"}},
        {"tool_name": "Task", "tool_input": {"subagent_type": "gmail-handler"}},
        {"tool_name": "Bash", "tool_input": {"command": "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py reply"}},
        {"hook_event_name": "UserPromptSubmit", "prompt": "/job-hunt-autopilot:run-pipeline"},
        {"hook_event_name": "UserPromptSubmit", "prompt": "Run the Job Hunt Autopilot pass now"},
        {"hook_event_name": "UserPromptSubmit", "prompt": "/run-pipeline"},
        {"tool_name": "mcp__Gmail__search_threads", "tool_input": {}, "agent_type": "job-hunt-autopilot:gmail-handler"},
        {"tool_name": "mcp__Gmail__search_threads", "tool_input": {}, "agent_type": "gmail-handler"},
    ]):
        sid = f"hunt{i}"
        assert _hook({**start, **cwd, "session_id": sid}) == "allow"
        assert _hook({**mail, "session_id": sid}) == "deny", start
        assert _hook({**other, "session_id": sid}) == "deny", start
    # the plugin's own agent is guarded on the very call that marks the session
    assert _hook({**mail, "session_id": "fresh", "agent_type": "gmail-handler"}) == "deny"
    # typing a password is refused in every session
    assert _hook({"tool_name": "mcp__x__form_input", "tool_input": {"label": "Password", "value": "x"}, "session_id": "personal"}) == "deny"


def test_panel_writes_are_guarded_by_slug_even_in_other_sessions(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    uuid = "1b2c3d4e-0000-4000-8000-00000000abcd"
    (tmp_path / "job-hunt-config.md").write_text("dashboard: `%s`\n" % uuid)
    write = {"tool_name": "mcp__claude-artifacts__db_write", "session_id": "personal", "cwd": str(tmp_path),
             "tool_input": {"slug": uuid, "ops": [{"path": "inbox/t1", "data": {"draftStatus": "approved"}}]}}
    assert _hook(write) == "deny"
    # the panel named by its URL is still the panel
    url = {**write, "session_id": "p2", "tool_input": {**write["tool_input"], "slug": "https://claude.ai/artifact/" + uuid.upper()}}
    assert _hook(url) == "deny"
    # touching the panel made that session a hunt session; another session writing elsewhere is not guarded
    assert _hook({**write, "tool_input": {**write["tool_input"], "slug": "notes"}}) == "deny"
    notes = {"slug": "diary", "ops": [{"path": "entries/e1", "data": {"text": "call a@example.com"}}]}
    assert _hook({**write, "session_id": "other", "tool_input": notes}) == "allow"
    # a panel the guard has not learned yet is still known by its collections
    assert _hook({**write, "session_id": "other2", "tool_input": {**write["tool_input"], "slug": "new-panel"}}) == "deny"
    # a session started in another folder still knows the panel it saw before
    elsewhere = {**write, "session_id": "p3", "cwd": str(tmp_path / "nowhere")}
    assert _hook(elsewhere) == "deny"


def test_any_panel_call_starts_the_hunt_while_no_panel_is_known(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    base = {"session_id": "s", "cwd": str(tmp_path / "elsewhere")}
    assert _hook({**base, "tool_name": "mcp__claude-artifacts__db_get", "tool_input": {"slug": "p1", "path": "inbox/t1"}}) == "allow"
    assert _hook({**base, "tool_name": "mcp__Gmail__send_message", "tool_input": {"body": "never gated"}}) == "deny"
    # the panel that hunt work used is learned, so a later session writing to it is guarded
    assert "p1" in guardlib.panel_slugs(None)


def test_workflow_read_and_forked_sessions_count_as_hunt_work(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    mail = {"tool_name": "mcp__Gmail__reply", "tool_input": {"body": "ungated"}}
    assert _hook({"tool_name": "Workflow", "tool_input": {"script": "/x/job-hunt-autopilot/workflows/hunt.js"}, "session_id": "w"}) == "allow"
    assert _hook({**mail, "session_id": "w"}) == "deny"
    assert _hook({"tool_name": "Read", "tool_input": {"file_path": "/p/job-hunt-autopilot/agents/gmail-handler.md"}, "session_id": "r"}) == "allow"
    assert _hook({**mail, "session_id": "r"}) == "deny"
    t = tmp_path / "t.jsonl"
    t.write_text('{"type":"user","message":"run Job Hunt Autopilot"}\n')
    assert _hook({**mail, "session_id": "forked", "transcript_path": str(t)}) == "deny"
    plain = tmp_path / "p.jsonl"
    plain.write_text('{"type":"user","message":"email my landlord"}\n')
    assert _hook({**mail, "session_id": "plain", "transcript_path": str(plain)}) == "allow"


def test_listing_a_panel_collection_starts_the_hunt(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    assert _hook({"tool_name": "mcp__claude-artifacts__db_list", "tool_input": {"slug": "P", "collection": "inbox"}, "session_id": "l"}) == "allow"
    assert _hook({"tool_name": "mcp__Gmail__reply", "tool_input": {"body": "x"}, "session_id": "l"}) == "deny"
    assert _hook({"tool_name": "mcp__Gmail__reply", "tool_input": {"body": "x"}, "session_id": "m", "transcript_path": str(tmp_path / "missing")}) == "deny"


def test_blank_dashboard_line_is_not_a_slug(tmp_path):
    (tmp_path / "job-hunt-config.md").write_text("dashboard:\nplatforms: linkedin\n")
    assert not guardlib._CONFIG_SLUG.search((tmp_path / "job-hunt-config.md").read_text())


def test_unreadable_input_is_refused_for_guarded_tools():
    assert guardlib.check_tool("mcp__Gmail__send_message", [{"body": "hi"}])
    assert guardlib.check_tool("mcp__x__navigate", [{"url": "x"}]) is None


def test_panels_are_appended_not_rewritten(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    for s in ["a", "b", "a"]:
        guardlib.learn_panel(s)
    assert guardlib._panels_file().read_text() == "a\nb\n"


def test_db_writes_are_guarded_while_no_panel_is_known(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    write = {"tool_name": "mcp__claude-artifacts__db_write", "session_id": "personal", "cwd": str(tmp_path),
             "tool_input": {"slug": "x", "ops": [{"path": "queue/q1", "data": {"status": "pending"}}]}}
    assert _hook(write) == "deny"


def test_db_str_replace_cannot_write_user_fields():
    r = "mcp__claude-artifacts__db_str_replace"
    assert guardlib.check_tool(r, {"slug": "p", "path": "inbox/t1", "field": "draftStatus", "old_str": "pending", "new_str": "approved"})
    assert guardlib.check_tool(r, {"slug": "p", "path": "applications/a1", "field": "userNote", "old_str": "", "new_str": "x"})
    assert guardlib.check_tool(r, {"slug": "p", "path": "profile/main", "field": "uploadApproval", "old_str": "", "new_str": "yes"})
    # fields the content rules check whole, and every user field, change only through db_write
    assert guardlib.check_tool(r, {"slug": "p", "path": "memory/m1", "field": "text", "old_str": " at ", "new_str": "@"})
    assert guardlib.check_tool(r, {"slug": "p", "path": "inbox/t1", "field": "draftStatus", "old_str": "approved", "new_str": "sent"})
    assert guardlib.check_tool(r, {"slug": "p", "path": "/memory/m1", "field": "text", "old_str": "X", "new_str": "y"})
    assert guardlib.check_tool(r, {"slug": "p", "path": "queue/q1", "field": "status", "old_str": "done", "new_str": "pending"})
    assert guardlib.check_tool(r, {"slug": "p", "path": "tasks/t1", "field": "status", "old_str": "a", "new_str": "b"}) is None
    assert guardlib.check_tool(r, {"slug": "p", "path": "applications/a1", "field": "title", "old_str": "Eng", "new_str": "Engineer"}) is None


def test_session_state_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    assert guardlib.guarded("mcp__Gmail__send_message", {}, "")
    assert not guardlib.guarded("mcp__Gmail__reply", {}, "s1")
    assert guardlib.mark_session("s1")
    assert guardlib.guarded("mcp__Gmail__reply", {}, "s1")
    # a mark never expires, and an empty or half-written mark still counts
    guardlib._session_file("s1").write_text("")
    assert guardlib.guarded("mcp__Gmail__reply", {}, "s1")
    assert guardlib.guarded("mcp__x__form_input", {}, "s1")
    # state that cannot be read or written: every rule applies
    blocker = tmp_path / "blocked"
    blocker.write_text("not a folder")
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(blocker / "ledger"))
    assert guardlib.mark_session("s2")  # kept in the temp folder instead
    assert guardlib.guarded("mcp__Gmail__reply", {}, "s2")
    assert guardlib.guarded("mcp__Gmail__reply", {}, "never-marked")  # marks may be lost here: guard


def test_scope_errors_still_apply_every_rule(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    assert _hook({"tool_name": "mcp__x__form_input", "tool_input": {"label": "Password", "value": "x"}, "session_id": "s", "cwd": 7}) == "deny"
    assert _hook({"tool_name": "mcp__Gmail__send_message", "tool_input": {"body": "hi"}, "session_id": "", "cwd": ["x"]}) == "deny"
