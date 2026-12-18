"""One rule for years in a named skill: never above total experience, AI skills from the AI experience field,
and no years at all for a skill the user never stated. All values here are made up."""
import jobhunt.gates as g
import jobhunt_answers as A
from jobhunt.skillyears import AI_SKILLS, skill_cap

PROFILE = dict(total_exp=4.2, ai_exp=2.5, skill_years={"python": 6, "docker": 1.5, "llm": 3.5}, notice_days=30,
               locations=["Pune"], facts={})


def gate(**prop):
    base = dict(question="q", kind="years", value=1, source="stated")
    return g.answer_gate(g.AnswerInput(profile=PROFILE, proposal={**base, **prop}))


def match(label, **q):
    return A.match({"questions": [{"label": label, **q}], "answers": [], "profile": PROFILE})["results"][0]


def test_cap_rule():
    assert skill_cap("python", 6, 4.2) == 4.2            # capped at total experience
    assert skill_cap("docker", 1.5, 4.2) == 1.5
    assert skill_cap("rust", None, 4.2) is None           # never stated: no years
    assert skill_cap("genai", None, 4.2, 2.5) == 2.5      # AI skill takes the AI experience field
    assert skill_cap("llm", 3.5, 4.2, 2.5) == 2.5         # and never goes above it
    assert skill_cap("llm", 1.0, 4.2, 2.5) == 1.0
    assert skill_cap("llm", None, 4.2) is None            # no AI field saved: ask
    assert skill_cap("ml", None, 2.0, 2.5) == 2.0         # total still caps the AI field
    assert {"ai", "ml", "llm", "genai"} <= AI_SKILLS


def test_gate_caps_skill_years_at_total():
    assert gate(topic="skill", skill="python", value=4.2).allow
    d = gate(topic="skill", skill="python", value=6)
    assert not d.allow and "4.2" in d.reasons[0]


def test_gate_takes_ai_years_from_ai_field():
    assert gate(topic="skill", skill="genai", value=2.5).allow
    assert not gate(topic="skill", skill="llm", value=3.5).allow
    assert not gate(topic="skill", skill="genai", value=3).allow


def test_gate_gives_no_years_to_a_skill_never_stated():
    assert not gate(topic="skill", skill="rust", value=1).allow
    assert not gate(topic="skill", skill="rust", value=1, source="estimate").allow


def test_gate_never_answers_a_named_skill_with_total():
    d = gate(topic="total_exp", skill="kubernetes", value=4.2)
    assert not d.allow and "kubernetes" in d.reasons[0]
    assert gate(topic="total_exp", value=4.2).allow


def test_gate_whole_number_uses_the_capped_years():
    p = {**PROFILE, "year_rounding": "down"}
    prop = dict(question="q", kind="years", topic="skill", skill="python", value=4, source="stated", whole_number=True)
    assert g.answer_gate(g.AnswerInput(profile=p, proposal=prop)).allow
    assert not g.answer_gate(g.AnswerInput(profile=p, proposal={**prop, "value": 6})).allow


def test_gate_checks_skill_dropdowns_against_the_capped_years():
    opts = ["0-2 years", "2-4 years", "4-6 years", "6+ years"]
    assert gate(topic="skill", skill="python", value="4-6 years", options=opts).allow
    assert not gate(topic="skill", skill="python", value="6+ years", options=opts).allow


def test_matcher_caps_and_reads_the_skill_before_experience():
    r = match("How many years of Python experience do you have?")
    assert r["proposal"]["topic"] == "skill" and r["proposal"]["skill"] == "python" and r["proposal"]["value"] == 4.2
    k = match("How many years of Kubernetes experience do you have?")
    assert k["category"] == "skill_years" and k["needs"] == "answer" and k["proposal"] is None


def test_matcher_uses_ai_field_for_ai_skills():
    r = match("Years of experience in Generative AI?")
    assert r["proposal"]["value"] == 2.5 and r["match"]["field"] == "ai_exp"
    assert match("Years of LLM experience")["proposal"]["value"] == 2.5


def test_matcher_takes_the_skill_the_preparer_named():
    r = match("Relevant experience (years)", skill="Docker")
    assert r["proposal"]["skill"] == "docker" and r["proposal"]["value"] == 1.5
    t = match("Years of experience with our stack", skill="")
    assert t["proposal"]["topic"] == "total_exp" and t["proposal"]["value"] == 4.2


def test_matcher_keeps_total_for_general_wordings():
    for label in ["Total experience in years?", "Years of IT experience", "Years of work experience",
                  "Years of relevant experience", "Total years of experience"]:
        r = match(label)
        assert r["proposal"]["topic"] == "total_exp" and r["proposal"]["value"] == 4.2, label


def test_every_matched_proposal_passes_the_gate():
    for label in ["Years of Python experience", "Years of experience in Generative AI?", "Total experience (years)"]:
        r = match(label)
        assert g.answer_gate(g.AnswerInput(profile=PROFILE, proposal=r["proposal"])).allow, label


