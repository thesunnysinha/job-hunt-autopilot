import json
import subprocess
import sys
from pathlib import Path

import jobhunt.gates as g
import jobhunt_answers as A

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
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
    saved = SAVED + [{"id": "years-python", "question": "Years of experience with python", "skill": "python", "answer": "3", "source": "stated"}]
    profile = {**PROFILE, "skill_years": {}, "facts": {}, "contact": CONTACT}
    out = A.match({"questions": [{"label": "Years of experience in Python programming?"}], "answers": saved, "profile": profile})
    r = out["results"][0]
    assert r["proposal"]["value"] == 3.0 and r["match"] == {"via": "answer", "field": "skill_years.python", "id": "years-python", "years": 3.0}
    assert out["skill_years"]["python"] == 3.0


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
    assert A.ready({"answers": answers, "applications": apps}) == {"retry": ["c"], "profile_patch": {"yearRounding": "up"}, "reask": []}


def test_stated_skill_years_above_total_are_capped_at_total():
    p = {**PROFILE, "skill_years": {"python": 5}, "year_rounding": "nearest"}
    prop = {"question": "Years in Python", "kind": "years", "topic": "skill", "skill": "python", "source": "stated"}
    assert not g.answer_gate(g.AnswerInput(profile=p, proposal={**prop, "value": 5})).allow
    assert g.answer_gate(g.AnswerInput(profile=p, proposal={**prop, "value": 3.6})).allow
    assert g.answer_gate(g.AnswerInput(profile=p, proposal={**prop, "value": 4, "whole_number": True})).allow
    r = A.match({"questions": [{"label": "Years of experience in Python?"}], "answers": [], "profile": {**p, "facts": {}}})["results"][0]
    assert r["proposal"]["value"] == 3.6 and r["match"]["field"] == "total_exp"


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


def test_years_answer_written_with_its_unit_is_used_and_passes_the_gate():
    saved = SAVED + [{"id": "rust-years", "question": "Years of Rust", "skill": "rust", "answer": "2 years"}]
    out = run([{"label": "Years of experience in Rust?"}], saved=saved)
    r = out["results"][0]
    assert r["category"] == "skill_years" and r["proposal"]["value"] == 2.0
    assert out["skill_years"]["rust"] == 2.0 and gate(r, out).allow


def test_years_value_reads_one_number_only():
    assert A.years_value("4 years") == 4.0 and A.years_value("3.5 yrs") == 3.5 and A.years_value(2) == 2.0
    for v in ("4+", "2-3 years", "6 months", "", None, True):
        assert A.years_value(v) is None, v


def test_found_option_label_does_not_replace_the_resume_number():
    saved = [{"id": "src-skill-years-python", "skill": "python", "kind": "years", "answer": "4 Years", "foundIn": "resume"}]
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.6}}}}
    assert A.skill_years_known(profile, saved)["python"] == (3.6, "resume")


def test_unreadable_years_answer_is_asked_again_and_not_retried():
    saved = [{"id": "years-rust", "skill": "rust", "kind": "years", "answer": "4+"}]
    gaps = A.gaps({"answers": saved, "now": "2026-12-14T10:00:00Z",
                   "jobs": [{"key": "j1", "denied": [{"question": "Years of Rust", "reason": "no stated years for this skill", "skill": "rust"}]}]})
    assert gaps["reuse"] == [] and gaps["waiting"] == {"j1": ["years-rust"]}
    out = A.ready({"answers": saved, "applications": [{"id": "j1", "status": "blocked", "waitingOn": ["years-rust"]}]})
    assert out["retry"] == [] and [x["id"] for x in out["reask"]] == ["years-rust"]


def test_years_from_the_resume_are_saved_as_the_figure_and_user_edits_win():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.6}}}}
    out = A.match({"questions": [{"label": "Years of experience in Python?", "options": ["1 Year", "2 Years", "3 Years", "4 Years"]}],
                   "answers": [], "profile": profile})
    assert out["found"][0]["answer"] == "3.6"
    edited = [{"id": "src-skill-years-python", "skill": "python", "answer": "5", "factValue": "3.6", "foundIn": "resume"}]
    assert A.skill_years_known(profile, edited)["python"][0] == 5.0
    no_source = {**PROFILE, "skill_years": {}}
    assert A.skill_years_known(no_source, [{"id": "x", "skill": "python", "answer": "4 Years", "foundIn": "resume"}])["python"][0] == 4.0


