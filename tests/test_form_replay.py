"""Offline replay of saved application forms: scan, answer bank and answer gate, with no browser."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
sys.path.insert(0, str(ROOT / "scripts"))
import jobhunt_formscan as F  # noqa: E402

FORMS = ROOT.parent / "tests" / "fixtures" / "forms"
PROFILE = json.loads((FORMS / "profile.json").read_text())
CASES = sorted(p.stem for p in FORMS.glob("*.html"))


def replay(name):
    return F.replay({**PROFILE, "html": (FORMS / f"{name}.html").read_text()})


@pytest.mark.parametrize("name", CASES)
def test_replay_matches_saved_result(name):
    got = replay(name)
    expected = FORMS / f"{name}.expected.json"
    if os.environ.get("JOBHUNT_UPDATE_GOLDEN") == "1":
        expected.write_text(json.dumps(got, indent=2, ensure_ascii=False) + "\n")
    assert got == json.loads(expected.read_text())


def by_label(out):
    return {q["label"]: q for q in out["questions"]}


def test_naukri_chat_questions():
    q = by_label(replay("naukri-chatbot-notice"))["What is your notice period?"]
    assert q["type"] == "radio" and q["value"] == "2 Months" and q["gate"] == "allow"  # 45 days: the next longer option
    q = by_label(replay("naukri-chatbot-years"))["How many years of experience do you have in LangGraph?"]
    assert q["category"] == "skill_years" and q["value"] == 1.5 and q["gate"] == "allow"


def test_instahyre_modal():
    out = replay("instahyre-apply")
    q = by_label(out)
    assert q["Expected CTC (in lakhs per annum)"]["value"] == 28 and q["Notice period"]["value"] == "60 days"
    assert q["Why are you interested in this role?"]["gate"] == "allow"
    assert q["I agree to share my profile with the employer"]["needs"] == "user"
    assert "job_id" not in json.dumps(out) and out["summary"]["would_submit"] is False


def test_workday_application_questions():
    out = replay("workday-application-questions")
    q = by_label(out)
    assert [x["label"] for x in out["questions"]][:2] == ["First Name", "Last Name"]
    assert q["Are you legally authorized to work in India?"]["value"] == "Yes"
    assert q["Will you now or in the future require visa sponsorship?"]["needs"] == "answer"  # pending answer: never guessed
    assert q["Gender"]["value"] == "I do not wish to answer"
    assert q["Upload Resume"]["needs"] == "upload"
    assert "Internal reference" not in q  # hidden step
    assert out["summary"]["blocking"] == ["Will you now or in the future require visa sponsorship?",
                                          "I have read and agree to the terms and conditions"]


def test_scan_label_sources():
    html = """<form>
      <fieldset><legend>Willing to relocate? *</legend>
        <label><input type="radio" name="rel" value="y"> Yes</label><label><input type="radio" name="rel" value="n"> No</label></fieldset>
      <span id="lab">Years with Python</span><input aria-labelledby="lab" type="number">
      <input aria-label="City" required>
      <input placeholder="LinkedIn profile URL">
      <div role="radiogroup" aria-label="Open to night shifts?"><div role="radio">Yes</div><div role="radio">No</div></div>
      <p>Anything else?</p><textarea></textarea>
      <input type="hidden" name="t"><input type="submit" value="Go"><div hidden><input aria-label="Secret"></div>
    </form>"""
    qs = F.scan(html)["questions"]
    assert [(q["label"], q["type"], q["required"]) for q in qs] == [
        ("Willing to relocate?", "radio", True), ("Years with Python", "number", False), ("City", "text", True),
        ("LinkedIn profile URL", "text", False), ("Open to night shifts?", "radio", False), ("Anything else?", "textarea", False)]
    assert qs[0]["options"] == ["Yes", "No"] and qs[4]["options"] == ["Yes", "No"]


def test_bad_profile_is_a_deny_not_a_pass():
    out = F.replay({"html": '<label for="x">Total years of experience</label><input id="x" required>',
                    "profile": {"total_exp": -1}, "answers": []})
    assert out["questions"][0]["gate"] == "deny" and out["summary"]["would_submit"] is False


def test_cli():
    script = str(ROOT / "scripts" / "jobhunt_formscan.py")
    html = (FORMS / "naukri-chatbot-notice.html").read_text()
    r = subprocess.run([sys.executable, script, "scan"], input=html, capture_output=True, text=True)
    assert json.loads(r.stdout)["questions"][0]["label"] == "What is your notice period?"
    r = subprocess.run([sys.executable, script, "replay"], input=json.dumps({**PROFILE, "html": html}), capture_output=True, text=True)
    assert r.returncode == 0 and json.loads(r.stdout)["summary"]["would_submit"] is True
    assert subprocess.run([sys.executable, script, "replay"], input="[]", capture_output=True, text=True).returncode == 2