def test_skill_named_at_the_start_of_a_short_label():
    assert match("Python experience in years")["proposal"]["skill"] == "python"
    k = match("Kubernetes experience (years)")
    assert k["category"] == "skill_years" and k["needs"] == "answer"
    for label in ["Years of total IT experience", "Years of relevant work experience", "Overall professional experience (years)",
                  "Years of full-time work experience", "Total experience in years?"]:
        assert match(label)["proposal"]["topic"] == "total_exp", label


def test_dropdowns_never_go_above_the_cap():
    r = match("Years of Python experience", options=["1", "2", "3", "4", "5+"])
    assert r["proposal"]["value"] == "4"
    assert g.answer_gate(g.AnswerInput(profile=PROFILE, proposal=r["proposal"])).allow
    assert not gate(topic="skill", skill="python", value="5+", options=["1", "2", "3", "4", "5+"]).allow
    assert not gate(topic="skill", skill="genai", value="3-5", options=["1-2", "3-5"]).allow
    assert gate(topic="skill", skill="genai", value="1-2", options=["1-2", "3-5"]).allow


def test_ai_tools_are_capped_but_never_filled_from_the_ai_field():
    p = {**PROFILE, "skill_years": {"langchain": 4}}
    assert not g.answer_gate(g.AnswerInput(profile=p, proposal=dict(question="q", kind="years", topic="skill", skill="LangChain", value=4, source="stated"))).allow
    assert skill_cap("langchain", 4, 4.2, 2.5) == 2.5
    assert skill_cap("pytorch", None, 4.2, 2.5) is None


def test_gate_reads_skill_names_the_way_the_bank_does():
    assert gate(topic="skill", skill="Machine Learning", value=2).allow
    assert gate(topic="skill", skill="K8s", value=1).allow is False
    assert gate(topic="skill", skill="Python", value=4.2).allow


def test_a_years_proposal_naming_a_skill_follows_the_skill_rule_whatever_its_topic():
    assert not gate(topic="other", skill="rust", value=3, source="estimate").allow
    assert not gate(topic="other", skill="genai", value=3).allow


def test_numbers_stored_as_text_are_read():
    p = {**PROFILE, "total_exp": "4.2", "ai_exp": "2.5"}
    r = A.match({"questions": [{"label": "Years of Python experience"}, {"label": "Years of LLM experience"}], "answers": [], "profile": p})["results"]
    assert [x["proposal"]["value"] for x in r] == [4.2, 2.5]


def test_match_names_the_cap_that_applied():
    p = {**PROFILE, "total_exp": 2.0, "skill_years": {}}
    r = A.match({"questions": [{"label": "Years of GenAI experience"}], "answers": [], "profile": p})["results"][0]
    assert r["proposal"]["value"] == 2.0 and r["match"]["field"] == "total_exp"


def test_form_replay_passes_the_ai_field_to_the_gate():
    import jobhunt_formscan as F
    assert "ai_exp" in F.GATE_FIELDS


def test_labels_that_name_something_else_are_asked_not_given_total():
    for label in ["Kubernetes: years of experience", "Years of experience - Python", "Years of experience building RAG pipelines",
                  "Years of experience as a Data Scientist"]:
        r = match(label)
        assert r["proposal"] is None or r["proposal"]["topic"] == "skill", label
        assert r["proposal"] is None or r["proposal"]["value"] <= 4.2, label
    for label in ["How many years of experience do you have?", "Total years of experience (required)", "Years of experience"]:
        assert match(label)["proposal"]["topic"] == "total_exp", label


def test_an_empty_skill_name_on_a_non_years_field_changes_nothing():
    r = match("Are you willing to relocate?", skill="")
    assert r["proposal"] is None or r["proposal"]["topic"] != "total_exp"


def test_general_words_are_dropped_from_the_skill():
    assert match("How many years of relevant Python experience do you have?")["proposal"]["value"] == 4.2
    assert match("Years of hands-on LLM experience")["proposal"]["value"] == 2.5


def test_gate_treats_a_general_word_as_no_skill():
    assert gate(topic="total_exp", skill="overall", value=4.2).allow
    assert gate(topic="other", skill="IT", value=4.2).allow


def test_gate_and_bank_agree_on_duplicate_keys():
    p = {**PROFILE, "ai_exp": 3, "skill_years": {"ML": 1.0, "machine learning": 2.0}}
    r = A.match({"questions": [{"label": "Years of experience in machine learning?"}], "answers": [], "profile": p})["results"][0]
    assert g.answer_gate(g.AnswerInput(profile=p, proposal=r["proposal"])).allow


def test_replay_and_prep_use_the_same_years():
    import jobhunt_formscan as F
    out = F.replay_questions([{"label": "Years of Docker experience", "type": "text", "required": True}],
                             {"total_exp": 4.2, "skill_years": {}}, [{"id": "d", "skill": "docker", "answer": "1.5"}])
    assert out["questions"][0]["gate"] == "allow" and out["questions"][0]["value"] == 1.5
    import jobhunt_prep as P
    assert P.skill_cap("python", 6, 4.2) == 4.2
