import json
import subprocess
import sys
from pathlib import Path

import jobhunt.gates as g
import jobhunt_answers as A

ROOT = Path(__file__).resolve().parents[1]
PROFILE = dict(total_exp=3.8, skill_years={"python": 3.8, "langgraph": 1.5}, ctc_current=22.27, ctc_expected=28,
               notice_days=45, locations=["Bengaluru"], facts={})
CONTACT = {"first_name": "Asha", "last_name": "Rao", "email": "asha@example.com", "city": "Bengaluru"}
SAVED = [
    {"id": "office-5-days", "question": "Are you comfortable working from office 5 days a week?", "answer": "Yes"},
    {"id": "why-genai", "question": "Why are you interested in GenAI?", "answer": "I build agents every day."},
    {"id": "visa", "question": "Do you need visa sponsorship?", "answer": "", "pending": True},
]


def run(questions, saved=SAVED, facts=None):
    profile = {**PROFILE, "facts": dict(facts or {}), "contact": CONTACT}
    return A.match({"questions": questions, "answers": saved, "profile": profile})


def gate(result, out, facts=None):
    profile = {**PROFILE, "facts": {**(facts or {}), **out["facts"]}}
    return g.answer_gate(g.AnswerInput(profile=profile, proposal=result["proposal"]))


def test_reworded_question_reuses_saved_answer_and_passes_gate():
    out = run([{"label": "Can you work from the office 5 days a week?", "options": ["Yes", "No"], "required": True}])
    r = out["results"][0]
    assert r["proposal"]["value"] == "Yes" and r["match"]["id"] == "office-5-days"
    assert gate(r, out).allow


def test_option_wording_maps_to_saved_answer():
    out = run([{"label": "Are you comfortable working from office 5 days a week?",
                "options": ["Yes, I am", "No, I am not"]}])
    r = out["results"][0]
    assert r["proposal"]["value"] == "Yes, I am" and r["match"]["saved"] == "Yes"
    assert gate(r, out).allow


def test_alias_and_pending_answers():
    saved = SAVED + [{"id": "relocate", "question": "Willing to relocate?", "answer": "No",
                      "aliases": ["Are you open to moving cities for this job?"]}]
    out = run([{"label": "Are you open to moving cities for this job?", "options": ["Yes", "No"]},
               {"label": "Will you require visa sponsorship?", "options": ["Yes", "No"], "required": True}], saved)
    assert out["results"][0]["match"]["id"] == "relocate"
    assert out["results"][1]["needs"] == "answer" and out["needs_answer"] == ["Will you require visa sponsorship?"]


def test_no_match_is_never_invented():
    out = run([{"label": "Describe your favourite open source project", "required": True},
               {"label": "Anything else to share?"}])
    assert [r["needs"] for r in out["results"]] == ["answer", "skip"]
    assert out["answered"] == 0


def test_profile_topics_pass_the_gate():
    qs = [{"label": "First name", "required": True},
          {"label": "How many years of experience do you have with Python?"},
          {"label": "Total years of experience", "options": ["0-2", "3-5", "6+"]},
          {"label": "Current CTC", "options": ["18 - 21 LPA", "21 - 24 LPA", "24 - 27 LPA"]},
          {"label": "Notice period", "options": ["Immediate", "30 Days", "60 Days"]},
          {"label": "Expected CTC (LPA)"}]
    out = run(qs)
    vals = [r["proposal"]["value"] for r in out["results"]]
    assert vals == ["Asha", 3.8, "3-5", "21 - 24 LPA", "60 Days", 28]
    for r in out["results"]:
        assert gate(r, out).allow, r


def test_unknown_skill_years_are_asked():
    r = run([{"label": "Years of experience in Rust?"}])["results"][0]
    assert r["category"] == "skill_years" and r["needs"] == "answer" and r["proposal"] is None


def test_users_own_steps_are_never_filled():
    qs = [{"label": "Password", "type": "password"}, {"label": "Enter the OTP sent to your phone"},
          {"label": "PAN number"}, {"label": "I agree to the privacy policy", "type": "checkbox"},
          {"label": "I certify that the information above is true and correct"}]
    out = run(qs)
    assert all(r["needs"] == "user" and r["proposal"] is None for r in out["results"])
    assert len(out["users_step"]) == 5


def test_self_identification_only_on_users_word():
    q = [{"label": "Gender", "options": ["Male", "Female", "Decline to self-identify"], "required": True}]
    assert run(q)["results"][0]["needs"] == "answer"
    out = run(q, facts={"self_identification": "decline"})
    r = out["results"][0]
    assert r["proposal"]["value"] == "Decline to self-identify"
    assert gate(r, out, {"self_identification": "decline"}).allow


def test_pick_option_layers():
    assert A.pick_option("yes", ["Yes", "No"]) == "Yes"
    assert A.pick_option("Yes", ["Yes, I can", "No, I can't"]) == "Yes, I can"
    assert A.pick_option("Bengaluru", ["Bengaluru, Karnataka", "Pune"]) == "Bengaluru, Karnataka"
    assert A.pick_option("Yes", ["Yes - full time", "Yes - part time", "No"]) is None
    assert A.pick_option("Maybe", ["Yes", "No"]) is None


def test_cli():
    script = ROOT / "scripts" / "jobhunt_answers.py"
    p = subprocess.run([sys.executable, str(script), "match"], input=json.dumps({"questions": [{"label": "Email"}],
                       "profile": {"contact": CONTACT}}), capture_output=True, text=True)
    assert p.returncode == 0 and json.loads(p.stdout)["results"][0]["proposal"]["value"] == "asha@example.com"
    bad = subprocess.run([sys.executable, str(script), "match"], input="{", capture_output=True, text=True)
    assert bad.returncode == 2


def test_a_swapped_key_word_is_a_different_question():
    from jobhunt_answers import similarity
    assert similarity("Are you authorized to work in India?", "Are you authorized to work in the US?") < 0.6
    assert similarity("Years of experience with Python", "Years of experience with Java") < 0.6
    assert similarity("Do you require visa sponsorship for the UK?", "Do you require visa sponsorship for the US?") < 0.6
    assert similarity("Notice period", "What is your notice period?") >= 0.6
