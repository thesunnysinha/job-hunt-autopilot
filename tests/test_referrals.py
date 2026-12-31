import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

import jobhunt_referrals as R
from jobhunt.gates.referral import ReferralInput, ReferralSendInput, referral_gate, referral_send_gate

SCRIPT = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_referrals.py"
NOW = "2026-12-13T10:00:00Z"
AT = "@"  # built here so the repo check does not read test addresses as real ones
JOB = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": "https://acme.example.com/jobs/1"}


def person(i, channel="email", **kw):
    c = {"id": f"c{i}", "name": f"Person {i}", "company": "Acme Labs", "relation": "ex-colleague", "channel": channel,
         "address": f"p{i}" + AT + "example.com" if channel == "email" else f"https://www.linkedin.com/in/person-{i}"}
    c.update(kw)
    return c


PEOPLE = [person(i) for i in range(1, 26)]


def job(**kw):
    r = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": JOB["url"], "state": "asking",
         "createdAt": "2026-12-12T10:00:00Z"}
    r.update(kw)
    return r


def ask(i, wave=1, sent=(), channel="email", **kw):
    a = R.new_ask("acme-ml", person(i, channel), wave, R._when("2026-12-12T10:00:00Z"))
    a["sent"] = [{"kind": k, "at": t} for k, t in sent]
    if any(k == "ask" for k, _ in sent):
        a["state"] = "asked"
    a.update(kw)
    return a


def plan(refs, asks=(), **kw):
    return R.plan({"now": kw.pop("now", NOW), "referrals": refs, "asks": list(asks), "contacts": kw.pop("contacts", PEOPLE), **kw})


def acts(out, name):
    return [a for a in out["actions"] if a["action"] == name]


def test_route_creates_the_job_and_the_first_wave_of_ten():
    out = R.route({"now": NOW, "job": JOB, "contacts": PEOPLE})
    assert out["route"] == "ask_referral" and len(out["asks"]) == 10
    assert out["record"]["state"] == "wanted" and out["record"]["deadline"].startswith("2026-12-17")
    assert {a["wave"] for a in out["asks"]} == {1} and out["asks"][0]["id"] == "acme-ml-engineer--c1"
    assert all(a["draftStatus"] == "none" and a["sent"] == [] for a in out["asks"])
    assert len(R.route({"now": NOW, "job": JOB, "contacts": PEOPLE, "settings": {"referralWaveSize": 4}})["asks"]) == 4
    assert R.route({"now": NOW, "job": JOB, "contacts": []})["route"] == "apply_now"
    assert R.route({"now": NOW, "job": JOB, "contacts": PEOPLE, "settings": {"referralMode": "off"}})["route"] == "apply_now"
    assert R.route({"now": NOW, "job": JOB, "contacts": PEOPLE, "referrals": [job()]})["route"] == "already_waiting"
    assert R.route({"now": NOW, "job": JOB, "contacts": PEOPLE, "referrals": [job(state="done")]})["route"] == "already_done"


def test_route_applies_now_when_the_posting_may_close():
    out = R.route({"now": NOW, "job": {**JOB, "posted_at": "2026-11-25"}, "contacts": PEOPLE})
    assert out["route"] == "apply_now" and "closing" in out["reason"]


def test_settings_defaults_and_limits():
    s = R.settings_of({})
    assert (s["wave_size"], s["followup_hours"], s["max_followups"], s["wait_hours"]) == (10, 24, 3, 96)
    s = R.settings_of({"settings": {"referralFollowUpHours": 2, "referralMaxFollowUps": 9, "linkedinConnectsPerDay": "x"}})
    assert s["followup_hours"] == 8 and s["max_followups"] == 5 and s["connects_per_day"] == 15


def test_asks_are_drafted_then_sent_only_after_approval():
    a1, a2 = ask(1), ask(2, draftKind="ask", draftStatus="proposed")
    a3 = ask(3, draftKind="ask", draftStatus="approved", draft="Hi, could you refer me?", approvedBody="Hi, could you refer me?")
    out = plan([job(state="wanted")], [a1, a2, a3])
    assert [x["ask_id"] for x in acts(out, "draft_ask")] == ["acme-ml--c1"]
    assert acts(out, "send_ask")[0]["to"] == "p3" + AT + "example.com"
    assert any(x["ask_id"] == "acme-ml--c2" for x in acts(out, "wait"))
    other = ask(4, channel="whatsapp", draftKind="ask", draftStatus="approved", draft="Hi, could you refer me?", approvedBody="Hi, could you refer me?")
    assert acts(plan([job()], [other]), "wait")[0]["reason"].startswith("approved: you send")


