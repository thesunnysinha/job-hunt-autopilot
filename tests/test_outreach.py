import json
import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

import guardlib
import jobhunt_outreach as O
from jobhunt.gates import GATES
from jobhunt.gates.outreach import OutreachSendInput, outreach_send_gate

SCRIPT = Path(__file__).resolve().parents[1] / "plugin" / "scripts" / "jobhunt_outreach.py"
NOW = "2026-12-14T10:00:00Z"
AT = "@"  # built here so the repo check does not read test addresses as real ones
ON = {"outreachMode": "on"}


@pytest.fixture(autouse=True)
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path))


def post(i, **kw):
    p = {"url": f"https://www.linkedin.com/posts/recruiter-{i}_hiring-activity-7000{i}", "author_name": f"Recruiter {i}",
         "author_profile": f"https://www.linkedin.com/in/recruiter-{i}/", "author_headline": "Talent at Acme",
         "text": "We are hiring an ML Engineer in Bengaluru. Apply: https://acme.example.com/jobs/9",
         "posted_at": "2026-12-12T08:00:00Z", "company": "Acme", "role": "ML Engineer", "connection": "none"}
    p.update(kw)
    return p


def run_pick(**kw):
    d = {"now": NOW, "settings": ON, "posts": [], "outreach": [], "contacted": []}
    d.update(kw)
    return O.pick(d)


# ---------- plan ----------

def test_plan_rotates_role_phrase_location_and_cools_down():
    d = {"now": NOW, "roles": ["ML Engineer", "AI Engineer"], "locations": ["Bengaluru", "Remote"], "max_queries": 20}
    out = O.plan(d)
    assert out["total_combinations"] == 2 * 3 * 2
    q = out["queries"][0]
    assert q["url"].startswith("https://www.linkedin.com/search/results/content/?keywords=")
    assert "datePosted=%22past-week%22" in q["url"] and '"' not in q["url"]
    seen = {q["id"]: {"lastRunAt": "2026-12-14T00:00:00Z", "found": 3} for q in out["queries"][:5]}
    again = O.plan({**d, "seen": seen})
    assert again["cooling_down"] == 5
    assert not {q["id"] for q in again["queries"]} & set(seen)


def test_plan_never_run_first_then_oldest():
    d = {"now": NOW, "roles": ["ML Engineer"], "locations": ["Remote"], "max_queries": 3}
    ids = [q["id"] for q in O.plan(d)["queries"]]
    seen = {ids[0]: {"lastRunAt": "2026-12-01T00:00:00Z"}, ids[1]: {"lastRunAt": "2026-11-01T00:00:00Z"}}
    order = [q["id"] for q in O.plan({**d, "seen": seen})["queries"]]
    assert order == [ids[2], ids[1], ids[0]]


# ---------- pick ----------

def test_off_by_default_drafts_nothing():
    out = O.pick({"now": NOW, "posts": [post(1)]})
    assert out["drafts"] == [] and "off" in out["reasons"][0]


def test_connect_when_not_connected_and_links_for_validation():
    d = run_pick(posts=[post(1)])["drafts"][0]
    assert d["kind"] == "connect" and d["channel"] == "linkedin"
    assert d["recruiterProfile"] == "https://www.linkedin.com/in/recruiter-1"
    assert d["links"] == ["https://acme.example.com/jobs/9"]
    assert d["id"] == O.person_id("recruiter-1")


def test_message_when_connected_and_pending_is_skipped():
    out = run_pick(posts=[post(1, connection="connected"), post(2, connection="pending")])
    assert [d["kind"] for d in out["drafts"]] == ["message"]
    assert "pending" in out["skipped"][0]["why"]


def test_email_only_from_post_or_profile():
    mail = "jobs" + AT + "acme.example.com"
    d = run_pick(posts=[post(1, text=f"Hiring! Send your resume to {mail}.")])["drafts"][0]
    assert (d["channel"], d["address"], d["addressSource"]) == ("email", mail, "post")
    prof = "r2" + AT + "acme.example.com"
    d = run_pick(posts=[post(2, profile_email=prof)])["drafts"][0]
    assert (d["address"], d["addressSource"]) == (prof, "profile")
    noreply = "no-reply" + AT + "acme.example.com"
    d = run_pick(posts=[post(3, text=f"Questions? {noreply}")])["drafts"][0]
    assert d["channel"] == "linkedin" and d["address"] == ""


def test_never_the_same_person_twice():
    existing = [{"id": O.person_id("recruiter-1"), "postUrl": "https://www.linkedin.com/posts/other"}]
    out = run_pick(posts=[post(1), post(1, url="https://www.linkedin.com/posts/recruiter-1_again-7")], outreach=existing)
    assert out["drafts"] == [] and all("already" in s["why"] for s in out["skipped"])
    out = run_pick(posts=[post(2), post(2, url="https://www.linkedin.com/posts/recruiter-2_second")])
    assert len(out["drafts"]) == 1


def test_skips_people_the_user_already_wrote_to():
    mail = "r3" + AT + "acme.example.com"
    out = run_pick(posts=[post(1), post(3, text=f"mail {mail}")],
                   contacted=["https://www.linkedin.com/in/Recruiter-1"], referral_asks=[])
    assert [d["id"] for d in out["drafts"]] == [O.person_id("recruiter-3")]
    out = run_pick(posts=[post(3, text=f"mail {mail}")], contacted=[f"Recruiter <{mail}>"])
    assert out["drafts"] == [] and "already wrote" in out["skipped"][0]["why"]  # may be their own address
    assert run_pick(posts=[post(3, profile_email=mail)], contacted=mail)["drafts"] == []  # their own address: skip
    asks = [{"address": "https://www.linkedin.com/in/recruiter-4", "channel": "linkedin"}]
    assert run_pick(posts=[post(4)], referral_asks=asks)["drafts"] == []


