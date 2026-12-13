import json
import subprocess
import sys
from pathlib import Path

import jobhunt.gates as g
import jobhunt_answers as A

ROOT = Path(__file__).resolve().parents[1]
PROFILE = dict(total_exp=3.6, skill_years={"python": 3.6, "langgraph": 1.5}, ctc_current=22.9, ctc_expected=28,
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
    profile = {**PROFILE, "facts": {**(facts or {}), **out["facts"]}, "skill_years": {**PROFILE["skill_years"], **out.get("skill_years", {})}}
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
               {"label": "Anything else to share?"}, {"label": "Which team would you like to join?", "required": True}])
    assert [r["needs"] for r in out["results"]] == ["draft", "skip", "answer"]
    assert out["results"][0]["category"] == "open_ended" and out["results"][0]["proposal"] is None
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
    assert vals == ["Asha", 3.6, "3-5", "21 - 24 LPA", "60 Days", 28]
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


SOURCE = {"resume": {"degrees": ["B.Tech in Computer Science"], "employers": [
    {"name": "Northwind Labs Pvt Ltd", "title": "AI Engineer", "current": True}, {"name": "Contoso", "title": "Backend Engineer"}],
    "skill_years": {"Kubernetes": 2}},
    "linkedin": {"skill_years": {"LangChain": 1.5, "Kubernetes": 9}}}


def run_src(questions, saved=SAVED):
    profile = {**PROFILE, "facts": {}, "contact": CONTACT, "source_facts": SOURCE}
    return A.match({"questions": questions, "answers": saved, "profile": profile})


def test_resume_then_linkedin_answer_missing_facts_with_their_source():
    out = run_src([
        {"label": "Do you have a bachelor's degree?", "options": ["Yes", "No"]},
        {"label": "Do you have a Master's degree?", "options": ["Yes", "No"]},
        {"label": "Have you previously worked at Northwind Labs?", "options": ["Yes", "No"]},
        {"label": "Have you worked for Fabrikam before?", "options": ["Yes", "No"]},
        {"label": "Current company"},
        {"label": "Current designation"},
        {"label": "Years of experience in Kubernetes?"},
        {"label": "How many years of experience with LangChain?"},
    ])
    r = out["results"]
    assert [x["proposal"]["value"] for x in r] == ["Yes", "No", "Yes", "No", "Northwind Labs Pvt Ltd", "AI Engineer", 2.0, 1.5]
    assert [x["match"]["via"] for x in r] == ["resume"] * 7 + ["linkedin"]
    for x in r:
        assert gate(x, out).allow, x
    found = {f["factKey"]: f for f in out["found"]}
    assert found["has_bachelors"]["foundIn"] == "resume" and found["has_bachelors"]["pending"] is False
    assert found["skill_years.langchain"]["skill"] == "langchain" and found["skill_years.langchain"]["foundIn"] == "linkedin"


def test_found_answers_are_reused_next_time_and_reworded_skills_share_one_answer():
    saved = SAVED + [{"id": "years-python", "question": "Years of experience with python", "skill": "python", "answer": "4", "source": "stated"}]
    profile = {**PROFILE, "skill_years": {}, "facts": {}, "contact": CONTACT}
    out = A.match({"questions": [{"label": "Years of experience in Python programming?"}], "answers": saved, "profile": profile})
    r = out["results"][0]
    assert r["proposal"]["value"] == 4.0 and r["match"] == {"via": "answer", "field": "skill_years.python", "id": "years-python"}
    assert out["skill_years"]["python"] == 4.0


def test_nothing_is_guessed_when_sources_are_silent():
    out = run_src([{"label": "Do you need visa sponsorship?", "options": ["Yes", "No"], "required": True}, {"label": "Years of experience in Rust?"}], saved=[])
    assert [x["needs"] for x in out["results"]] == ["answer", "answer"] and out["found"] == []


