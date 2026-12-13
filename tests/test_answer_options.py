import jobhunt.gates as g

P = dict(total_exp=3.8, skill_years={}, ctc_current=22.27, ctc_expected=28, notice_days=45, locations=["Bengaluru"])
CTC = ["Less than 3 LPA", "18 - 21 LPA", "21 - 24 LPA", "27 - 30 LPA", "More than 150 LPA"]
NOTICE = ["Immediate", "15 Days", "30 Days", "60 Days", "90 Days"]


def ask(topic, kind, value, options, source="stated"):
    prop = dict(question="q", kind=kind, topic=topic, value=value, source=source, options=options)
    return g.answer_gate(g.AnswerInput(profile=P, proposal=prop))


def test_ctc_bucket_must_contain_value():
    assert ask("ctc_current", "money", "21 - 24 LPA", CTC).allow
    assert not ask("ctc_current", "money", "27 - 30 LPA", CTC).allow
    assert ask("ctc_expected", "money", "27 - 30 LPA", CTC).allow


def test_notice_not_offered_rounds_up_and_flags():
    r = ask("notice", "notice", "60 Days", NOTICE)
    assert r.allow and any("next option up" in f for f in r.flags)
    assert not ask("notice", "notice", "30 Days", NOTICE).allow


def test_exact_notice_option():
    assert ask("notice", "notice", "45 days", ["30 days", "45 days"]).allow


def test_no_option_fits():
    assert not ask("notice", "notice", "15 Days", ["Immediate", "15 Days"]).allow


def test_choice_must_be_offered():
    assert not ask("other", "choice", "Maybe", ["Yes", "No"], source="estimate").allow


def test_stated_choice_needs_a_fact():
    prop = dict(question="Office 5 days?", kind="choice", value="Yes", source="stated", options=["Yes", "No"])
    assert not g.answer_gate(g.AnswerInput(profile=P, proposal=prop)).allow
    assert not g.answer_gate(g.AnswerInput(profile=P, proposal={**prop, "source": "estimate"})).allow
    pf = {**P, "facts": {"office_5_days": "yes"}}
    assert g.answer_gate(g.AnswerInput(profile=pf, proposal={**prop, "fact_key": "office_5_days"})).allow
    assert not g.answer_gate(g.AnswerInput(profile=pf, proposal={**prop, "fact_key": "office_5_days", "value": "No"})).allow


def test_stated_text_needs_a_fact():
    prop = dict(question="LinkedIn", kind="text", value="x", source="stated")
    assert not g.answer_gate(g.AnswerInput(profile=P, proposal=prop)).allow
    pf = {**P, "facts": {"linkedin": "x"}}
    assert g.answer_gate(g.AnswerInput(profile=pf, proposal={**prop, "fact_key": "linkedin"})).allow


MONTHS = ["15 days or less", "1 Month", "2 Months", "3 Months"]


def rule(r, value, options):
    prof = {**P, "notice_rule": r} if r else P
    prop = dict(question="q", kind="notice", topic="notice", value=value, source="stated", options=options)
    return g.answer_gate(g.AnswerInput(profile=prof, proposal=prop))


def test_notice_months_count_as_days_and_unset_rule_keeps_longer():
    r = rule(None, "2 Months", MONTHS)
    assert r.allow and any("noticeOptionRule" in f for f in r.flags)
    assert not rule(None, "1 Month", MONTHS).allow


def test_notice_rule_shorter_nearest_and_ask():
    assert rule("shorter", "1 Month", MONTHS).allow and not rule("shorter", "2 Months", MONTHS).allow
    assert rule("nearest", "2 Months", MONTHS).allow  # 45 days: 15 below, 15 above, tie goes longer
    assert rule("nearest", "30 Days", ["Immediate", "30 Days", "90 Days"]).allow
    r = rule("ask", "2 Months", MONTHS)
    assert not r.allow and "ask" in r.reasons[0]
    assert rule("ask", "45 days", ["30 days", "45 days"]).allow
    assert rule("shorter", "15 Days", ["Immediate", "15 Days"]).allow
