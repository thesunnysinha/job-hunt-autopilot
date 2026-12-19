import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "plugin"
sys.path.insert(0, str(ROOT / "scripts"))
import guardlib  # noqa: E402
import jobhunt_telegram as cli  # noqa: E402
from jobhunt import telegram as tg  # noqa: E402

CHAT = 5550001
TOKEN = "123456:TEST-not-a-real-token"
DRAFT = "Hi Pat,\n\nTuesday at 4 works for me.\n\nAlex"
DOCS = {"inbox": [{"id": "t1", "draft": DRAFT, "draftStatus": "proposed", "company": "Acme", "subject": "Interview"}],
        "referral_asks": [{"id": "r1", "draft": "Could you refer me?", "draftStatus": "approved"}],
        "applications": [{"id": "a1", "company": "Acme", "role": "Engineer", "status": "applied"},
                         {"id": "a2", "company": "Globex", "role": "ML Engineer", "status": "to_submit"}],
        "runs": [{"id": "run1", "status": "done", "applied": 3, "blocked": 1, "toSubmit": 1}]}


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path / "ledger"))
    monkeypatch.setenv("JOBHUNT_TELEGRAM_DIR", str(tmp_path / "tg"))


def _cb(message_id, data, chat=CHAT, sender=CHAT, uid=1):
    return {"update_id": uid, "callback_query": {"id": "q1", "data": data, "from": {"id": sender},
            "message": {"message_id": message_id, "chat": {"id": chat, "type": "private"}}}}


def _msg(text, chat=CHAT, sender=CHAT, uid=2, reply_to=None):
    m = {"message_id": 90 + uid, "text": text, "chat": {"id": chat, "type": "private"}, "from": {"id": sender}}
    if reply_to:
        m["reply_to_message"] = {"message_id": reply_to}
    return {"update_id": uid, "message": m}


H = tg.text_hash(DRAFT)
SENT = {"77": {"path": "inbox/t1", "hash": H}}


def _docs_file(tmp_path, docs=DOCS):
    f = tmp_path / "docs.json"
    f.write_text(json.dumps(docs))
    return f


def test_drafts_are_shown_with_skip_only_and_approval_stays_on_the_panel():
    pend = tg.pending_drafts(DOCS)
    assert [p["path"] for p in pend] == ["inbox/t1"]
    text, markup = tg.draft_message(pend[0])
    assert DRAFT in text and "panel" in text
    assert markup == {"inline_keyboard": [[{"text": "Skip", "callback_data": "s:" + H}]]}


def test_there_is_no_way_to_approve_from_telegram():
    for data in ("a:" + H, "e:" + H, "approve:" + H):
        out = tg.read_updates([_cb(77, data)], CHAT, SENT, DOCS)
        assert out["decisions"] == [] and out["callbacks"][0]["text"].startswith("Not used")
    out = tg.read_updates([_msg("yes send it", reply_to=77), _msg("/approve", uid=3)], CHAT, SENT, DOCS)
    assert out["decisions"] == []
    assert not hasattr(guardlib, "telegram_approval_allow")
    w = "mcp__claude-artifacts__db_write"
    data = {"draft": DRAFT, "approvedBody": DRAFT, "draftStatus": "approved", "approvedVia": "telegram"}
    assert guardlib.check_tool(w, {"ops": [{"op": "merge", "path": "inbox/t1", "data": data}]})


def test_skip_and_rewrite_from_the_linked_chat():
    skip = tg.read_updates([_cb(77, "s:" + H)], CHAT, SENT, DOCS)
    assert skip["decisions"] == [{"path": "inbox/t1", "op": "skip", "draft": DRAFT}]
    assert skip["callbacks"][0]["text"].startswith("Received") and skip["offset"] == 2
    edit = tg.read_updates([_msg("NEW: Hi Pat, Wednesday works better.", reply_to=77)], CHAT, SENT, DOCS)
    assert edit["decisions"] == [{"path": "inbox/t1", "op": "replace", "draft": "Hi Pat, Wednesday works better.",
                                  "was": DRAFT}]
    remark = tg.read_updates([_msg("is this too formal?", reply_to=77)], CHAT, SENT, DOCS)
    assert remark["decisions"] == [] and "NEW:" in remark["replies"][0]["text"]