def test_only_the_text_the_panel_kept_on_approve_is_sent():
    sent = acts(plan([job()], [ask(3, draftKind="ask", draft="Hi, could you refer me? ", draftStatus="approved", approvedBody="Hi, could you refer me?")]), "send_ask")
    assert sent[0]["body"] == "Hi, could you refer me?"
    # missing, blank, changed after approval, or left over from the ask already sent to this person
    for missing in ({}, {"approvedBody": "  "}, {"approvedBody": "the text approved earlier"}):
        old = ask(3, draftKind="ask", draft="Hi", draftStatus="approved", **missing)
        out = plan([job()], [old])
        assert not acts(out, "send_ask") and acts(out, "reapprove")[0]["ask_id"] == "acme-ml--c3"
    t = [("ask", "2026-12-12T09:00:00Z")]
    stale = ask(2, sent=t, draftKind="followup", draft="Just bumping this.", draftStatus="approved", approvedBody="Could you refer me?")
    out = plan([job()], [stale])
    assert not acts(out, "send_followup") and acts(out, "reapprove")
    li = ask(5, channel="linkedin", draftKind="connect", draft="Hi", draftStatus="approved")
    assert acts(plan([job()], [li]), "reapprove") and not acts(plan([job()], [li]), "send_connect")
    other = ask(4, channel="whatsapp", draftKind="ask", draftStatus="approved")
    assert acts(plan([job()], [other]), "wait")[0]["reason"].startswith("approved: you send")


def test_linkedin_contact_who_is_not_connected_gets_a_connection_request_first():
    li = ask(5, channel="linkedin")
    out = plan([job()], [li])
    assert acts(out, "draft_connect") and not acts(out, "draft_ask")
    out = plan([job()], [{**li, "draftKind": "connect", "draftStatus": "approved", "draft": "Hi, we worked together.", "approvedBody": "Hi, we worked together."}])
    assert acts(out, "send_connect")[0]["to"].endswith("/in/person-5")
    assert acts(plan([job()], [{**li, "connection": "pending"}]), "check_connection")
    assert acts(plan([job()], [{**li, "connection": "connected"}]), "draft_ask")


def test_linkedin_daily_caps_hold_sends_until_the_next_run():
    old = ask(6, channel="linkedin", connection="pending")
    old["sent"] = [{"kind": "connect", "at": "2026-12-13T08:00:00Z"}, {"kind": "connect", "at": "2026-12-13T08:01:00Z"}]
    ready = [ask(i, channel="linkedin", draftKind="connect", draftStatus="approved", draft="Hi, could you refer me?", approvedBody="Hi, could you refer me?") for i in (7, 8)]
    out = plan([job()], [old, *ready], settings={"linkedinConnectsPerDay": 3})
    assert len(acts(out, "send_connect")) == 1 and out["linkedin"]["connects_left"] == 0
    assert any("limit" in x["reason"] for x in acts(out, "wait"))


def test_followup_every_24_hours_at_most_three_then_direct_apply():
    first = ("ask", "2026-12-12T09:00:00Z")
    out = plan([job()], [ask(1, sent=[first])])
    assert acts(out, "draft_followup")[0]["reason"].startswith("follow-up 1 of 3")
    early = plan([job()], [ask(1, sent=[("ask", "2026-12-12T20:00:00Z")])])
    assert not acts(early, "draft_followup") and acts(early, "wait")
    three = [first, ("followup", "2026-12-13T09:30:00Z"), ("followup", "2026-12-14T09:30:00Z"), ("followup", "2026-12-15T09:30:00Z")]
    assert not acts(plan([job()], [ask(1, sent=three)], now="2026-12-16T09:00:00Z"), "draft_followup")
    done = plan([job()], [ask(1, sent=three, draftKind="followup", draftStatus="proposed")], now="2026-12-16T09:30:00Z")
    d = acts(done, "apply_direct")[0]
    assert d["followups_done"] is True and d["check_first"] is True
    assert acts(done, "cancel_draft")


