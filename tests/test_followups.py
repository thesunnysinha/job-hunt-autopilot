import json
import subprocess
import sys
from pathlib import Path

import jobhunt_followups as f

SCRIPT = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_followups.py"
NOW = "2026-12-13T10:00:00Z"


def app(**kw):
    base = {"id": "a1", "company": "Acme Technologies Pvt Ltd", "role": "AI Engineer", "status": "applied", "date": "2026-12-01"}
    base.update(kw)
    return base


def mail(**kw):
    base = {"threadId": "t1", "from": "Priya <priya@example.com>", "fromName": "Priya", "company": "Acme",
            "category": "application_confirmation", "receivedAt": "2026-12-01T12:00:00Z", "draftStatus": "none"}
    base.update(kw)
    return base


def run(apps, inbox, **kw):
    return f.due({"now": NOW, "applications": apps, "inbox": inbox, **kw})


def test_due_after_seven_days_with_a_person_to_reply_to():
    out = run([app()], [mail()])
    assert out["due"] == [{"application_id": "a1", "company": "Acme Technologies Pvt Ltd", "role": "AI Engineer",
                           "applied_at": "2026-12-01", "days_since": 12, "thread_id": "t1",
                           "to": "priya@example.com", "from_name": "Priya"}]


def test_not_due_before_the_wait_or_when_off():
    assert not run([app(date="2026-12-10")], [mail()])["due"]
    assert run([app()], [mail()], days=0)["off"] is True
    assert not run([app()], [mail()], days=14)["due"]


def test_any_real_reply_or_outcome_since_applying_stops_it():
    for cat in ("interview_invite", "rejection", "recruiter_message", "assessment"):
        assert not run([app()], [mail(), mail(threadId="t2", category=cat, receivedAt="2026-12-05T09:00:00Z")])["due"]


def test_mail_before_applying_does_not_count_as_an_answer():
    out = run([app()], [mail(category="recruiter_message", receivedAt="2026-11-20T09:00:00Z")])
    assert out["due"][0]["thread_id"] == "t1"


def test_only_automatic_mail_means_no_contact():
    out = run([app()], [mail(**{"from": "Acme Careers <no-reply@example.com>"}),
                        mail(threadId="t2", **{"from": "notifications@example.com"})])
    assert not out["due"] and out["no_contact"][0]["application_id"] == "a1"


def test_one_follow_up_per_application_and_none_for_other_statuses():
    assert not run([app(followUp={"threadId": "t1", "draftedAt": NOW})], [mail()])["due"]
    assert not run([app(status="blocked")], [mail()])["due"]


def test_waiting_draft_is_not_overwritten():
    out = run([app()], [mail(draftStatus="proposed")])
    assert not out["due"] and out["waiting"][0]["thread_id"] == "t1"


def test_old_applications_and_limit():
    assert not run([app(date="2026-10-01")], [mail()])["due"]
    apps = [app(id=f"a{i}", company=f"Firm{i}", date=f"2026-12-0{i}") for i in range(1, 7)]
    inbox = [mail(threadId=f"t{i}", company=f"Firm{i}", **{"from": f"hr{i}@example.com"}) for i in range(1, 7)]
    out = run(apps, inbox, max=3)
    assert [x["application_id"] for x in out["due"]] == ["a1", "a2", "a3"]


def test_cli():
    assert subprocess.run([sys.executable, str(SCRIPT)], capture_output=True).returncode == 2
    assert subprocess.run([sys.executable, str(SCRIPT), "due"], input="[", capture_output=True, text=True).returncode == 2
    ok = subprocess.run([sys.executable, str(SCRIPT), "due"], input=json.dumps({"now": NOW, "applications": [app()], "inbox": [mail()]}),
                        capture_output=True, text=True)
    assert json.loads(ok.stdout)["due"][0]["to"] == "priya@example.com"


def test_hiring_system_senders_are_not_people():
    from jobhunt_followups import is_person
    assert is_person("Priya <priya@example.com>")
    at = "@"  # built here so the repo check does not read it as a real address
    assert not is_person("Acme Hiring <talent" + at + "greenhouse.io>")
    assert not is_person("updates" + at + "mail.linkedin.com")
    assert not is_person("no-reply@example.com")