def test_other_chats_stale_messages_and_groups_are_ignored():
    old = tg.text_hash("old text")
    stranger = tg.read_updates([_cb(77, "s:" + H, chat=999, sender=999)], CHAT, SENT, DOCS)
    group = tg.read_updates([_cb(77, "s:" + H, sender=999)], CHAT, SENT, DOCS)
    stale = tg.read_updates([_cb(77, "s:" + old)], CHAT, {"77": {"path": "inbox/t1", "hash": old}}, DOCS)
    unknown = tg.read_updates([_cb(78, "s:" + H)], CHAT, SENT, DOCS)
    old_edit = tg.read_updates([_msg("NEW: something", reply_to=77)], CHAT, {"77": {"path": "inbox/t1", "hash": old}}, DOCS)
    for out in (stranger, group, stale, unknown, old_edit):
        assert out["decisions"] == []
    assert stale["notes"] and "changed" in stale["notes"][0]
    assert old_edit["notes"] and "not the current draft" in old_edit["notes"][0]


def test_only_the_last_action_on_a_draft_counts():
    out = tg.read_updates([_cb(77, "s:" + H, uid=1), _msg("NEW: Wednesday instead.", reply_to=77, uid=2)],
                          CHAT, SENT, DOCS)
    assert [d["op"] for d in out["decisions"]] == ["replace"]
    out = tg.read_updates([_msg("NEW: Wednesday instead.", reply_to=77, uid=1), _cb(77, "s:" + H, uid=2)],
                          CHAT, SENT, DOCS)
    assert [d["op"] for d in out["decisions"]] == ["skip"]


def test_long_text_fits_one_telegram_message():
    long = "\U0001F600" * 3000  # emoji count as two units in Telegram
    p = {"path": "inbox/t9", "draft": long, "title": "x" * 5000}
    text, _ = tg.draft_message(p)
    assert tg.tg_len(text) <= 4096 and "[cut:" in text


def test_commands_answered_from_panel_data():
    out = tg.read_updates([_msg("/status", uid=3), _msg("/jobs", uid=4), _msg("/help", uid=5), _msg("hello", uid=6)],
                          CHAT, {}, DOCS)
    assert [c["command"] for c in out["replies"]] == ["status", "jobs", "help", "help"]
    status, jobs = out["replies"][0]["text"], out["replies"][1]["text"]
    assert "3 applied" in status and "1 drafted reply" in status
    assert "Globex" in jobs and "you submit" in jobs


def test_token_never_printed():
    assert TOKEN not in tg.redact(f"HTTP 401 at https://api.telegram.org/bot{TOKEN}/getUpdates", TOKEN)


def test_not_set_up_means_off(monkeypatch, tmp_path):
    monkeypatch.setattr(cli, "api", lambda *a: pytest.fail("no network when off"))
    docs = _docs_file(tmp_path)
    assert cli.poll(docs) == {"configured": False}
    assert not docs.exists()  # mail excerpts are not left behind
    assert cli.notify(_docs_file(tmp_path), None) == {"configured": False}


def test_notify_sends_each_draft_once(monkeypatch, tmp_path):
    cli.save_config({"token": TOKEN, "chatId": CHAT})
    sent = []

    def fake(token, method, payload):
        sent.append(payload)
        return {"message_id": 100 + len(sent)}

    monkeypatch.setattr(cli, "api", fake)
    first = cli.notify(_docs_file(tmp_path), "Run done: 3 applied.")
    again = cli.notify(_docs_file(tmp_path), None)
    assert first["sent"] == 2 and again["sent"] == 0
    assert cli.load_state()["sent"]["102"]["path"] == "inbox/t1"


def test_config_file_is_private():
    cli.save_config({"token": TOKEN, "chatId": CHAT})
    assert (cli.config_path().stat().st_mode & 0o077) == 0


def test_poll_answers_and_keeps_the_offset(monkeypatch, tmp_path):
    cli.save_config({"token": TOKEN, "chatId": CHAT})
    cli.save_state({"offset": 0, "sent": SENT})
    calls = []

    def fake(token, method, payload):
        calls.append((method, payload))
        if method == "getUpdates":
            return [_cb(77, "s:" + H), _msg("/status", uid=3)]
        return {"ok": True}

    monkeypatch.setattr(cli, "api", fake)
    out = cli.poll(_docs_file(tmp_path))
    assert out["decisions"] == [{"path": "inbox/t1", "op": "skip", "draft": DRAFT}]
    assert ("getUpdates", {"offset": 1, "timeout": 0}) == calls[0]
    assert any(m == "sendMessage" and p["chat_id"] == CHAT for m, p in calls)
    assert cli.load_state()["offset"] == 4