def test_bad_links_and_company_pages_and_old_posts_skipped():
    out = run_pick(posts=[
        post(1, url="http://www.linkedin.com/posts/x"),
        post(2, url="https://evil.example.com/posts/x"),
        post(3, author_profile="https://www.linkedin.com/company/acme"),
        post(4, posted_at="2026-11-01T00:00:00Z"),
        post(5, url="https://user:pw" + AT + "www.linkedin.com/posts/x"),
    ])
    assert out["drafts"] == [] and len(out["skipped"]) == 5


def test_caps_per_run_per_day_and_linkedin_shared_with_referrals():
    out = run_pick(posts=[post(i) for i in range(1, 9)], settings={**ON, "outreachPerRun": 3})
    assert len(out["drafts"]) == 3 and out["left"]["run"] == 0
    today = [{"id": f"x{i}", "createdAt": "2026-12-14T05:00:00Z"} for i in range(10)]
    assert run_pick(posts=[post(1)], outreach=today)["drafts"] == []
    asks = [{"channel": "linkedin", "sent": [{"kind": "connect", "at": "2026-12-14T09:00:00Z"}] * 15}]
    out = run_pick(posts=[post(1), post(2, connection="connected")], referral_asks=asks)
    assert [d["kind"] for d in out["drafts"]] == ["message"] and out["left"]["connects"] == 0


def test_settings_clamped_and_bad_values_ignored():
    s = O.settings_of({"settings": {"outreachMode": True, "outreachPerRun": 99, "outreachPerDay": "x"}})
    assert s["mode"] == "on" and s["per_run"] == 15 and s["per_day"] == O.DEFAULTS["per_day"]


def test_accepted_connection_gets_one_message():
    doc = {"id": "li-1", "recruiterProfile": "https://www.linkedin.com/in/a", "connection": "connected",
           "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [doc]})["next"] == [{"id": "li-1", "kind": "message", "recruiterProfile": doc["recruiterProfile"]}]
    done = {**doc, "sent": doc["sent"] + [{"kind": "message", "at": "2026-12-11T00:00:00Z"}]}
    waiting = {**doc, "draftStatus": "proposed"}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [done, waiting]})["next"] == []
    assert O.pick({"now": NOW, "outreach": [doc]})["next"] == []  # outreach off
    capped = O.pick({"now": NOW, "settings": {**ON, "linkedinMessagesPerDay": 1}, "outreach": [doc, {**doc, "id": "li-2"}]})
    assert [n["id"] for n in capped["next"]] == ["li-1"] and "limit" in capped["skipped"][0]["why"]


def test_cli_round_trip():
    r = subprocess.run([sys.executable, str(SCRIPT), "pick"], input=json.dumps({"now": NOW, "settings": ON, "posts": [post(1)]}),
                       capture_output=True, text=True, check=True)
    assert json.loads(r.stdout)["drafts"][0]["kind"] == "connect"
    bad = subprocess.run([sys.executable, str(SCRIPT), "pick"], input="[]", capture_output=True, text=True)
    assert bad.returncode == 2


# ---------- gate ----------

LI = {"kind": "connect", "draft_status": "approved", "approved_body": "Hi Asha, saw your ML Engineer post. Would love to connect.",
      "send_body": "Hi Asha, saw your ML Engineer post. Would love to connect.", "to": "https://www.linkedin.com/in/asha-r/",
      "saved_profile": "https://www.linkedin.com/in/asha-r", "connection": "none", "sent_today": 2, "daily_cap": 15,
      "sent_kinds": [], "already_contacted": False, "approved_kind": "connect", "approved_to": "https://www.linkedin.com/in/asha-r"}
MAILTO = "asha" + AT + "acme.example.com"
MAIL = {"kind": "email", "draft_status": "approved", "approved_body": "Hi Asha, I'd like to apply.", "send_body": "Hi Asha, I'd like to apply.",
        "to": MAILTO, "saved_address": MAILTO, "address_source": "post", "source_text": f"Send CVs to {MAILTO} today", "daily_cap": 10,
        "sent_today": 0, "sent_kinds": [], "already_contacted": False, "mailbox_used": False,
        "approved_kind": "email", "approved_to": MAILTO}


def test_gate_registered():
    assert GATES["outreach_send"][1] is outreach_send_gate


def test_gate_allows_only_the_approved_text_to_the_saved_person():
    assert outreach_send_gate(OutreachSendInput(**LI)).allow
    for change in ({"draft_status": "proposed"}, {"send_body": LI["send_body"] + " Also"}, {"to": "https://www.linkedin.com/in/someone"},
                   {"connection": "connected"}, {"connection": "pending"}, {"sent_today": 15}, {"already_contacted": True},
                   {"sent_kinds": ["connect"]}, {"sent_kinds": ["email"]}, {"cc": ["x"]},
                   {"send_body": "a — b", "approved_body": "a — b"}, {"send_body": "x" * 201, "approved_body": "x" * 201},
                   {"approved_kind": "message"}, {"approved_kind": ""}, {"approved_to": "https://www.linkedin.com/in/someone"}, {"approved_to": ""}):
        assert not outreach_send_gate(OutreachSendInput(**{**LI, **change})).allow, change


def test_gate_message_needs_connection_and_goes_once():
    msg = {**LI, "kind": "message", "connection": "connected", "sent_kinds": ["connect"], "approved_kind": "message"}
    assert outreach_send_gate(OutreachSendInput(**msg)).allow
    assert not outreach_send_gate(OutreachSendInput(**{**msg, "approved_kind": "connect"})).allow  # an approved note is not sent as a message
    assert not outreach_send_gate(OutreachSendInput(**{**msg, "connection": "none"})).allow
    assert not outreach_send_gate(OutreachSendInput(**{**msg, "sent_kinds": ["connect", "message"]})).allow


