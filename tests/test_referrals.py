import json
import subprocess
import sys
from pathlib import Path

import jobhunt_referrals as R
from jobhunt.gates.referral import ReferralInput, ReferralSendInput, referral_gate, referral_send_gate

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "jobhunt_referrals.py"
NOW = "2026-12-13T10:00:00Z"
AT = "@"  # built here so the repo check does not read test addresses as real ones
PRIYA = {"id": "c1", "name": "Priya", "company": "Acme Labs", "relation": "ex-colleague", "channel": "email", "address": "priya" + AT + "example.com"}
JOB = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": "https://acme.example.com/jobs/1"}


def rec(**kw):
    r = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": JOB["url"], "contact": {k: PRIYA[k] for k in ("name", "channel", "address")},
         "state": "wanted", "createdAt": "2026-12-12T10:00:00Z", "draftStatus": "none", "sent": []}
    r.update(kw)
    return r


def plan(*refs, **kw):
    return R.plan({"now": kw.pop("now", NOW), "referrals": list(refs), **kw})["actions"]


def test_route_asks_when_a_contact_is_saved_and_applies_otherwise():
    out = R.route({"now": NOW, "job": JOB, "contacts": [PRIYA]})
    assert out["route"] == "ask_referral" and out["contact"]["name"] == "Priya"
    assert out["record"]["state"] == "wanted" and out["record"]["deadline"].startswith("2026-12-18")
    assert R.route({"now": NOW, "job": JOB, "contacts": []})["route"] == "apply_now"
    assert R.route({"now": NOW, "job": JOB, "contacts": [PRIYA], "settings": {"referralMode": "off"}})["route"] == "apply_now"
    assert R.route({"now": NOW, "job": JOB, "contacts": [PRIYA], "referrals": [rec(state="asked")]})["route"] == "already_waiting"


def test_route_applies_now_when_the_posting_may_close():
    old = {**JOB, "posted_at": "2026-11-25"}
    out = R.route({"now": NOW, "job": old, "contacts": [PRIYA]})
    assert out["route"] == "apply_now" and out["after_apply"] is True and "closing" in out["reason"]


def test_ask_is_drafted_then_sent_only_after_approval():
    assert plan(rec())[0]["action"] == "draft_ask"
    assert plan(rec(draftStatus="proposed"))[0]["action"] == "wait"
    sent = plan(rec(draftStatus="approved", draftKind="ask"))[0]
    assert sent["action"] == "send_ask" and sent["to"] == "priya" + AT + "example.com"
    linkedin = rec(draftStatus="approved", contact={"name": "Ravi", "channel": "linkedin"})
    assert plan(linkedin)[0]["action"] == "wait"


def test_one_gentle_nudge_then_direct_apply_after_the_wait():
    asked = rec(state="asked", askedAt="2026-12-09T10:00:00Z", draftKind="ask", draftStatus="sent")
    a = plan(asked)[0]
    assert a["action"] == "draft_nudge" and a["days_since_ask"] == 4
    assert plan({**asked, "draftKind": "nudge", "draftStatus": "approved"})[0]["action"] == "send_nudge"
    early = {**asked, "askedAt": "2026-12-12T10:00:00Z"}
    assert plan(early)[0]["action"] == "wait"
    late = {**asked, "askedAt": "2026-12-07T10:00:00Z"}
    d = plan(late)[0]
    assert d["action"] == "apply_direct" and d["state_to"] == "no_reply" and d["check_first"] is True


def test_closed_posting_is_dropped_and_open_one_applied():
    late = rec(state="nudged", askedAt="2026-12-01T10:00:00Z")
    assert plan(late, live={JOB["url"]: "closed"})[0]["action"] == "close"
    a = plan(late, live={JOB["url"]: "open"})[0]
    assert a["action"] == "apply_direct" and a["check_first"] is False


def test_user_answers_drive_the_record():
    at = {"userReplyAt": "2026-12-13T09:00:00Z"}
    assert plan(rec(state="asked", askedAt="2026-12-12T10:00:00Z", userAction="given", **at))[0]["action"] == "apply_with_referral"
    assert plan(rec(state="asked", askedAt="2026-12-12T10:00:00Z", userAction="declined", **at))[0]["action"] == "apply_direct"
    assert plan(rec(userAction="sent_myself", **at))[0]["action"] == "mark_asked"
    assert plan(rec(userAction="submitted", **at))[0]["outcome"] == "submitted_by_contact"
    assert plan(rec(userAction="skip", **at))[0]["state_to"] == "skipped"
    handled = rec(userAction="skip", handledAt="2026-12-13T09:30:00Z", **at)
    assert plan(handled)[0]["action"] == "draft_ask"


def test_a_reply_from_the_contact_waits_for_the_user():
    asked = rec(state="asked", askedAt="2026-12-12T10:00:00Z")
    inbox = [{"threadId": "t1", "from": "Priya <priya" + AT + "example.com>", "receivedAt": "2026-12-13T08:00:00Z"}]
    assert plan(asked, inbox=inbox)[0]["action"] == "mark_replied"
    stranger = [{"threadId": "t2", "from": "x" + AT + "example.com", "receivedAt": "2026-12-13T08:00:00Z"}]
    assert plan(asked, inbox=stranger)[0]["action"] == "wait"


def test_unsent_ask_does_not_hold_the_job_forever():
    stale = rec(createdAt="2026-12-05T10:00:00Z", draftStatus="proposed")
    a = plan(stale)[0]
    assert a["action"] == "apply_direct" and "not sent" in a["reason"]