def test_gaps_ask_once_per_fact_and_ready_retries_waiting_jobs():
    d = {"now": "2026-12-13T20:00:00Z", "answers": [{"id": "visa", "question": "Do you need visa sponsorship?", "answer": "", "pending": True, "jobs": ["a|x"]}],
         "jobs": [
             {"key": "b|y", "needs": [{"label": "Years of experience in Python?", "skill": "Python programming"},
                                      {"label": "Will you need visa sponsorship?", "options": ["Yes", "No"]}]},
             {"key": "c|z", "needs": [{"label": "How many years have you used python?", "skill": "python"}],
              "denied": [{"question": "Total years", "reason": "form needs a whole number but 3.8 has decimals and no rounding rule is saved"}]}]}
    out = A.gaps(d)
    ids = {w["id"]: w["doc"] for w in out["writes"]}
    assert set(ids) == {"years-python", "visa", "year-rounding"}
    assert ids["years-python"]["jobs"] == ["b|y", "c|z"] and ids["years-python"]["pending"] is True
    assert ids["visa"]["jobs"] == ["a|x", "b|y"] and "Will you need visa sponsorship?" in ids["visa"]["aliases"]
    assert out["waiting"] == {"b|y": ["years-python", "visa"], "c|z": ["years-python", "year-rounding"]}
    answers = [{"id": "years-python", "answer": "4", "pending": False}, {"id": "visa", "answer": "", "pending": True},
               {"id": "year-rounding", "answer": "Up", "pending": False}]
    apps = [{"id": "b", "status": "blocked", "waitingOn": ["years-python", "visa"]},
            {"id": "c", "status": "blocked", "waitingOn": ["years-python", "year-rounding"]},
            {"id": "d", "status": "applied", "waitingOn": ["years-python"]}]
    assert A.ready({"answers": answers, "applications": apps}) == {"retry": ["c"], "profile_patch": {"yearRounding": "up"}}


def test_stated_skill_years_above_total_are_the_users_word():
    p = {**PROFILE, "skill_years": {"python": 5}, "year_rounding": "nearest"}
    ok = g.answer_gate(g.AnswerInput(profile=p, proposal={"question": "Years in Python", "kind": "years", "topic": "skill", "skill": "python", "value": 5, "source": "stated"}))
    assert ok.allow and any("above total" in f for f in ok.flags)
    whole = g.answer_gate(g.AnswerInput(profile=p, proposal={"question": "Years in Python", "kind": "years", "topic": "skill", "skill": "python", "value": 5, "source": "stated", "whole_number": True}))
    assert whole.allow
    bad = g.answer_gate(g.AnswerInput(profile=p, proposal={"question": "Years in Go", "kind": "years", "topic": "skill", "skill": "go", "value": 5, "source": "estimate"}))
    assert not bad.allow


def test_written_answers_are_drafted_for_approval_and_only_used_once_approved():
    q = {"label": "Tell us about the hardest problem you solved with LLM agents", "type": "textarea", "required": True}
    first = run([q], saved=[])
    assert first["results"][0]["needs"] == "draft"
    g1 = A.gaps({"answers": [], "now": "2026-12-13T10:00:00Z", "jobs": [{"key": "portone", "needs": first["results"]}]})
    aid = g1["writes"][0]["id"]
    assert g1["writes"][0]["doc"]["kind"] == "essay" and g1["waiting"] == {"portone": [aid]}
    bank = [{"id": aid, **g1["writes"][0]["doc"]}]
    text = "At my current company I built a multi-agent support flow and cut wrong tool calls with an eval set."
    bad = A.drafts({"answers": bank, "drafts": [{"question": q["label"], "text": text, "from": ["guess"]},
                                                {"question": q["label"], "text": "too short", "from": ["resume"]}]})
    assert bad["writes"] == [] and len(bad["skipped"]) == 2
    d = A.drafts({"answers": bank, "now": "2026-12-13T10:01:00Z",
                  "drafts": [{"question": q["label"], "text": text, "from": ["resume", "linkedin"]}]})
    doc = d["writes"][0]["doc"]
    assert d["writes"][0]["id"] == aid and doc["draft"] == text and doc["answer"] == "" and doc["pending"] is True
    assert doc["draftFrom"] == ["resume", "linkedin"] and doc["jobs"] == ["portone"]
    bank = [{"id": aid, **doc}]
    assert run([q], saved=bank)["results"][0]["needs"] == "draft"  # a draft is never typed before approval
    again = A.drafts({"answers": bank, "drafts": [{"question": q["label"], "text": text + " Again.", "from": ["resume"]}]})
    assert again["writes"] == [] and "already waiting" in again["skipped"][0]["why"]
    approved = [{**bank[0], "answer": text + " I own the evals.", "pending": False}]
    out = run([q], saved=approved)
    r = out["results"][0]
    assert r["proposal"]["value"] == text + " I own the evals." and gate(r, out).allow
    assert A.ready({"answers": approved, "applications": [{"id": "portone", "status": "blocked", "waitingOn": [aid]}]})["retry"] == ["portone"]
    assert A.drafts({"answers": approved, "drafts": [{"question": q["label"], "text": text, "from": ["resume"]}]})["writes"] == []