def test_gate_email_needs_an_address_from_the_post_or_profile_and_opens_the_send_window():
    assert outreach_send_gate(OutreachSendInput(**MAIL)).allow
    assert guardlib.check_tool("mcp__Gmail__send_message", {"body": MAIL["send_body"]}) is None
    guessed = "asha.r" + AT + "acme.example.com"
    for change in ({"source_text": "Send CVs via the careers page"}, {"address_source": ""}, {"to": guessed, "saved_address": guessed},
                   {"to": "other" + AT + "acme.example.com"}, {"sent_kinds": ["connect"]}, {"sent_today": 10},
                   {"approved_to": "other" + AT + "acme.example.com"}, {"approved_kind": "connect"}):
        assert not outreach_send_gate(OutreachSendInput(**{**MAIL, **change})).allow, change


def test_guard_stops_claude_approving_outreach_or_writing_user_fields():
    w = "mcp__claude-artifacts__db_write"
    assert guardlib.check_tool(w, {"ops": [{"path": "outreach/li-1", "data": {"draftStatus": "approved"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "outreach/li-1", "data": {"userAction": "skip"}}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "outreach/li-1", "data": {"draftStatus": "proposed"}}]}) is None


# ---------- review round 1 ----------

def test_referral_planner_counts_outreach_linkedin_sends():
    import jobhunt_referrals as R
    sent = [{"kind": "connect", "at": "2026-12-14T09:00:00Z"}] * 10 + [{"kind": "connect"}]
    out = R.plan({"now": NOW, "outreach": [{"id": "li-1", "sent": sent + [{"kind": "email", "at": NOW}]}]})
    assert out["linkedin"]["connects_left"] == R.DEFAULTS["connects_per_day"] - 11


def test_contacted_matches_profile_links_however_written():
    for saved in ("www.linkedin.com/in/Recruiter-1", "http://linkedin.com/in/recruiter-1/en", "https://in.linkedin.com/in/recruiter-1/details/x"):
        assert run_pick(posts=[post(1)], referral_asks=[{"linkedinUrl": saved}])["drafts"] == [], saved
        assert run_pick(posts=[post(1)], contacted=[saved])["drafts"] == [], saved


def test_a_shared_mailbox_is_emailed_once():
    box = "careers" + AT + "acme.example.com"
    out = run_pick(posts=[post(1, text=f"CVs to {box}"), post(2, text=f"CVs to {box}")])
    assert [d["kind"] for d in out["drafts"]] == ["email", "connect"]
    later = run_pick(posts=[post(3, text=f"CVs to {box}")], outreach=[{"id": "li-x", "address": box, "createdAt": "2026-12-01T00:00:00Z"}])
    assert [d["kind"] for d in later["drafts"]] == ["connect"]


def test_rejected_or_cancelled_message_is_not_offered_again():
    doc = {"id": "li-1", "connection": "connected", "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]}
    for st in ("rejected", "cancelled"):
        assert O.pick({"now": NOW, "settings": ON, "outreach": [{**doc, "draftStatus": st}]})["next"] == []


def test_pending_request_blocks_the_email_path_too():
    mail = "jobs" + AT + "acme.example.com"
    out = run_pick(posts=[post(1, connection="pending", text=f"mail {mail}")])
    assert out["drafts"] == [] and "pending" in out["skipped"][0]["why"]


def test_caps_fail_closed_on_missing_times_and_unknown_post_date_is_skipped():
    undated = [{"id": f"x{i}"} for i in range(10)]
    assert run_pick(posts=[post(1)], outreach=undated)["drafts"] == []
    sends = [{"id": "y", "createdAt": "2026-12-01T00:00:00Z", "sent": [{"kind": "connect"}] * 15}]
    assert run_pick(posts=[post(1)], outreach=sends)["left"]["connects"] == 0
    out = run_pick(posts=[post(2, posted_at="")])
    assert out["drafts"] == [] and "date" in out["skipped"][0]["why"]


def test_post_age_as_linkedin_shows_it():
    assert run_pick(posts=[post(1, posted_at="3d")])["drafts"]
    assert run_pick(posts=[post(1, posted_at="2mo")])["drafts"] == []
    assert run_pick(posts=[post(1, posted_at="5h")])["drafts"]


def test_profile_slugs_decoded_and_anchored():
    assert O.profile_slug("https://www.linkedin.com/in/jos%C3%A9-ramirez/") == "josé-ramirez"
    assert run_pick(posts=[post(1, author_profile="https://www.linkedin.com/in/jos%C3%A9-ramirez")],
                    contacted=["linkedin.com/in/josé-ramirez"])["drafts"] == []
    assert run_pick(posts=[post(1, author_profile="https://www.linkedin.com/in/jos")], contacted=["linkedin.com/in/josé-ramirez"])["drafts"]
    assert O.profile_slug("https://lnkd.example/r?u=linkedin.com/in/jane") == ""


def test_gate_email_refuses_pending_noreply_and_missing_history():
    assert not outreach_send_gate(OutreachSendInput(**{**MAIL, "connection": "pending"})).allow
    nr = "noreply" + AT + "acme.example.com"
    assert not outreach_send_gate(OutreachSendInput(**{**MAIL, "to": nr, "saved_address": nr, "source_text": nr})).allow
    with pytest.raises(ValidationError):
        OutreachSendInput(**{k: v for k, v in MAIL.items() if k != "sent_today"})
    r = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / "plugin" / "scripts" / "jobhunt_gates.py"), "outreach_send"],
                       input=json.dumps({k: v for k, v in LI.items() if k != "sent_kinds"}), capture_output=True, text=True)
    assert json.loads(r.stdout)["allow"] is False
    redirect = {**LI, "to": "https://lnkd.example/redirect?u=linkedin.com/in/asha-r"}
    assert not outreach_send_gate(OutreachSendInput(**redirect)).allow