def test_next_wave_goes_out_with_the_followups():
    wave1 = [ask(i, sent=[("ask", "2026-12-12T09:00:00Z")]) for i in range(1, 11)]
    out = plan([job()], wave1)
    nw = acts(out, "new_wave")[0]
    assert nw["wave"] == 2 and [a["contactId"] for a in nw["asks"]] == [f"c{i}" for i in range(11, 21)]
    assert len(acts(out, "draft_followup")) == 10
    # nobody is asked twice, and a wave waits until its own asks went out
    queued = [ask(i, wave=2) for i in range(11, 21)]
    out = plan([job()], wave1 + queued)
    assert not acts(out, "new_wave") and len(acts(out, "draft_ask")) == 10
    assert not acts(plan([job()], wave1, contacts=PEOPLE[:10]), "new_wave")
    # a wave of LinkedIn connection requests still lets the next wave go out a day later
    li = [ask(i, channel="linkedin", sent=[("connect", "2026-12-12T09:00:00Z")], connection="pending") for i in range(1, 11)]
    assert acts(plan([job()], li), "new_wave")


def test_referral_stops_everything_and_thanks_everyone():
    t = [("ask", "2026-12-12T09:00:00Z")]
    asks = [ask(1, sent=t, userAction="given", userReplyAt="2026-12-13T09:00:00Z"),
            ask(2, sent=t, draftKind="followup", draftStatus="approved", draft="Hi, could you refer me?", approvedBody="Hi, could you refer me?"),
            ask(3, sent=t), ask(4)]
    out = plan([job()], asks)
    assert acts(out, "mark_given")[0]["referrer_id"] == "c1"
    assert [x["ask_id"] for x in acts(out, "cancel_draft")] == ["acme-ml--c2"]
    assert [x["ask_id"] for x in acts(out, "draft_thanks")] == ["acme-ml--c1"]
    assert sorted(x["ask_id"] for x in acts(out, "draft_sorted")) == ["acme-ml--c2", "acme-ml--c3"]
    assert not acts(out, "draft_followup") and not acts(out, "send_followup") and not acts(out, "new_wave")
    given = job(state="given", referrerId="c1")
    later = [ask(1, sent=t, draftKind="thanks", draftStatus="approved", draft="Hi, could you refer me?", approvedBody="Hi, could you refer me?"), ask(3, sent=t + [("sorted", NOW)])]
    out = plan([given], later)
    assert acts(out, "apply_with_referral") and acts(out, "send_thanks") and not acts(out, "draft_sorted")


def test_user_answers_and_replies():
    t = [("ask", "2026-12-12T09:00:00Z")]
    out = plan([job()], [ask(1, sent=t, userAction="submitted", userReplyAt=NOW)])
    assert acts(out, "done")[0]["outcome"] == "submitted_by_contact"
    assert acts(plan([job()], [ask(1, sent=t, userAction="declined", userReplyAt=NOW)]), "mark_declined")
    handled = ask(1, sent=t, userAction="declined", userReplyAt="2026-12-12T11:00:00Z", handledAt="2026-12-12T12:00:00Z")
    assert not acts(plan([job()], [handled]), "mark_declined")
    inbox = [{"from": "Person 1 <p1" + AT + "example.com>", "receivedAt": "2026-12-12T15:00:00Z", "threadId": "t1"}]
    assert acts(plan([job()], [ask(1, sent=t)], inbox=inbox), "mark_replied")[0]["thread_id"] == "t1"
    out = plan([job(userAction="apply_now", userReplyAt=NOW)], [ask(1, sent=t)], live={JOB["url"]: "open"})
    d = acts(out, "apply_direct")[0]
    assert d["user_said"] == "apply_now" and d["check_first"] is False
    out = plan([job(userAction="skip", userReplyAt=NOW)], [ask(1, draftKind="ask", draftStatus="proposed")])
    assert acts(out, "close")[0]["state_to"] == "skipped" and acts(out, "cancel_draft")