def test_choice_questions_are_never_drafted():
    out = run([{"label": "How did you hear about this role?", "required": True},
               {"label": "Describe your notice", "options": ["Immediate", "30 days"], "required": True}], saved=[])
    assert [r["category"] for r in out["results"]] != ["open_ended", "open_ended"]
    assert out["results"][0]["needs"] == "answer"


def test_skill_years_are_never_answered_with_the_total():
    out = run([{"label": "How many years of Kubernetes experience do you have?"},
               {"label": "How many years of hands-on LangGraph experience?"},
               {"label": "Years of relevant experience?"},
               {"label": "Total Experience (in years)"},
               {"label": "How many years of work experience do you have?"}])
    k8s, lg, relevant, total, work = out["results"]
    assert k8s["category"] == "skill_years" and k8s["needs"] == "answer" and k8s["proposal"] is None
    assert lg["proposal"]["topic"] == "skill" and lg["proposal"]["value"] == 1.5
    assert relevant["needs"] == "answer" and relevant["proposal"] is None
    for r in (total, work):
        assert r["proposal"]["topic"] == "total_exp" and r["proposal"]["value"] == 3.6
        assert gate(r, out).allow


def test_gate_refuses_the_total_for_a_skill_question_and_reads_units():
    prof = {**PROFILE, "facts": {}}
    def check(question, value, topic="total_exp", skill=None):
        return g.answer_gate(g.AnswerInput(profile=prof, proposal={"question": question, "kind": "years", "topic": topic,
                                                                   "skill": skill, "value": value, "source": "stated"}))
    assert not check("How many years of Kubernetes experience?", 3.6).allow
    assert not check("Years of experience with Python?", 3.6).allow
    assert check("Total years of experience", "3.6 years").allow
    assert check("Years of experience with Python?", "3 yrs", topic="skill", skill="python").allow
    pay = g.answer_gate(g.AnswerInput(profile=prof, proposal={"question": "Current CTC", "kind": "money", "topic": "ctc_current",
                                                              "value": "LPA 22.9", "source": "stated"}))
    assert pay.allow


def test_total_wordings_still_get_the_total():
    labels = ["Experience (in years)", "Total Exp (Years)", "How many years of experience do you have in total?",
              "Years of IT experience", "Based on your resume, how many years of experience do you have?",
              "How many years of experience do you have? Please answer in whole numbers", "Years of total work experience",
              "How many years of full-time work experience?"]
    out = run([{"label": l} for l in labels])
    for r in out["results"]:
        assert r["proposal"] and r["proposal"]["topic"] == "total_exp", r
        assert gate(r, out).allow, r


def test_the_skill_named_before_experience_wins():
    out = run([{"label": "How many years of Python experience in a production environment?"},
               {"label": "How many years of hands-on LangGraph experience in total?"}])
    py, lg = out["results"]
    assert py["proposal"]["skill"] == "python" and py["proposal"]["value"] == 3.6
    assert lg["proposal"]["skill"] == "langgraph" and lg["proposal"]["value"] == 1.5