def test_a_failed_send_keeps_what_was_already_sent(monkeypatch, tmp_path):
    cli.save_config({"token": TOKEN, "chatId": CHAT})
    docs = dict(DOCS, outreach=[{"id": "o1", "draft": "Hello there", "draftStatus": "proposed"}])
    n = []

    def fake(token, method, payload):
        n.append(1)
        if len(n) == 2:
            raise RuntimeError("Telegram sendMessage refused: too long")
        return {"message_id": 200 + len(n)}

    monkeypatch.setattr(cli, "api", fake)
    with pytest.raises(RuntimeError):
        cli.notify(_docs_file(tmp_path, docs), None)
    assert [v["path"] for v in cli.load_state()["sent"].values()] == ["inbox/t1"]


def test_status_names_the_bot_and_never_the_token():
    folder = str(cli.tg_dir())
    first = cli.status()
    assert {k: first[k] for k in ("configured", "chatLinked", "bot", "folder")} == {
        "configured": False, "chatLinked": False, "bot": "", "folder": folder}
    cli.save_config({"token": TOKEN, "chatId": CHAT, "bot": "sample_hunt_bot"})
    out = cli.status()
    assert (out["configured"], out["chatLinked"], out["bot"]) == (True, True, "sample_hunt_bot")
    assert TOKEN not in json.dumps(out)


def test_setup_saves_the_bot_name_for_the_panel(monkeypatch):
    code = "abc123"
    monkeypatch.setattr(cli.getpass, "getpass", lambda *_: TOKEN)
    monkeypatch.setattr(cli.secrets, "token_hex", lambda n: code)
    monkeypatch.setattr("builtins.input", lambda *_: "y")
    replies = {"getMe": {"username": "sample_hunt_bot"}}

    def fake(token, method, payload):
        if method == "getUpdates":
            return [] if payload.get("offset") == -1 else [_msg(f"/start {code}", uid=9)]
        return replies.get(method, {})

    monkeypatch.setattr(cli, "api", fake)
    assert cli.setup()["configured"] is True
    assert cli.status()["bot"] == "sample_hunt_bot"


def test_the_panel_and_the_run_set_telegram_up_without_the_token():
    pipe = (ROOT / "skills/run-pipeline/SKILL.md").read_text()
    assert "telegramMode" in pipe and "meta/main" in pipe and "setupCommand" in pipe
    skill = (ROOT / "skills/setup-telegram/SKILL.md").read_text()
    assert "Settings" in skill and "Telegram card" in skill and "never put it in the panel" in skill
    schema = (ROOT / "skills/setup-dashboard/SKILL.md").read_text()
    assert "telegramMode" in schema and "setupCommand" in schema


def test_a_link_made_before_names_were_saved_gets_the_bot_name_once(monkeypatch, tmp_path):
    cli.save_config({"token": TOKEN, "chatId": CHAT})
    calls = []

    def fake(token, method, payload):
        calls.append(method)
        return {"username": "sample_hunt_bot"} if method == "getMe" else []

    monkeypatch.setattr(cli, "api", fake)
    cli.poll(_docs_file(tmp_path))
    cli.poll(_docs_file(tmp_path))
    assert calls.count("getMe") == 1 and cli.status()["bot"] == "sample_hunt_bot"


def test_setup_command_runs_this_script_and_writes_where_runs_read(monkeypatch):
    cmd = cli.status()["setupCommand"]
    script = str(Path(cli.__file__).resolve())
    # the fixture sets JOBHUNT_TELEGRAM_DIR, so the command carries it and setup writes where runs read
    assert cmd == f'JOBHUNT_TELEGRAM_DIR="{cli.tg_dir()}" python3 "{script}" setup'
    monkeypatch.delenv("JOBHUNT_TELEGRAM_DIR")
    assert cli.status()["setupCommand"] == f'python3 "{script}" setup'