def test_years_value_forms():
    assert A.years_value("4 years.") == 4.0 and A.years_value("4 year(s)") == 4.0 and A.years_value(".5") == 0.5
    assert A.years_value("+4") is None and A.years_value("4+") is None


def test_resume_update_takes_effect_and_user_edits_with_units_win():
    # Kept under total experience (3.6), since skill years never go above it.
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.2}}}}
    saved = {"id": "src-skill-years-python", "skill": "python", "answer": "3", "factValue": "3", "foundIn": "resume"}
    assert A.skill_years_known(profile, [saved])["python"] == (3.2, "resume")
    out = A.match({"questions": [{"label": "Years of experience in Python?"}], "answers": [saved], "profile": profile})
    assert out["found"][0]["answer"] == "3.2" and out["found"][0]["factValue"] == "3.2"
    for edit in ("5 years", "5", "5 yrs"):
        assert A.skill_years_known(profile, [{**saved, "answer": edit}])["python"][0] == 5.0, edit


def test_years_question_is_asked_as_one_number_and_bad_rounding_is_asked_again():
    saved = [{"id": "years-java", "skill": "java", "kind": "years", "answer": "", "pending": True, "options": ["0-2 Years", "3-5 Years"]}]
    out = A.gaps({"answers": saved, "now": "2026-12-14T10:00:00Z",
                  "jobs": [{"key": "j1", "denied": [{"question": "Years of Java", "reason": "no stated years for this skill", "skill": "java"}]}]})
    assert out["writes"][0]["doc"]["options"] == []
    bad = [{"id": "year-rounding", "answer": "round it", "profileField": "yearRounding"}]
    r = A.ready({"answers": bad, "applications": [{"id": "a", "status": "blocked", "waitingOn": ["year-rounding"]}]})
    assert r["retry"] == [] and [x["id"] for x in r["reask"]] == ["year-rounding"]
    again = A.gaps({"answers": [{**bad[0], "pending": True, "options": []}], "now": "2026-12-14T10:00:00Z",
                    "jobs": [{"key": "a", "denied": [{"question": "Total years", "reason": "form needs a whole number but 3.8 has decimals and no rounding rule is saved"}]}]})
    assert again["writes"][0]["doc"]["options"] == ["nearest", "up", "down"]


def test_old_found_entry_without_figure_gives_way_to_the_page():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.6}}}}
    old = {"id": "src-skill-years-python", "skill": "python", "answer": "4", "foundIn": "resume"}
    assert A.skill_years_known(profile, [old])["python"] == (3.6, "resume")


def test_null_answer_is_not_given():
    assert A.answered({"id": "x", "answer": None}) is False
    for empty in (None, "", "  "):
        r = A.ready({"answers": [{"id": "x", "answer": empty}], "applications": [{"id": "a", "status": "blocked", "waitingOn": ["x"]}]})
        # Not given, and not left waiting with nothing asking: it is asked again.
        assert r["retry"] == [] and r["reask"] == [{"id": "x", "merge": {"pending": True}}]
    # One already waiting on the user is not asked twice.
    r = A.ready({"answers": [{"id": "x", "answer": "", "pending": True}], "applications": [{"id": "a", "status": "blocked", "waitingOn": ["x"]}]})
    assert r["reask"] == []


def test_reask_says_what_to_merge_and_gives_rounding_its_choices_back():
    answers = [{"id": "year-rounding", "answer": "round it", "profileField": "yearRounding", "options": []},
               {"id": "years-java", "skill": "java", "answer": "4+", "options": ["3-5 Years"]}]
    r = A.ready({"answers": answers, "applications": [{"id": "a", "status": "blocked", "waitingOn": ["year-rounding", "years-java"]}]})
    assert r["reask"] == [{"id": "year-rounding", "merge": {"pending": True, "options": ["nearest", "up", "down"]}},
                          {"id": "years-java", "merge": {"pending": True, "options": []}}]


def test_unreadable_user_edit_of_a_found_answer_is_asked_not_replaced():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.2}}}}
    found = {"id": "src-skill-years-python", "skill": "python", "answer": "3.2", "factValue": "3.2", "foundIn": "resume"}
    # The user changed it to something the hunt cannot read: the page figure must not silently win.
    edited = {**found, "answer": "3+"}
    assert "python" not in A.skill_years_known(profile, [edited])
    out = A.match({"questions": [{"label": "Years of experience in Python?"}], "answers": [edited], "profile": profile})
    assert out["results"][0]["needs"] == "answer" and out["found"] == []
    # Unchanged, it still follows the page.
    assert A.skill_years_known(profile, [found])["python"] == (3.2, "resume")


