"""Interview prep packs: which invites need one, and a pack built only from the user's own data."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
sys.path.insert(0, str(ROOT / "scripts"))
import jobhunt_prep as P  # noqa: E402

NOW = "2026-12-13T10:00:00+05:30"
INVITE = {"id": "t1", "category": "interview_invite", "company": "Northwind Technologies Pvt Ltd", "role": "Senior GenAI Engineer",
          "schedule": {"start": "2026-12-16T11:00:00+05:30", "tz": "IST", "mode": "Video", "link": "https://example.com/meet"},
          "gmailLink": "https://mail.example.com/t1"}
APPS = [{"id": "a-old", "company": "Northwind", "role": "Data Analyst", "appliedAt": "2026-10-01"},
        {"id": "a1", "company": "Northwind", "role": "Senior GenAI Engineer", "appliedAt": "2026-12-01", "url": "https://example.com/jobs/1",
         "resumeFile": "https://example.com/resume", "driveFolder": "https://example.com/folder"}]
PROFILE = {"roles": ["GenAI Engineer"], "skill_years": {"python": 3.6, "langgraph": 1.5, "fastapi": 2}, "total_exp": 3.6, "notice_days": 45}
POSTING = "We need a Senior GenAI Engineer with Python, LangGraph and Kubernetes. You will build RAG pipelines on AWS."


def test_plan_new_and_matches_role():
    out = P.plan({"now": NOW, "inbox": [INVITE], "applications": APPS, "preps": []})
    assert [d["threadId"] for d in out["due"]] == ["t1"]
    assert out["due"][0]["applicationId"] == "a1" and out["due"][0]["reason"] == "new invite"


def test_plan_skips_past_existing_and_timeless():
    past = {**INVITE, "id": "t2", "schedule": {"start": "2026-12-10T11:00:00+05:30"}}
    no_time = {"id": "t3", "category": "interview_invite", "company": "Globex"}
    other = {"id": "t4", "category": "rejection", "company": "Initech"}
    have = [{"id": "t1", "interviewAt": "2026-12-16T05:30:00Z"}]  # same instant, other offset
    out = P.plan({"now": NOW, "inbox": [INVITE, past, no_time, other], "applications": APPS, "preps": have})
    assert out["due"] == []
    assert out["skipped"] == [{"threadId": "t3", "reason": "no interview time in the email"}]


def test_plan_time_change_rebuilds():
    have = [{"id": "t1", "interviewAt": "2026-12-15T11:00:00+05:30"}]
    out = P.plan({"now": NOW, "inbox": [INVITE], "applications": APPS, "preps": have})
    assert out["due"][0]["reason"] == "time changed"


def test_application_id_wins():
    inv = {**INVITE, "applicationId": "a-old"}
    assert P.match_application(inv, APPS)["id"] == "a-old"
    assert P.match_application({"company": "Globex"}, APPS) is None


def test_pack_uses_only_given_facts():
    answers = [{"question": "Notice period in days", "answer": "45", "source": "stated"},
               {"question": "Expected CTC (LPA)", "answer": "30", "source": "stated"},
               {"question": "Visa status", "answer": "", "source": "pending"}]
    notes = [{"fact": "Northwind builds analytics tools.", "source": "https://example.com/about"},
             {"fact": "Rumour from a forum", "source": "http://example.com/x"}]
    doc = P.pack({"now": NOW, "invite": INVITE, "application": APPS[1], "profile": PROFILE, "answers": answers,
                  "posting_text": POSTING, "company_notes": notes})
    assert doc["id"] == "t1" and doc["resumeFile"] == "https://example.com/resume"
    assert doc["matchedSkills"] == ["python", "langgraph"]
    assert "kubernetes" in doc["gapSkills"] and "aws" in doc["gapSkills"] and "python" not in doc["gapSkills"]
    assert [n["source"] for n in doc["companyNotes"]] == ["https://example.com/about"]
    qs = {q["q"]: q for q in doc["likelyQuestions"]}
    assert qs["Walk me through a project where you used langgraph."]["yourFacts"] == ["1.5 years of langgraph in your profile"]
    assert "Tell me about a time you led a technical decision or mentored someone." in qs
    assert not any("fastapi" in q for q in qs)  # not in the posting, so no question
    figures = qs["Can you confirm your notice period and expected pay?"]["yourFacts"]
    assert len(figures) == 2 and all("Visa" not in f for f in figures)
    assert "Test the meeting link" in " ".join(doc["checklist"])
    md = doc["markdown"]
    assert md.startswith("# Interview prep: Northwind Technologies Pvt Ltd - Senior GenAI Engineer")
    assert "Rumour" not in md and "—" not in md and "–" not in md


def test_pack_without_posting_or_application():
    doc = P.pack({"now": NOW, "invite": {"id": "t9", "company": "Globex", "schedule": {"start": "2026-12-20T10:00:00Z", "location": "Pune office"}},
                  "profile": {}})
    assert doc["postingSeen"] is False and doc["matchedSkills"] == [] and doc["gapSkills"] == []
    assert "Plan the route" in " ".join(doc["checklist"])
    assert "skill questions are missing" in doc["markdown"]


def test_cli():
    script = str(ROOT / "scripts" / "jobhunt_prep.py")
    out = subprocess.run([sys.executable, script, "plan"], input=json.dumps({"now": NOW, "inbox": [INVITE], "applications": APPS}),
                         capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["due"][0]["threadId"] == "t1"
    bad = subprocess.run([sys.executable, script, "nope"], capture_output=True, text=True)
    assert bad.returncode == 2