def test_gate_transitions():
    ok = referral_gate(ReferralInput(current="wanted", new="asked", contact_name="Priya", channel="email", sent_by="gmail"))
    assert ok.allow
    assert not referral_gate(ReferralInput(current="wanted", new="asked", contact_name="Priya", channel="email")).allow
    assert not referral_gate(ReferralInput(current="asked", new="nudged", contact_name="Priya", channel="email", sent_by="gmail", days_since_ask=1)).allow
    assert not referral_gate(ReferralInput(current="nudged", new="nudged", contact_name="Priya", channel="email", sent_by="gmail", days_since_ask=4)).allow
    assert not referral_gate(ReferralInput(current="asked", new="done", outcome="applied_direct", live_verdict="open", days_since_ask=2)).allow
    assert referral_gate(ReferralInput(current="asked", new="done", outcome="applied_direct", live_verdict="open", days_since_ask=6)).allow
    assert referral_gate(ReferralInput(current="asked", new="done", outcome="applied_direct", live_verdict="unclear", days_since_ask=1, close_risk=True)).allow
    assert not referral_gate(ReferralInput(current="no_reply", new="done", outcome="applied_direct")).allow
    assert not referral_gate(ReferralInput(current="no_reply", new="done", outcome="applied_direct", live_verdict="closed")).allow
    assert referral_gate(ReferralInput(current="no_reply", new="closed", live_verdict="closed")).allow
    assert not referral_gate(ReferralInput(current="asked", new="given", outcome_source="mail", mail_from="priya" + AT + "example.com",
                                           contact_address="priya" + AT + "example.com")).allow
    assert referral_gate(ReferralInput(current="asked", new="given", outcome_source="user", user_said="given")).allow
    assert not referral_gate(ReferralInput(current="asked", new="skipped")).allow


def test_send_gate_only_approved_text_to_the_saved_address_once():
    base = dict(kind="ask", channel="email", draft_status="approved", approved_body="Hi Priya, could you refer me?",
                send_body="Hi Priya, could you refer me?", contact_address="priya" + AT + "example.com", to="priya" + AT + "example.com")
    assert referral_send_gate(ReferralSendInput(**base)).allow
    assert not referral_send_gate(ReferralSendInput(**{**base, "draft_status": "proposed"})).allow
    assert not referral_send_gate(ReferralSendInput(**{**base, "to": "other" + AT + "example.com"})).allow
    assert not referral_send_gate(ReferralSendInput(**{**base, "send_body": "Hi Priya, refer me now"})).allow
    assert not referral_send_gate(ReferralSendInput(**{**base, "channel": "linkedin"})).allow
    assert not referral_send_gate(ReferralSendInput(**{**base, "already_sent": ["ask"]})).allow
    nudge = {**base, "kind": "nudge", "already_sent": ["ask"]}
    assert not referral_send_gate(ReferralSendInput(**{**nudge, "days_since_ask": 1})).allow
    assert referral_send_gate(ReferralSendInput(**{**nudge, "days_since_ask": 3})).allow


def test_cli_and_guard():
    r = subprocess.run([sys.executable, str(SCRIPT), "plan"], input=json.dumps({"now": NOW, "referrals": [rec()]}),
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["actions"][0]["action"] == "draft_ask"
    import guardlib
    deny = guardlib.check_tool("mcp__x__db_write", {"docs": [{"path": "referrals/acme-ml", "data": {"draftStatus": "approved"}}]})
    assert deny and "approves" in deny
    assert guardlib.check_tool("mcp__x__db_write", {"docs": [{"path": "referrals/acme-ml", "data": {"state": "asked"}}]}) is None


def test_note_after_a_direct_apply_is_sent_only_when_approved_and_once():
    done = rec(state="done", outcome="applied_direct", draftKind="after_apply", askedAt="2026-12-05T10:00:00Z")
    assert plan(done) == []
    out = plan({**done, "draftStatus": "approved"})
    assert out[0]["action"] == "send_after_apply" and out[0]["to"] == "priya" + AT + "example.com"
    assert plan({**done, "draftStatus": "approved", "sent": ["ask", "after_apply"]}) == []
    assert plan({**done, "draftStatus": "approved", "contact": {"name": "Ravi", "channel": "linkedin"}}) == []


def test_older_panel_upgrades_with_defaults_and_no_data_written():
    """A panel from 0.29.1 has no referrals or contacts and no referral settings: everything still works on defaults."""
    import importlib, re
    out = json.loads(subprocess.run([sys.executable, str(SCRIPT.with_name("jobhunt_migrate.py")), "plan", "--from", "0.29.1",
                                     "--have", "queue,inbox,memory,schedule,accounts,handoffs,runs"],
                                    capture_output=True, text=True, check=True).stdout)
    ids = [s["id"] for s in out["steps"]]
    assert "referrals" in ids and "dashboard" in ids and not any(s["needs_user"] for s in out["steps"])
    done = json.loads(subprocess.run([sys.executable, str(SCRIPT.with_name("jobhunt_migrate.py")), "plan", "--from", out["to"],
                                      "--have", "queue,inbox,referrals,contacts"], capture_output=True, text=True, check=True).stdout)
    assert "referrals" not in [s["id"] for s in done["steps"]]
    s = R.plan({"now": NOW})["settings"]
    assert s == {"mode": "contacts", "wait_days": 5, "nudge_days": 3, "max_posting_age_days": 21}
    assert R.plan({"now": NOW, "referrals": None, "inbox": None})["actions"] == []
    assert R.route({"now": NOW, "job": JOB, "contacts": None, "referrals": None})["route"] == "apply_now"
    # the defaults come from the plugin, never from one user's panel
    src = SCRIPT.read_text()
    assert not re.search(r"@(?!example\.com)[\w.-]+\.\w+", src)