def test_everyone_declined_or_posting_closed():
    asks = [ask(i, sent=[("ask", "2026-12-12T09:00:00Z")], state="declined") for i in (1, 2)]
    assert acts(plan([job()], asks, contacts=PEOPLE[:2]), "apply_direct")[0]["all_declined"] is True
    late = plan([job()], [ask(1, sent=[("ask", "2026-12-08T09:00:00Z")])], live={JOB["url"]: "closed"})
    assert acts(late, "close")[0]["state_to"] == "closed"
    risky = plan([job(postedAt="2026-11-20")], [ask(1, sent=[("ask", "2026-12-12T09:00:00Z")])])
    assert acts(risky, "apply_direct")[0]["close_risk"] is True


def test_note_after_a_direct_apply():
    t = [("ask", "2026-12-08T09:00:00Z")]
    done = job(state="done", outcome="applied_direct")
    out = plan([done], [ask(1, sent=t), ask(2), ask(3, sent=t, state="declined")])
    assert [x["ask_id"] for x in acts(out, "draft_after_apply")] == ["acme-ml--c1"]
    assert acts(plan([done], [ask(1, sent=t, draftKind="after_apply", draftStatus="approved", draft="Hi, could you refer me?", approvedBody="Hi, could you refer me?")]), "send_after_apply")
    assert plan([done], [ask(1, sent=t + [("after_apply", NOW)])])["actions"] == []


def test_gate_transitions():
    assert referral_gate(ReferralInput(current="wanted", new="asking", asked_count=1)).allow
    assert not referral_gate(ReferralInput(current="wanted", new="asking")).allow
    assert not referral_gate(ReferralInput(current="asking", new="given", given_by="Person 1")).allow
    assert referral_gate(ReferralInput(current="asking", new="given", given_by="Person 1", user_said="given")).allow
    early = dict(current="asking", new="done", outcome="applied_direct", live_verdict="open")
    assert not referral_gate(ReferralInput(**early)).allow
    assert referral_gate(ReferralInput(**early, followups_done=True)).allow
    assert referral_gate(ReferralInput(**{**early, "live_verdict": "unclear"}, close_risk=True)).allow
    assert not referral_gate(ReferralInput(**{**early, "live_verdict": None}, followups_done=True)).allow
    assert not referral_gate(ReferralInput(**{**early, "live_verdict": "closed"}, followups_done=True)).allow
    assert referral_gate(ReferralInput(current="asking", new="closed", live_verdict="closed")).allow
    assert not referral_gate(ReferralInput(current="asking", new="skipped")).allow
    assert not referral_gate(ReferralInput(current="wanted", new="given", given_by="x", user_said="given")).allow


MAIL = dict(kind="ask", channel="email", draft_status="approved", approved_body="Hi, could you refer me?",
            send_body="Hi, could you refer me?", saved_address="p1" + AT + "example.com", to="p1" + AT + "example.com",
            job_state="asking")


def test_send_gate_email():
    assert referral_send_gate(ReferralSendInput(**MAIL)).allow
    for change in ({"draft_status": "proposed"}, {"to": "other" + AT + "example.com"}, {"send_body": "Hi, refer me now"},
                   {"sent_kinds": ["ask"]}, {"cc": ["x" + AT + "example.com"]}, {"kind": "connect"}, {"job_state": "given"},
                   {"channel": "whatsapp"}):
        assert not referral_send_gate(ReferralSendInput(**{**MAIL, **change})).allow, change
    fu = {**MAIL, "kind": "followup", "sent_kinds": ["ask"]}
    assert not referral_send_gate(ReferralSendInput(**{**fu, "hours_since_last": 10})).allow
    assert referral_send_gate(ReferralSendInput(**{**fu, "hours_since_last": 24})).allow
    assert not referral_send_gate(ReferralSendInput(**{**fu, "hours_since_last": 24, "sent_kinds": ["ask"] + ["followup"] * 3})).allow
    with pytest.raises(ValidationError):
        ReferralSendInput(**{**fu, "followup_hours": 2})
    thanks = {**MAIL, "kind": "thanks", "sent_kinds": ["ask"], "job_state": "given"}
    assert not referral_send_gate(ReferralSendInput(**thanks)).allow
    assert referral_send_gate(ReferralSendInput(**thanks, is_referrer=True)).allow
    sorted_note = {**MAIL, "kind": "sorted", "sent_kinds": ["ask"], "job_state": "given"}
    assert referral_send_gate(ReferralSendInput(**sorted_note)).allow
    assert not referral_send_gate(ReferralSendInput(**{**sorted_note, "sent_kinds": []})).allow