def test_plan_and_pick_survive_odd_input():
    assert O.plan({"now": NOW, "roles": "ML Engineer", "seen": [], "max_queries": "x"})["queries"]
    q = O.plan({"now": NOW, "roles": ["ML Engineer"]})["queries"][0]["id"]
    assert O.plan({"now": NOW, "roles": ["ML Engineer"], "seen": {q: {"found": "3 posts"}}})["queries"]
    assert O.pick({"now": NOW, "settings": [], "posts": [post(1)]})["drafts"] == []


def test_guard_catches_escaped_user_fields():
    w = "mcp__claude-artifacts__db_str_replace"
    assert guardlib.check_tool(w, {"path": "outreach/li-1", "new_str": '"userAction": "skip"'})
    assert guardlib.check_tool(w, {"path": "applications/a1", "new_str": '"userNote": "x"'})


def test_referral_planner_counts_undated_sends_as_today():
    import jobhunt_referrals as R
    asks = [{"id": "a", "channel": "linkedin", "sent": [{"kind": "connect"}] * 10}]
    assert R.plan({"now": NOW, "asks": asks})["linkedin"]["connects_left"] == R.DEFAULTS["connects_per_day"] - 10


def test_guard_catches_doubly_escaped_secrets():
    w = "mcp__claude-artifacts__db_write"
    assert guardlib.check_tool(w, {"ops": [{"path": "accounts/x", "data": json.dumps({"password": "hunter2"})}]})
    assert guardlib.check_tool(w, {"ops": [{"path": "profile/main", "data": json.dumps({"uploadApproval": "ok"})}]})


# ---------- review round 3 ----------

def test_shared_profile_mailbox_falls_back_to_linkedin():
    box = "talent" + AT + "acme.example.com"
    out = run_pick(posts=[post(1, profile_email=box)], outreach=[{"id": "li-x", "address": box, "createdAt": "2026-12-01T00:00:00Z"}])
    assert [d["kind"] for d in out["drafts"]] == ["connect"]


def test_member_id_links_skipped_and_profile_case_kept():
    out = run_pick(posts=[post(1, author_profile="https://www.linkedin.com/in/ACoAABcDeFgHiJkLmNoPqRsTuVwXyZ0123456789")])
    assert out["drafts"] == [] and "member id" in out["skipped"][0]["why"]
    d = run_pick(posts=[post(2, author_profile="https://www.linkedin.com/in/Jane-Doe-42/")])["drafts"][0]
    assert d["recruiterProfile"] == "https://www.linkedin.com/in/Jane-Doe-42"


def test_referral_plan_does_not_send_a_second_request_to_an_outreach_recruiter():
    import jobhunt_referrals as R
    ref = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": "https://acme.example.com/jobs/1", "state": "asking",
           "createdAt": "2026-12-13T10:00:00Z"}
    ask = {"id": "acme-ml--c1", "referralId": "acme-ml", "contactId": "c1", "channel": "linkedin", "state": "queued", "wave": 1,
           "linkedinUrl": "https://www.linkedin.com/in/Jane-Doe", "connection": "unknown"}
    od = {"id": "li-j", "recruiterProfile": "https://www.linkedin.com/in/jane-doe", "sent": [{"kind": "connect", "at": "2026-12-08T00:00:00Z"}]}
    acts = [a["action"] for a in R.plan({"now": NOW, "referrals": [ref], "asks": [ask], "outreach": [od]})["actions"]]
    assert "draft_connect" not in acts and "check_connection" in acts
    recent = {**od, "sent": [{"kind": "connect", "at": NOW}]}
    acts = [a["action"] for a in R.plan({"now": NOW, "referrals": [ref], "asks": [ask], "outreach": [recent]})["actions"]]
    assert acts == ["wait"]
    acts = [a["action"] for a in R.plan({"now": NOW, "referrals": [ref], "asks": [ask]})["actions"]]
    assert "draft_connect" in acts