def test_an_answered_unscoped_years_question_is_reused_not_asked_again():
    saved = SAVED + [{"id": "years-of-relevant-experience", "question": "Years of relevant experience?", "answer": "2"}]
    r = run([{"label": "Years of relevant experience?"}], saved=saved)["results"][0]
    assert r["needs"] is None and r["proposal"]["value"] == "2" and r["proposal"]["kind"] == "years"
    asked = run([{"label": "Years of relevant experience?"}])["results"][0]
    assert asked["needs"] == "answer" and asked["kind"] == "years"


def test_a_total_refused_for_a_skill_question_becomes_one_pending_answer():
    out = A.gaps({"answers": [], "now": "2026-12-13T00:00:00Z", "jobs": [
        {"key": "j1", "denied": [{"question": "How many years of Kubernetes experience?",
                                  "reason": "the question asks for years in one skill or area, not total experience: the total is not an answer to it"}]},
        {"key": "j2", "denied": [{"question": "Years of relevant experience?",
                                  "reason": "the question asks for years in one skill or area, not total experience: the total is not an answer to it"}]}]})
    ids = {w["id"]: w["doc"] for w in out["writes"]}
    assert ids["years-kubernetes"]["kind"] == "years" and ids["years-of-relevant-experience"]["kind"] == "years"
    assert out["waiting"] == {"j1": ["years-kubernetes"], "j2": ["years-of-relevant-experience"]}


def test_a_skills_saved_years_are_not_reused_for_an_unscoped_question():
    saved = SAVED + [{"id": "years-kubernetes", "question": "Years of experience with kubernetes", "answer": "2", "skill": "kubernetes"},
                     {"id": "years-of-relevant-experience", "question": "Years of relevant experience?", "answer": "2"}]
    r = run([{"label": "Years of relevant experience in this role?"}], saved=saved)["results"][0]
    assert r["needs"] == "answer" and r["proposal"] is None


def test_a_saved_range_option_passes_the_gate_and_a_misfit_is_asked_again():
    saved = SAVED + [{"id": "years-of-relevant-experience", "question": "Years of relevant experience?", "answer": "2 years"}]
    q = {"label": "Years of relevant experience?", "options": ["0-1", "1-3", "3-5"]}
    out = run([q], saved=saved)
    r = out["results"][0]
    assert r["proposal"]["value"] == "1-3", r
    assert gate(r, out).allow
    bad = SAVED + [{"id": "years-of-relevant-experience", "question": "Years of relevant experience?", "answer": "3+"}]
    r2 = run([q], saved=bad)["results"][0]
    assert r2["needs"] == "answer" and r2["proposal"] is None
    redo = A.gaps({"answers": bad, "now": "2026-12-13T00:00:00Z",
                   "jobs": [{"key": "j1", "needs": [{"label": q["label"], "kind": "years", "options": q["options"]}]}]})
    assert redo["reuse"] == [] and redo["waiting"] == {"j1": ["years-of-relevant-experience"]}


def test_dotted_and_framed_total_wordings_are_total_questions():
    from jobhunt.questions import is_total_experience_question as total
    for q in ["Total Exp.", "Total experience (yrs.)", "Years of experience in IT", "Years of experience in the software industry",
              "Please enter your total years of experience", "How many years of experience do you possess?",
              "Total experience (please answer in whole numbers): ", "Experience in total"]:
        assert total(q), q
    for q in ["Years of relevant experience?", "Years of experience in Kafka", "Exp. with Docker"]:
        assert not total(q), q


def test_an_instruction_clause_does_not_wipe_the_skill():
    from jobhunt.questions import strip_noise
    assert "kafka" in strip_noise("Please answer in whole numbers: years of Kafka experience").lower()


def test_gate_reads_a_days_notice_value():
    from jobhunt.gates.answer import _num
    assert _num("45 days", "notice") == 45