def test_old_found_entry_far_from_the_page_is_kept_as_the_users_edit():
    # Older versions saved the option picked for the figure (within a year of it) and no figure; anything further
    # away is an edit the user made, so it is kept.
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 1.5}}}}
    old = {"id": "src-skill-years-python", "skill": "python", "answer": "3", "foundIn": "resume"}
    assert A.skill_years_known(profile, [old])["python"][0] == 3.0
    assert A.skill_years_known(profile, [{**old, "answer": "2"}])["python"] == (1.5, "resume")


def test_unreadable_found_edit_never_drops_the_users_own_answer_for_the_skill():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.2}}}}
    mine = {"id": "years-python", "skill": "python", "answer": "5"}
    edited = {"id": "src-skill-years-python", "skill": "python", "answer": "3+", "factValue": "3.2", "foundIn": "resume"}
    assert A.skill_years_known(profile, [mine, edited])["python"] == (5.0, "answer:years-python")
    assert A.skill_years_known(profile, [edited, mine])["python"] == (5.0, "answer:years-python")


def test_old_found_entry_within_a_year_gives_way_to_the_page_and_is_saved_again():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3.6}}}}
    # Older versions saved the whole-year option for the figure ("3" for 3.6) and no figure.
    old = {"id": "src-skill-years-python", "skill": "python", "answer": "3", "foundIn": "resume"}
    assert A.skill_years_known(profile, [old])["python"] == (3.6, "resume")
    out = A.match({"questions": [{"label": "Years of experience in Python?"}], "answers": [old], "profile": profile})
    # Saved again with the figure, so a later resume update still takes effect.
    assert out["found"][0]["factValue"] == "3.6"


def test_user_edit_on_the_panel_is_kept_even_when_it_equals_the_saved_figure():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 4.5}}}}
    edited = {"id": "src-skill-years-python", "skill": "python", "answer": "3.2", "factValue": "3.2", "foundIn": "resume", "userEdited": True}
    assert A.skill_years_known(profile, [edited])["python"] == (3.2, "answer:src-skill-years-python")


def test_unreadable_own_years_answer_is_asked_not_answered_from_the_page():
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {"python": 3}}}}
    mine = {"id": "years-python", "skill": "python", "answer": "4+"}
    assert "python" not in A.skill_years_known(profile, [mine])
    out = A.match({"questions": [{"label": "Years of experience in Python?"}], "answers": [mine], "profile": profile})
    assert out["results"][0]["needs"] == "answer"
    # An unreadable profile value does the same.
    assert "python" not in A.skill_years_known({**profile, "skill_years": {"python": "4+"}}, [])


def test_job_waiting_on_a_removed_answer_is_retried():
    r = A.ready({"answers": [], "applications": [{"id": "a", "status": "blocked", "waitingOn": ["notice-period"]}]})
    assert r["retry"] == ["a"] and r["reask"] == []


def test_found_entries_never_override_the_users_own_answer_in_any_order():
    # The page no longer states python, and an older found entry is still saved.
    profile = {**PROFILE, "skill_years": {}, "source_facts": {"resume": {"skill_years": {}}}}
    mine = {"id": "years-python", "skill": "python", "answer": "5"}
    stale = {"id": "src-skill-years-python", "skill": "python", "answer": "3.6", "foundIn": "resume"}
    assert A.skill_years_known(profile, [mine, stale])["python"][0] == 5.0
    assert A.skill_years_known(profile, [stale, mine])["python"][0] == 5.0
    # Alone, the found entry is still used.
    assert A.skill_years_known(profile, [stale])["python"][0] == 3.6


def test_trailing_dot_is_not_read_as_years():
    assert A.years_value("4.") is None and A.years_value("4. years") is None
    assert A.years_value("4.5") == 4.5 and A.years_value(".5") == 0.5


def test_null_answer_still_gets_a_draft():
    out = A.drafts({"answers": [{"id": "why-us", "question": "Why do you want to join us?", "answer": None, "pending": False}],
                    "now": "2026-12-18T00:00:00Z",
                    "drafts": [{"id": "why-us", "question": "Why do you want to join us?", "text": "I build agent systems and your team ships them.", "from": ["resume"]}]})
    assert out["skipped"] == [] and out["writes"][0]["id"] == "why-us"