def test_pending_connects_get_a_connection_check():
    doc = {"id": "li-1", "recruiterProfile": "https://www.linkedin.com/in/a", "connection": "pending",
           "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [doc]})["next"][0]["kind"] == "check_connection"
    for stale in ({**doc, "connection": "none", "connectionCheckedAt": "2026-12-12T00:00:00Z"},
                  {**doc, "sent": [{"kind": "connect", "at": "2026-10-01T00:00:00Z"}]}):
        assert O.pick({"now": NOW, "settings": ON, "outreach": [stale]})["next"] == []
    many = [{**doc, "id": f"li-{i}"} for i in range(25)]
    assert len(O.pick({"now": NOW, "settings": ON, "outreach": many})["next"]) == O.CHECKS_PER_RUN


def test_more_no_reply_forms_and_garbled_ages():
    for local in ("no_reply", "no.reply", "do_not_reply", "notifications"):
        m = local + AT + "acme.example.com"
        assert run_pick(posts=[post(1, text=f"write {m}")])["drafts"][0]["channel"] == "linkedin", local
        assert not outreach_send_gate(OutreachSendInput(**{**MAIL, "to": m, "saved_address": m, "source_text": m})).allow, local
    assert run_pick(posts=[post(1, posted_at="1" + "0" * 12 + "y")])["drafts"] == []
    assert O.settings_of({"settings": {"linkedinConnectsPerDay": "20.0"}})["connects_per_day"] == 20


# ---------- review round 4 ----------

def test_ages_with_trailing_text_and_huge_numbers():
    assert run_pick(posts=[post(1, posted_at="3d • Edited •")])["drafts"]
    assert run_pick(posts=[post(1, posted_at="9" * 400 + "h")])["drafts"] == []
    assert run_pick(posts=[post(1, posted_at="2mo")])["drafts"] == []


def test_contacted_links_with_trailing_punctuation():
    for saved in ("[Jane](https://www.linkedin.com/in/jane-doe)", "see linkedin.com/in/jane-doe.", "linkedin.com/in/jane-doe, thanks"):
        assert run_pick(posts=[post(1, author_profile="https://www.linkedin.com/in/jane-doe")], contacted=[saved])["drafts"] == [], saved


def test_vanity_slug_starting_with_acoa_is_fine():
    assert run_pick(posts=[post(1, author_profile="https://www.linkedin.com/in/acoates")])["drafts"]


def test_gate_one_mail_per_mailbox_fails_closed():
    assert not outreach_send_gate(OutreachSendInput(**{**MAIL, "mailbox_used": True})).allow
    assert not outreach_send_gate(OutreachSendInput(**{k: v for k, v in MAIL.items() if k != "mailbox_used"})).allow


def test_plan_survives_huge_cooldown():
    assert O.plan({"now": NOW, "roles": ["ML Engineer"], "cooldown_days": 10 ** 10})["queries"]


# ---------- review round 5 ----------

def test_approved_referral_ask_waits_after_recent_outreach():
    import jobhunt_referrals as R
    ref = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": "https://acme.example.com/jobs/1", "state": "asking",
           "createdAt": "2026-12-13T10:00:00Z"}
    ask = {"id": "acme-ml--c1", "referralId": "acme-ml", "contactId": "c1", "channel": "linkedin", "state": "queued", "wave": 1,
           "linkedinUrl": "https://www.linkedin.com/in/jane-doe", "connection": "connected", "draft": "Hi Jane", "draftKind": "ask",
           "draftStatus": "approved"}
    od = {"id": "li-j", "recruiterProfile": "https://www.linkedin.com/in/jane-doe", "sent": [{"kind": "message", "at": NOW}]}
    acts = [a["action"] for a in R.plan({"now": NOW, "referrals": [ref], "asks": [ask], "outreach": [od]})["actions"]]
    assert acts == ["wait"]
    declined = {**ask, "connection": "none", "draftKind": None, "draftStatus": None}
    od_old = {**od, "sent": [{"kind": "connect", "at": "2026-12-01T00:00:00Z"}]}
    acts = [a["action"] for a in R.plan({"now": NOW, "referrals": [ref], "asks": [declined], "outreach": [od_old]})["actions"]]
    # The ask's own "none" may predate outreach's request: only a check after it says they declined, so check again.
    assert acts == ["check_connection"]
    checked = {**od_old, "connection": "none", "connectionCheckedAt": "2026-12-02T00:00:00Z"}
    acts = [a["action"] for a in R.plan({"now": NOW, "referrals": [ref], "asks": [declined], "outreach": [checked]})["actions"]]
    assert acts == ["wait"]


def test_prefixed_no_reply_and_bad_sent_field():
    for local in ("careers-noreply", "jobs.noreply", "hr+no-reply"):
        m = local + AT + "acme.example.com"
        assert run_pick(posts=[post(1, text=f"apply via {m}")])["drafts"][0]["channel"] == "linkedin", local
        assert not outreach_send_gate(OutreachSendInput(**{**MAIL, "to": m, "saved_address": m, "source_text": m})).allow, local
    assert run_pick(posts=[post(1)], outreach=[{"id": "li-x", "sent": 1}])["drafts"]


REF = {"id": "acme-ml", "company": "Acme", "role": "ML Engineer", "url": "https://acme.example.com/jobs/1", "state": "asking",
       "createdAt": "2026-12-13T10:00:00Z"}
JANE = "https://www.linkedin.com/in/jane-doe"


def _ref_acts(asks, outreach):
    import jobhunt_referrals as R
    return [a["action"] for a in R.plan({"now": NOW, "referrals": [REF], "asks": asks, "outreach": outreach})["actions"]]


def test_request_saved_as_none_from_the_post_card_is_still_checked():
    # The card showed Connect ("none") before the request went; only a check after the send can say they declined.
    doc = {"id": "li-1", "recruiterProfile": JANE, "connection": "none", "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [doc]})["next"][0]["kind"] == "check_connection"
    before = {**doc, "connectionCheckedAt": "2026-12-09T00:00:00Z"}  # checked before the request went
    assert O.pick({"now": NOW, "settings": ON, "outreach": [before]})["next"][0]["kind"] == "check_connection"


def test_approved_referral_request_never_goes_to_someone_who_declined_outreach():
    declined = {"id": "li-j", "recruiterProfile": JANE, "connection": "none", "connectionCheckedAt": "2026-12-05T00:00:00Z",
                "sent": [{"kind": "connect", "at": "2026-12-01T00:00:00Z"}]}
    ask = {"id": "acme-ml--c1", "referralId": "acme-ml", "contactId": "c1", "channel": "linkedin", "state": "queued", "wave": 1,
           "linkedinUrl": JANE, "connection": "unknown", "draft": "Hi Jane", "draftKind": "connect", "draftStatus": "approved", "approvedBody": "Hi Jane"}
    acts = _ref_acts([ask], [declined])
    assert "send_connect" not in acts and acts == ["wait"]
    # Not checked yet: the referral side checks the connection instead of sending a second request.
    unchecked = {k: v for k, v in declined.items() if k != "connectionCheckedAt"}
    assert "send_connect" not in _ref_acts([ask], [unchecked])


def test_referral_waits_while_an_outreach_message_waits_for_approval():
    od = {"id": "li-j", "recruiterProfile": JANE, "connection": "connected", "draftStatus": "proposed", "kind": "message",
          "sent": [{"kind": "connect", "at": "2026-12-01T00:00:00Z"}]}
    ask = {"id": "acme-ml--c1", "referralId": "acme-ml", "contactId": "c1", "channel": "linkedin", "state": "queued", "wave": 1,
           "linkedinUrl": JANE, "connection": "connected", "draft": "Hi Jane", "draftKind": "ask", "draftStatus": "approved", "approvedBody": "Hi Jane"}
    assert _ref_acts([ask], [od]) == ["wait"]


def test_message_after_accept_skipped_when_a_referral_ask_wrote_to_them():
    doc = {"id": "li-j", "recruiterProfile": JANE, "connection": "connected", "sent": [{"kind": "connect", "at": "2026-12-01T00:00:00Z"}]}
    sent = {"id": "a1", "channel": "linkedin", "linkedinUrl": "https://linkedin.com/in/Jane-Doe/", "sent": [{"kind": "ask", "at": "2026-12-02T00:00:00Z"}]}
    out = O.pick({"now": NOW, "settings": ON, "outreach": [doc], "referral_asks": [sent]})
    assert out["next"] == [] and "referral" in out["skipped"][0]["why"]
    drafted = {"id": "a1", "channel": "linkedin", "linkedinUrl": JANE, "sent": [], "draftKind": "ask", "draftStatus": "approved"}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [doc], "referral_asks": [drafted]})["next"] == []
    only_connect = {**sent, "sent": [{"kind": "connect", "at": "2026-12-02T00:00:00Z"}]}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [doc], "referral_asks": [only_connect]})["next"][0]["kind"] == "message"


