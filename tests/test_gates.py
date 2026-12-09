import json, subprocess, sys
from pathlib import Path
import pytest
import jobhunt.gates as g

P = dict(total_exp=3.8, skill_years={"python": 3.5}, ctc_current=22.27, ctc_expected=28, ctc_min=24, notice_days=45,
         locations=["Bengaluru", "Mumbai"], deal_breakers=["night shift"], mnc_relax=True)
J = dict(company="Acme", role="AI Engineer", platform="LinkedIn", location="Bengaluru")

def fit(**jo):
    return g.fit_gate(g.FitInput(profile=P, job={**J, **jo}))

def test_fit_allows_normal_job(): assert fit().allow
def test_fit_duplicate():
    assert not g.fit_gate(g.FitInput(profile=P, job=J, applied=["acme|ai engineer"])).allow
def test_fit_deal_breaker(): assert not fit(text="includes night shift").allow
def test_fit_experience_gap(): assert not fit(min_exp=8).allow
def test_fit_salary_floor_and_mnc_relax():
    assert not fit(salary_max_lpa=15).allow
    assert fit(salary_max_lpa=15, is_mnc=True).allow
def test_fit_location(): assert not fit(location="Delhi").allow
def test_fit_remote_ok(): assert fit(location="Delhi", remote=True).allow

def ans(**a):
    base = dict(question="q", kind="years", topic="other", value=2, source="estimate")
    return g.answer_gate(g.AnswerInput(profile=P, proposal={**base, **a}))

def test_years_cannot_exceed_total(): assert not ans(value=5).allow
def test_estimate_is_flagged():
    d = ans(value=2); assert d.allow and "estimate" in d.flags
def test_skill_years_cap():
    assert ans(topic="skill", skill="python", value=3.5, source="stated").allow
    assert not ans(topic="skill", skill="python", value=3.8, source="stated").allow
    assert not ans(topic="skill", skill="python", value=4.0, source="stated").allow
def test_skill_unknown_stated_denied(): assert not ans(topic="skill", skill="rust", value=1, source="stated").allow
def test_ctc_must_match():
    assert ans(kind="money", topic="ctc_current", value="22.27", source="stated").allow
    assert not ans(kind="money", topic="ctc_current", value="30", source="stated").allow
def test_unknown_profile_value_denied():
    p = {**P, "ctc_expected": None}
    d = g.answer_gate(g.AnswerInput(profile=p, proposal=dict(question="q", kind="money", topic="ctc_expected", value=28, source="stated")))
    assert not d.allow and "ask the user" in d.reasons[0]
def test_notice_matches(): assert ans(kind="notice", topic="notice", value=45, source="stated").allow

@pytest.mark.parametrize("a", ["type_password", "type_otp", "solve_captcha", "bypass_bot_check", "payment"])
def test_safety_never(a): assert not g.safety_gate(g.SafetyInput(action=a, user_approved=True, hunt_authorized=True)).allow
def test_submit_needs_hunt():
    assert not g.safety_gate(g.SafetyInput(action="submit_application")).allow
    assert g.safety_gate(g.SafetyInput(action="submit_application", hunt_authorized=True)).allow
def test_account_needs_approval():
    assert not g.safety_gate(g.SafetyInput(action="create_account")).allow
    assert g.safety_gate(g.SafetyInput(action="create_account", user_approved=True)).allow

def test_transitions():
    t = lambda c, n, r="": g.transition_gate(g.TransitionInput(current=c, new=n, reason=r)).allow
    assert t("new", "applied") and t("blocked", "resolved") and not t("applied", "failed")
    assert not t("new", "blocked") and t("new", "blocked", "captcha")

def test_cli_fail_closed():
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_gates.py"
    r = subprocess.run([sys.executable, str(script), "safety"], input='{"action":"nope"}', capture_output=True, text=True)
    assert r.returncode == 2 and json.loads(r.stdout)["allow"] is False
    r = subprocess.run([sys.executable, str(script), "safety"], input='{"action":"submit_application","hunt_authorized":true}', capture_output=True, text=True)
    assert r.returncode == 0


def test_fit_avoided_ats():
    p = {**P, "avoid_ats": ["PyjamaHR"]}
    assert not g.fit_gate(g.FitInput(profile=p, job={**J, "ats": "pyjamahr"})).allow
    assert g.fit_gate(g.FitInput(profile=p, job={**J, "ats": "Greenhouse"})).allow
    assert g.fit_gate(g.FitInput(profile=p, job=J)).allow


def test_user_queued_job_bypasses_soft_fit_checks_but_not_hard_ones():
    from jobhunt.gates.fit import FitInput, fit_gate
    from jobhunt.models import Job, Profile

    prof = Profile(total_exp=3.8, ctc_min=28, locations=["Bengaluru"], avoid_ats=["PyjamaHR"])
    far = Job(company="X", role="Staff Engineer", platform="linkedin", location="Oslo", min_exp=9, salary_max_lpa=10)
    assert not fit_gate(FitInput(profile=prof, job=far)).allow
    d = fit_gate(FitInput(profile=prof, job=far, user_queued=True))
    assert d.allow and len(d.flags) == 3
    avoided = far.model_copy(update={"ats": "PyjamaHR"})
    assert not fit_gate(FitInput(profile=prof, job=avoided, user_queued=True)).allow
    assert not fit_gate(FitInput(profile=prof, job=far, user_queued=True, applied=["x|staff engineer"])).allow