def test_send_gate_linkedin():
    li = dict(kind="connect", channel="linkedin", draft_status="approved", approved_body="Hi, we worked together at Acme.",
              send_body="Hi, we worked together at Acme.", saved_address="https://www.linkedin.com/in/person-5",
              to="https://linkedin.com/in/person-5/", job_state="asking", connection="none")
    assert referral_send_gate(ReferralSendInput(**li)).allow
    for change in ({"connection": "pending"}, {"connection": "connected"}, {"to": "https://linkedin.com/in/someone-else"},
                   {"sent_today": 15}, {"approved_body": "x" * 201, "send_body": "x" * 201}, {"kind": "ask"}):
        assert not referral_send_gate(ReferralSendInput(**{**li, **change})).allow, change
    assert referral_send_gate(ReferralSendInput(**{**li, "kind": "ask", "connection": "connected"})).allow


def test_cli_and_guard():
    r = subprocess.run([sys.executable, str(SCRIPT), "plan"], input=json.dumps({"now": NOW, "referrals": [job()], "asks": [ask(1)]}),
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["actions"][0]["action"] == "draft_ask"
    import guardlib
    for path in ("referrals/acme-ml", "referral_asks/acme-ml--c1"):
        deny = guardlib.check_tool("mcp__x__db_write", {"docs": [{"path": path, "data": {"draftStatus": "approved", "draft": "Hi, we worked together.", "approvedBody": "Hi, we worked together."}}]})
        assert deny and "approves" in deny
        deny = guardlib.check_tool("mcp__x__db_write", {"docs": [{"path": path, "data": {"userAction": "given"}}]})
        assert deny and "only the user" in deny
    assert guardlib.check_tool("mcp__x__db_write", {"docs": [{"path": "referral_asks/acme-ml--c1", "data": {"state": "asked"}}]}) is None


def test_older_panel_upgrades_with_defaults_and_no_data_written():
    """A panel from 0.29.1 has no referral collections or settings: everything still works on defaults."""
    import re
    mig = SCRIPT.with_name("jobhunt_migrate.py")
    out = json.loads(subprocess.run([sys.executable, str(mig), "plan", "--from", "0.29.1",
                                     "--have", "queue,inbox,memory,schedule,accounts,handoffs,runs"],
                                    capture_output=True, text=True, check=True).stdout)
    ids = [s["id"] for s in out["steps"]]
    assert "referrals" in ids and "dashboard" in ids and not any(s["needs_user"] for s in out["steps"])
    done = json.loads(subprocess.run([sys.executable, str(mig), "plan", "--from", out["to"], "--have", "queue,inbox"],
                                     capture_output=True, text=True, check=True).stdout)
    assert "referrals" not in [s["id"] for s in done["steps"]]
    assert R.plan({"now": NOW})["settings"]["wave_size"] == 10
    assert R.plan({"now": NOW, "referrals": None, "asks": None, "inbox": None, "contacts": None})["actions"] == []
    assert R.route({"now": NOW, "job": JOB, "contacts": None, "referrals": None})["route"] == "apply_now"
    assert not re.search(r"@(?!example\.com)[\w.-]+\.\w+", SCRIPT.read_text())


def _run_check(**kw):
    import jobhunt_runcheck as C
    snap = {"now": NOW, "run": {"id": "r1", "status": "done", "startedAt": "2026-12-13T08:00:00Z", "finishedAt": "2026-12-13T09:00:00Z"},
            "profile": {"referralMode": "contacts"}, **kw}
    out = C.check(snap)
    return out, [f for f in out["findings"] if f["id"] == "referral_contacts"]


def test_run_check_tells_the_user_to_add_contacts_when_referrals_are_on_and_none_are_saved():
    for profile in ({"referralMode": "contacts"}, {"targetRoles": ["ML Engineer"]}):  # unset means on
        out, found = _run_check(profile=profile, contactsSaved=0)
        assert [f["severity"] for f in found] == ["info"] and found[0]["for"] == "user" and "Referrals" in found[0]["fix"]
        assert found[0]["fix"] in out["user_actions"]
    base, _ = _run_check(contactsSaved=3)
    out, _ = _run_check(contactsSaved=0)
    assert out["status"] == base["status"]  # information only


def test_run_check_says_nothing_about_contacts_otherwise():
    for kw in ({"contactsSaved": 2}, {}, {"contactsSaved": 0, "profile": {"referralMode": "off"}}, {"contactsSaved": 0, "profile": {}}):
        assert not _run_check(**kw)[1], kw


def _route(records=(), **kw):
    return R.route({"now": NOW, "job": {**JOB, **kw}, "contacts": PEOPLE, "referrals": list(records)})


def test_a_new_listing_after_a_finished_referral_gets_a_record_of_its_own():
    old = job(id="acme-ml-engineer", state="closed", listingId="naukri:1")
    out = _route([old], listing_id="naukri:2")
    assert out["route"] == "ask_referral" and out["record"]["id"] == "acme-ml-engineer_2"
    assert out["asks"][0]["id"] == "acme-ml-engineer_2--c1" and out["asks"][0]["referralId"] == "acme-ml-engineer_2"
    # the next run sees the new record, so the job is held by a record that exists
    assert _route([old, out["record"]], listing_id="naukri:2")["route"] == "already_waiting"
    done = {**out["record"], "state": "done"}
    assert _route([old, done], listing_id="naukri:3")["record"]["id"] == "acme-ml-engineer_3"
    assert _route([old, done], listing_id="naukri:1")["route"] == "already_done"
    # a finished record still covers the job when either side has no listing id
    assert _route([old])["route"] == "already_done"


def test_copies_of_one_opening_share_one_referral_record():
    a = _route(id="linkedin-123", listing_id="linkedin:123")
    b = _route(id="naukri-9", listing_id="naukri:9", company="Acme Pvt Ltd", role="ml engineer ")
    assert a["record"]["id"] == b["record"]["id"] == "acme-ml-engineer"
    assert [x["id"] for x in a["asks"]] == [x["id"] for x in b["asks"]]
    for state in ("wanted", "asking", "given"):
        live = {**a["record"], "state": state}
        assert _route([live], listing_id="naukri:9")["route"] == "already_waiting", state
        # a live record wins over a finished one for another listing of the same role
        assert _route([job(state="closed", listingId="naukri:1"), live], listing_id="naukri:9")["route"] == "already_waiting"


def _copy(state, listing="linkedin:9", records=None, **stamps):
    """Route a LinkedIn listing of an opening whose Naukri record is in `state`."""
    old = job(id="acme-ml-engineer", state=state, listingId="naukri:1", createdAt="2026-12-01T10:00:00Z")
    old.update(stamps)
    return _route([old] if records is None else records, listing_id=listing)


@pytest.mark.parametrize("state", ["skipped", "done"])
def test_a_copy_on_another_site_of_a_skipped_or_done_job_is_already_done(state):
    out = _copy(state)
    assert out["route"] == "already_done" and out["referral_id"] == "acme-ml-engineer" and "asks" not in out


def test_a_copy_on_another_site_of_a_closed_job_is_applied_to_directly_asking_no_one():
    out = _copy("closed")
    assert out["route"] == "apply_now" and "asks" not in out and "record" not in out


@pytest.mark.parametrize("state", ["skipped", "done", "closed"])
def test_a_new_id_on_the_same_site_is_a_repost(state):
    out = _copy(state, listing="naukri:2")
    assert out["route"] == "ask_referral" and out["record"]["id"] == "acme-ml-engineer_2"


@pytest.mark.parametrize("state", ["skipped", "done", "closed"])
def test_after_30_days_a_copy_is_a_new_opening(state):
    assert R.COPY_WINDOW_DAYS == 30
    old = {"createdAt": "2026-10-01T10:00:00Z"}
    assert _copy(state, **old)["route"] == "ask_referral"
    # any later stamp on the record counts: the window runs from when it finished
    assert _copy(state, **old, handledAt="2026-12-01T10:00:00Z")["route"] != "ask_referral"
    assert _copy(state, **old, deadline="2026-12-01T10:00:00Z")["route"] != "ask_referral"
    assert _copy(state, createdAt="2026-11-13T10:00:00Z")["route"] != "ask_referral"  # exactly 30 days
    assert _copy(state, createdAt="2026-11-12T10:00:00Z")["route"] == "ask_referral"
    assert _copy(state, createdAt=None)["route"] != "ask_referral"  # no timestamp: treated as recent


def test_the_latest_finished_record_decides_whether_an_id_is_a_repost():
    old = job(id="a", state="closed", listingId="naukri:1", createdAt="2026-10-01T10:00:00Z")
    skipped = job(id="b", state="skipped", listingId="linkedin:5", createdAt="2026-12-12T10:00:00Z")
    assert _copy("", listing="naukri:3", records=[old, skipped])["route"] == "already_done"
    assert _copy("", listing="linkedin:6", records=[old, skipped])["route"] == "ask_referral"


def test_a_record_holds_the_same_company_only_not_one_whose_name_starts_with_it():
    for state in ("asking", "done"):
        out = _route([job(state=state, listingId="naukri:1")], company="Acme Robotics", listing_id="naukri:2")
        assert out["route"] not in ("already_waiting", "already_done"), state
    assert _route([job()], company="Acme Pvt Ltd")["route"] == "already_waiting"


VARIANTS = [("Acme", "Engineer, ML"), ("ACME", "engineer  -  ml "), ("Acme Pvt. Ltd.", "Engineer (ML)"), ("Acme, Inc", "Engineer/ML"), ("Acme", "Engineer \u2013 ML")]


@pytest.mark.parametrize("state", ["wanted", "asking", "given", "done", "skipped", "closed"])
@pytest.mark.parametrize("company,role", VARIANTS)
def test_punctuation_variants_are_the_record_s_job_in_every_state(state, company, role):
    record = job(id="acme-engineer-ml", role="Engineer - ML", state=state, listingId="naukri:1")
    live = state in ("wanted", "asking", "given")
    copy = _route([record], company=company, role=role, listing_id="linkedin:9")
    assert copy["route"] == ("already_waiting" if live else "apply_now" if state == "closed" else "already_done")
    assert "asks" not in copy
    unlisted = _route([record], company=company, role=role)
    assert unlisted["route"] == ("already_waiting" if live else "already_done")


def test_punctuation_variants_name_one_record():
    ids = {_route(company=c, role=r)["record"]["id"] for c, r in VARIANTS}
    assert ids == {"acme-engineer-ml"}


@pytest.mark.parametrize("one,other", [("C++ Developer", "C# Developer"), ("C++ Developer", "C Developer"),
                                       ("C# Developer", "C Developer"), ("\u0921\u0947\u0935\u0932\u092a\u0930", "\u0907\u0902\u091c\u0940\u0928\u093f\u092f\u0930"),
                                       ("Lead " * 20 + "Engineer", "Lead " * 20 + "Manager"),
                                       ("\u0915\u092e", "\u0915\u093e\u092e")])  # differ by a vowel sign only
def test_different_roles_stay_different_records(one, other):
    record = _route(role=one)["record"]
    for state in ("asking", "done", "skipped", "closed"):
        out = _route([{**record, "state": state}], role=other)
        assert out["route"] == "ask_referral" and out["record"]["id"] != record["id"], state
    # two lanes meeting both in one run must not name them alike either
    assert _route(role=other)["record"]["id"] != record["id"]
    assert re.fullmatch(r"[a-z0-9_-]+", record["id"]) and len(record["id"]) <= 80


def test_a_repost_number_never_takes_the_name_of_another_role():
    first = {**_route(role="Engineer")["record"], "state": "done", "listingId": "naukri:1"}
    repost = _route([first], role="Engineer", listing_id="naukri:2")["record"]["id"]
    assert repost != _route(role="Engineer 2")["record"]["id"]