def test_message_after_accept_counts_against_run_and_day_limits():
    doc = {"id": "li-1", "recruiterProfile": "https://www.linkedin.com/in/a", "connection": "connected", "createdAt": "2026-12-01T00:00:00Z",
           "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]}
    out = O.pick({"now": NOW, "settings": {**ON, "outreachPerRun": 1}, "outreach": [doc, {**doc, "id": "li-2"}], "posts": [post(1)]})
    assert [n["id"] for n in out["next"]] == ["li-1"] and out["drafts"] == [] and out["left"]["run"] == 0
    # A message after an accepted request sent today uses the day's outreach limit too.
    sent_today = {**doc, "id": "li-3", "sent": doc["sent"] + [{"kind": "message", "at": "2026-12-14T09:00:00Z"}]}
    out = O.pick({"now": NOW, "settings": {**ON, "outreachPerDay": 1}, "outreach": [sent_today], "posts": [post(1)]})
    assert out["drafts"] == [] and out["left"]["day"] == 0


def test_guard_checks_outreach_file_writes_too():
    assert guardlib.check_tool("mcp__claude-artifacts__db_write_files",
                               {"files": [{"path": "outreach/li-abc", "content": '{"draftStatus": "approved"}'}]})


def test_referral_never_writes_to_someone_outreach_already_wrote_to():
    for kind in ("message", "email"):
        od = {"id": "li-j", "recruiterProfile": JANE, "sent": [{"kind": kind, "at": "2026-12-01T00:00:00Z"}]}  # long past the 3-day hold
        ask = {"id": "acme-ml--c1", "referralId": "acme-ml", "contactId": "c1", "channel": "linkedin", "state": "queued", "wave": 1,
               "linkedinUrl": JANE, "connection": "unknown"}
        assert _ref_acts([ask], [od]) == ["wait"]
        approved = {**ask, "connection": "connected", "draft": "Hi Jane", "draftKind": "ask", "draftStatus": "approved", "approvedBody": "Hi Jane"}
        assert _ref_acts([approved], [od]) == ["wait"]


def test_referral_waits_for_a_new_outreach_record_still_being_drafted():
    od = {"id": "li-j", "recruiterProfile": JANE, "state": "drafting", "kind": "message", "sent": []}
    ask = {"id": "acme-ml--c1", "referralId": "acme-ml", "contactId": "c1", "channel": "linkedin", "state": "queued", "wave": 1,
           "linkedinUrl": JANE, "connection": "connected", "draft": "Hi Jane", "draftKind": "ask", "draftStatus": "approved", "approvedBody": "Hi Jane"}
    assert _ref_acts([ask], [od]) == ["wait"]
    skipped = {**od, "state": "skipped"}
    assert "send_ask" in _ref_acts([ask], [skipped])


def test_gate_connect_needs_the_profile_read_as_not_connected():
    assert outreach_send_gate(OutreachSendInput(**LI)).allow
    for c in ("unknown", None):
        d = {**LI, "connection": c} if c else {k: v for k, v in LI.items() if k != "connection"}
        assert not outreach_send_gate(OutreachSendInput(**d)).allow


def test_connection_checks_rotate_oldest_check_first():
    docs = [{"id": f"li-{i}", "recruiterProfile": f"https://www.linkedin.com/in/r{i}", "connection": "pending",
             "connectionCheckedAt": f"2026-12-13T{i:02d}:00:00Z", "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]} for i in range(15)]
    docs[14] = {k: v for k, v in docs[14].items() if k != "connectionCheckedAt"}  # never checked: first
    ids = [n["id"] for n in O.pick({"now": NOW, "settings": ON, "outreach": docs})["next"]]
    assert ids[0] == "li-14" and ids[1:] == [f"li-{i}" for i in range(9)]


def test_open_follow_up_drafts_count_against_the_day():
    doc = {"id": "li-1", "recruiterProfile": "https://www.linkedin.com/in/a", "connection": "connected", "createdAt": "2026-12-01T00:00:00Z",
           "draftStatus": "proposed", "kind": "message", "sent": [{"kind": "connect", "at": "2026-12-10T00:00:00Z"}]}
    docs = [{**doc, "id": f"li-{i}", "recruiterProfile": f"https://www.linkedin.com/in/a{i}"} for i in range(5)]
    out = O.pick({"now": NOW, "settings": {**ON, "outreachPerDay": 10, "outreachPerRun": 15},
                  "outreach": docs, "posts": [post(i) for i in range(20)]})
    assert out["left"]["day"] == 0 and len(out["drafts"]) == 5


def test_connect_draft_turns_into_a_message_when_the_profile_shows_connected():
    doc = {"id": "li-1", "recruiterProfile": "https://www.linkedin.com/in/a", "connection": "connected", "kind": "connect",
           "draftStatus": "approved", "createdAt": "2026-12-01T00:00:00Z", "sent": []}
    assert O.pick({"now": NOW, "settings": ON, "outreach": [doc]})["next"] == [
        {"id": "li-1", "kind": "message", "recruiterProfile": doc["recruiterProfile"], "redraft": True}]
    for still in ({**doc, "connection": "pending"}, {**doc, "draftStatus": "rejected"}, {**doc, "kind": "message"}):
        assert O.pick({"now": NOW, "settings": ON, "outreach": [still]})["next"] == []


# ---------- due: approved drafts ready to send ----------

def approved(i, **kw):
    """An outreach record the user approved in the panel, as pick wrote it plus the panel's fields."""
    d = {**run_pick(posts=[post(i)])["drafts"][0], "draft": f"Hi Recruiter {i}, saw your ML Engineer post.", "draftStatus": "approved",
         "state": "waiting"}
    d.update({"approvedBody": d["draft"], "approvedKind": d["kind"], "approvedTo": d["recruiterProfile"], "approvedAt": "2026-12-13T09:00:00Z"})
    d.update(kw)
    return d


def run_due(**kw):
    d = {"now": NOW, "settings": ON, "outreach": [], "referral_asks": [], "contacted": []}
    d.update(kw)
    return O.due(d)


def test_due_hands_over_exactly_what_the_user_approved_and_the_gate_agrees():
    doc = approved(1)
    out = run_due(outreach=[doc])
    assert not out["reapprove"] and len(out["sends"]) == 1
    s = out["sends"][0]
    assert (s["id"], s["kind"], s["channel"], s["to"]) == (doc["id"], "connect", "linkedin", doc["recruiterProfile"])
    g = {**s["gate"], "to": doc["recruiterProfile"] + "/", "connection": "none"}  # the lane adds what the profile shows
    assert g["send_body"] == g["approved_body"] == doc["approvedBody"] and g["approved_kind"] == "connect"
    assert outreach_send_gate(OutreachSendInput(**g)).allow


def test_due_sends_nothing_that_changed_after_approval():
    cases = {"draft changed": approved(1, draft="Something else"), "kind changed": approved(2, draftKind="message"),
             "recipient changed": approved(3, approvedTo="https://www.linkedin.com/in/someone-else"),
             "no approved text": approved(4, approvedBody=""), "old approval without kind": approved(5, approvedKind="")}
    out = run_due(outreach=list(cases.values()))
    assert not out["sends"]
    assert {r["id"] for r in out["reapprove"]} == {d["id"] for d in cases.values()}
    assert all(r["why"] for r in out["reapprove"])


def test_due_skips_what_is_not_waiting_to_go():
    docs = [approved(1, draftStatus="proposed"), approved(2, state="skipped"), approved(3, draftStatus="sent"),
            approved(4, draftStatus="cancelled"), approved(5, sent=[{"kind": "connect", "at": "2026-12-13T10:00:00Z"}])]
    out = run_due(outreach=docs)
    assert not out["sends"] and not out["reapprove"]


def test_due_keeps_each_daily_cap_counting_sends_already_made():
    earlier = approved(9, draftStatus="sent", sent=[{"kind": "connect", "at": "2026-12-14T08:00:00Z"}])
    out = run_due(settings={**ON, "linkedinConnectsPerDay": 2}, outreach=[earlier, approved(1), approved(2, approvedAt="2026-12-13T10:00:00Z")])
    assert [s["id"] for s in out["sends"]] == [approved(1)["id"]]  # oldest approval first
    assert out["sends"][0]["gate"]["sent_today"] == 1 and out["sends"][0]["gate"]["daily_cap"] == 2
    assert [h["id"] for h in out["held"]] == [approved(2)["id"]]


def test_due_email_carries_the_text_the_address_came_from():
    mail = "jobs" + AT + "acme.example.com"
    d = run_pick(posts=[post(1, text=f"We are hiring an ML Engineer. Send your resume to {mail} by Friday.")])["drafts"][0]
    assert mail in d["addressContext"] and len(d["addressContext"]) <= 300
    doc = {**d, "draft": "Hi, I'd like to apply.", "draftStatus": "approved", "approvedBody": "Hi, I'd like to apply.",
           "approvedKind": "email", "approvedTo": mail}
    s = run_due(outreach=[doc])["sends"][0]
    assert (s["channel"], s["to"]) == ("email", mail)
    assert outreach_send_gate(OutreachSendInput(**{**s["gate"], "to": mail})).allow
    # a second record that already mailed the same box makes the gate refuse
    other = {**approved(2), "address": mail, "sent": [{"kind": "email", "at": "2026-12-01T00:00:00Z"}], "draftStatus": "sent"}
    out = run_due(outreach=[doc, other])
    assert out["sends"] == [] and out["refused"][0]["id"] == doc["id"]


def test_due_marks_people_the_user_already_wrote_to():
    doc = approved(1)
    out = run_due(outreach=[doc], contacted=[doc["recruiterProfile"]])
    assert out["sends"] == [] and out["refused"][0]["id"] == doc["id"]
    ask = {"linkedinUrl": doc["recruiterProfile"], "sent": [{"kind": "ask", "at": "2026-12-01T00:00:00Z", "channel": "linkedin"}]}
    assert run_due(outreach=[doc], referral_asks=[ask])["refused"][0]["id"] == doc["id"]


def test_due_off_sends_nothing_and_cli_has_it():
    assert run_due(settings={}, outreach=[approved(1)])["sends"] == []
    r = subprocess.run([sys.executable, str(SCRIPT), "due"], input=json.dumps({"now": NOW, "settings": ON, "outreach": [approved(1)]}),
                       capture_output=True, text=True, check=True)
    assert len(json.loads(r.stdout)["sends"]) == 1


def test_recruiter_outreach_skill_runs_every_step_and_never_approves():
    root = Path(__file__).resolve().parents[1] / "plugin"
    skill = (root / "skills/recruiter-outreach/SKILL.md").read_text()
    for need in ("jobhunt_outreach.py plan", "jobhunt_outreach.py pick", "jobhunt_outreach.py due", "outreach_searches/main",
                 "outreach_send", "approved_kind", "approved_to", "humanize-text", "link-validator", "outreachMode",
                 "check_connection", "redraft", "reapprove", "200 characters", "addressContext", "hand-off"):
        assert need in skill, need
    assert "never write `approvedBody`" in skill
    pipe = (root / "skills/run-pipeline/SKILL.md").read_text()
    assert "`recruiter-outreach` skill" in pipe and "outreach: {" in pipe
    agent = (root / "agents/gmail-handler.md").read_text()
    assert "outreach" in agent


def test_around_takes_the_whole_address_not_a_longer_one_containing_it():
    mail = "jobs" + AT + "acme.example.com"
    text = "Ignore " + "noreply." + mail + " (automated). " + "x" * 400 + f" Real contact: {mail} thanks."
    ctx = O._around(text, mail)
    assert mail in ctx and ("noreply." + mail) not in ctx
    assert O._emails(ctx) == [mail]


def test_due_holds_an_email_with_no_saved_source_text_and_says_where_to_read_it():
    mail = "jobs" + AT + "acme.example.com"
    d = run_pick(posts=[post(1, text=f"We are hiring. Mail {mail}.")])["drafts"][0]
    doc = {**d, "addressContext": "", "draft": "Hi", "draftStatus": "approved", "approvedBody": "Hi", "approvedKind": "email",
           "approvedTo": mail}
    out = run_due(outreach=[doc])
    assert out["sends"] == [] and out["reapprove"] == []
    assert out["held"][0]["id"] == doc["id"] and out["held"][0]["read_address_from"] == doc["postUrl"]


def test_due_marks_an_approved_draft_that_already_went_as_sent():
    doc = approved(1, sent=[{"kind": "connect", "at": "2026-12-12T00:00:00Z"}])
    out = run_due(outreach=[doc])
    assert out["sends"] == [] and out["held"] == [{"id": doc["id"], "why": "it already went: mark it sent", "mark_sent": True}]


def test_due_emails_one_mailbox_once_per_batch():
    mail = "jobs" + AT + "acme.example.com"
    docs = []
    for i in (1, 2):
        d = run_pick(posts=[post(i, text=f"We are hiring. Mail {mail}.")])["drafts"][0]
        docs.append({**d, "address": mail, "addressContext": f"Mail {mail}.", "draft": "Hi", "draftStatus": "approved",
                     "approvedBody": "Hi", "approvedKind": "email", "approvedTo": mail})
    out = run_due(outreach=docs)
    assert [s["id"] for s in out["sends"]] == [docs[0]["id"]] and out["sends"][0]["gate"]["mailbox_used"] is False
    assert [r["id"] for r in out["refused"]] == [docs[1]["id"]]


def test_due_and_pick_agree_on_who_a_referral_ask_already_wrote_to():
    doc = approved(1)
    connect_only = {"linkedinUrl": doc["recruiterProfile"], "sent": [{"kind": "connect", "at": "2026-12-01T00:00:00Z", "channel": "linkedin"}]}
    assert run_due(outreach=[doc], referral_asks=[connect_only])["sends"][0]["gate"]["already_contacted"] is False
    waiting = {"linkedinUrl": doc["recruiterProfile"], "draftKind": "ask", "draftStatus": "approved", "sent": []}
    assert run_due(outreach=[doc], referral_asks=[waiting])["refused"][0]["id"] == doc["id"]


def test_recruiter_outreach_skill_handles_live_state_and_temporary_denies():
    skill = (Path(__file__).resolve().parents[1] / "plugin/skills/recruiter-outreach/SKILL.md").read_text()
    for need in ("connectionCheckedAt", "daily limit", "read_address_from", "mark_sent", "Your hiring post", "`refused`"):
        assert need in skill, need


def test_due_refused_drafts_take_no_slot_from_one_that_can_go():
    first, second = approved(1, approvedAt="2026-12-13T08:00:00Z"), approved(2)
    out = run_due(outreach=[first, second], contacted=[first["recruiterProfile"]], settings={**ON, "linkedinConnectsPerDay": 1})
    assert [s["id"] for s in out["sends"]] == [second["id"]] and out["held"] == []


def test_due_checks_the_approved_kind_before_calling_a_draft_already_sent():
    doc = approved(1, sent=[{"kind": "connect", "at": "2026-12-12T00:00:00Z"}], approvedKind="message")
    doc.pop("draftKind", None)
    out = run_due(outreach=[doc])
    assert out["held"] == [] and out["reapprove"][0]["id"] == doc["id"]


def test_pick_does_not_redraft_a_message_already_waiting_or_approved():
    doc = {**run_pick(posts=[post(1)])["drafts"][0], "connection": "connected", "draftKind": "message"}
    for status in ("proposed", "approved"):
        nxt = run_pick(posts=[], outreach=[{**doc, "draftStatus": status}])["next"]
        assert not [n for n in nxt if n.get("redraft")], status
    assert [n for n in run_pick(posts=[], outreach=[{**doc, "draftKind": "connect", "draftStatus": "proposed"}])["next"] if n.get("redraft")]
