import json, subprocess, sys
from pathlib import Path
import pytest
import jobhunt.gates as g

P = dict(total_exp=3.6, skill_years={"python": 3.5}, ctc_current=22.9, ctc_expected=28, ctc_min=24, notice_days=45,
         locations=["Hyderabad", "Mumbai"], deal_breakers=["night shift"], mnc_relax=True)
J = dict(company="Acme", role="AI Engineer", platform="LinkedIn", location="Hyderabad")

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
    assert not ans(topic="skill", skill="python", value=3.6, source="stated").allow
    assert not ans(topic="skill", skill="python", value=4.0, source="stated").allow
def test_skill_unknown_stated_denied(): assert not ans(topic="skill", skill="rust", value=1, source="stated").allow
def test_ctc_must_match():
    assert ans(kind="money", topic="ctc_current", value="22.9", source="stated").allow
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
    assert not t("new", "blocked") and not t("new", "blocked", "captcha")
    assert t("new", "skipped", "company site, quick apply only")
    assert t("new", "to_submit") and t("to_submit", "applied") and t("to_submit", "expired") and t("blocked", "expired")
    assert t("expired", "applied") and not t("to_submit", "failed") and not t("applied", "expired")
    full = dict(company="Acme", role="AI Engineer", url="https://acme.example/jobs/1", next_step="Next run checks the applied list")
    for kind in ("answer", "unconfirmed"):
        assert g.transition_gate(g.TransitionInput(current="new", new="blocked", kind=kind,
                                                   reason="submitted, but the platform shows no proof yet", **full)).allow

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

    prof = Profile(total_exp=3.6, ctc_min=28, locations=["Hyderabad"], avoid_ats=["PyjamaHR"])
    far = Job(company="X", role="Staff Engineer", platform="linkedin", location="Oslo", min_exp=9, salary_max_lpa=10)
    assert not fit_gate(FitInput(profile=prof, job=far)).allow
    d = fit_gate(FitInput(profile=prof, job=far, user_queued=True))
    assert d.allow and len(d.flags) == 3
    avoided = far.model_copy(update={"ats": "PyjamaHR"})
    assert not fit_gate(FitInput(profile=prof, job=avoided, user_queued=True)).allow
    assert not fit_gate(FitInput(profile=prof, job=far, user_queued=True, applied=["x|staff engineer"])).allow


def _reply(**kw):
    from jobhunt.gates.reply import ReplyInput, reply_gate

    base = dict(draft_status="approved", approved_body="Thanks, Tuesday works.", send_body="Thanks, Tuesday works.",
                thread_sender="Asha <asha@example.com>", to="asha@example.com")
    base.update(kw)
    return reply_gate(ReplyInput(**base))


def test_reply_gate_requires_exact_approved_text_and_original_sender():
    assert _reply().allow
    assert not _reply(draft_status="proposed").allow
    assert not _reply(send_body="Thanks, Tuesday works. Also my salary is 30 LPA.").allow
    assert not _reply(to="other@example.com").allow
    assert not _reply(cc=["boss@example.com"]).allow
    assert not _reply(approved_body="a — b", send_body="a — b").allow


def test_reply_gate_allows_only_the_linked_or_promised_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBHUNT_LEDGER_DIR", str(tmp_path))
    linked = "Resume: https://drive.google.com/file/d/RES123/view"
    assert _reply(approved_body=linked, send_body=linked, attachments=["RES123"], resume_file_id="RES123").allow
    said = "I've attached my resume."
    assert _reply(approved_body=said, send_body=said, attachments=["RES123"], resume_file_id="RES123", attach_resume=True).allow
    assert not _reply(approved_body=said, send_body=said, attachments=["RES123"], resume_file_id="RES123").allow
    assert not _reply(approved_body=linked, send_body=linked, attachments=["OTHER"], resume_file_id="RES123").allow
    assert not _reply(approved_body=linked, send_body=linked, attachments=["RES123", "RES123"], resume_file_id="RES123").allow
    assert not _reply(approved_body=linked, send_body=linked, attachments=["RES123"]).allow


def test_safety_gate_mail_actions():
    from jobhunt.gates.safety import SafetyInput, safety_gate

    assert safety_gate(SafetyInput(action="read_mail")).allow
    assert not safety_gate(SafetyInput(action="send_reply")).allow
    assert safety_gate(SafetyInput(action="send_reply", user_approved=True)).allow
    assert not safety_gate(SafetyInput(action="type_otp", user_approved=True)).allow


def acct(**kw):
    base = dict(url="https://careers.contoso.com/signup", company_domain="contoso.com", fields=["first_name", "email"], user_approved=True)
    return g.account_gate(g.AccountInput(**{**base, **kw}))

def test_account_allows_own_site_when_approved():
    d = acct(); assert d.allow and "stop_before_password" in d.flags
def test_account_needs_approval(): assert not acct(user_approved=False).allow
def test_account_known_ats_ok(): assert acct(url="https://contoso.wd1.myworkdayjobs.com/en/signup").allow
def test_account_unknown_host_denied(): assert not acct(url="https://contoso-careers-apply.example.net/signup").allow
def test_account_http_and_shortener_denied():
    assert not acct(url="http://careers.contoso.com/signup").allow
    assert not acct(url="https://bit.ly/abc").allow
def test_account_secret_fields_never_filled():
    d = acct(fields=["email", "password"]); assert not d.allow and "password" in " ".join(d.reasons)
def test_account_sensitive_fields_denied(): assert not acct(fields=["aadhaar"]).allow
def test_account_existing_denied(): assert not acct(existing_domains=["contoso.com"]).allow
def test_account_avoid_host_denied(): assert not acct(avoid_hosts=["contoso.com"]).allow
def test_account_terms_and_marketing():
    assert not acct(wants_terms=True).allow
    assert acct(wants_terms=True, terms_approved=True).allow
    assert not acct(marketing_opt_in=True).allow


def sync_items(**over):
    items = [dict(key=k, state="synced", evidence="seen on site") for k in g.sync.ITEMS]
    for it in items:
        it.update(over.get(it["key"], {}))
    return items

def sync(items): return g.sync_gate(g.SyncInput(platform="LinkedIn", items=items))

def test_sync_all_synced_with_evidence_allowed(): assert sync(sync_items()).allow
def test_sync_synced_without_evidence_denied(): assert not sync(sync_items(resume=dict(evidence=""))).allow
def test_sync_manual_needs_note():
    assert not sync(sync_items(resume=dict(state="manual", evidence=""))).allow
    assert sync(sync_items(resume=dict(state="manual", evidence="", note="Upload the resume on the site"))).allow
def test_sync_missing_item_denied(): assert not sync(sync_items()[:-1]).allow
def test_sync_dash_denied(): assert not sync(sync_items(summary=dict(evidence="a — b"))).allow


def lk(**kw):
    base = dict(url="https://careers.contoso.com/job/1", company="Contoso", company_domain="contoso.com")
    return g.link_gate(g.LinkInput(**{**base, **kw}))

def verdict(d): return next(f.split(":")[1] for f in d.flags if f.startswith("verdict:"))

def test_link_company_site_genuine():
    d = lk(); assert d.allow and verdict(d) == "genuine"
def test_link_known_ats_genuine():
    assert verdict(lk(url="https://boards.greenhouse.io/contoso/jobs/1")) == "genuine"
def test_link_payment_is_scam():
    d = lk(asks_payment=True); assert not d.allow and verdict(d) == "scam"
def test_link_early_id_is_scam(): assert verdict(lk(asks_sensitive_id_early=True)) == "scam"
def test_link_lookalike_domain_suspicious():
    d = lk(url="https://contoso-careers-apply.com/job"); assert not d.allow and verdict(d) == "suspicious"
    assert verdict(lk(url="https://c0ntoso.com/job")) == "suspicious"
def test_link_new_domain_and_bad_tld_suspicious():
    assert verdict(lk(url="https://jobs-portal.xyz/a", domain_age_days=900)) == "suspicious"
    assert verdict(lk(url="https://staffing-example.in/a", domain_age_days=30)) == "suspicious"
def test_link_http_and_shortener_suspicious():
    assert verdict(lk(url="http://careers.contoso.com/x")) == "suspicious"
    assert verdict(lk(url="https://bit.ly/abc")) == "suspicious"
def test_link_third_party_needs_evidence_and_age():
    url = "https://www.talentbridge-staffing.in/jobs/9"
    assert verdict(lk(url=url)) == "unknown"
    assert verdict(lk(url=url, recruiter_verified=True, recruiter_evidence="registered firm, address, LinkedIn page", domain_age_days=None)) == "unknown"
    d = lk(url=url, recruiter_verified=True, recruiter_evidence="registered firm, address, LinkedIn page", domain_age_days=2000)
    assert d.allow and verdict(d) == "third_party"
def test_link_recruiter_free_mail_not_allowed():
    d = lk(url="https://www.talentbridge-staffing.in/jobs/9", recruiter_verified=True, recruiter_evidence="x", domain_age_days=2000, free_email_contact=True)
    assert not d.allow
def test_account_accepts_validated_host():
    assert acct(url="https://www.talentbridge-staffing.in/signup", validated_hosts=["talentbridge-staffing.in"]).allow


def _gate(name, data):
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_gates.py"
    r = subprocess.run([sys.executable, str(script), name], input=json.dumps(data), capture_output=True, text=True)
    return r.returncode, json.loads(r.stdout)


def test_quick_apply_only_fit_and_safety():
    prof = {"total_exp": 3.6, "quick_apply_only": True}
    job = lambda m: {"company": "A", "role": "B", "platform": "X", "apply_mode": m}
    for m in ("easy", "quick", "one_click"):
        assert _gate("fit", {"profile": prof, "job": job(m)})[0] == 0
    for m in ("external", "manual", None):
        assert _gate("fit", {"profile": prof, "job": job(m)})[0] == 3
    code, d = _gate("fit", {"profile": prof, "job": job("external"), "user_queued": True})
    assert code == 0 and d["flags"]
    assert _gate("fit", {"profile": {"total_exp": 3.6}, "job": job("external")})[0] == 0
    assert _gate("safety", {"action": "leave_platform", "quick_apply_only": True})[0] == 3
    assert _gate("safety", {"action": "create_account", "quick_apply_only": True, "user_approved": True})[0] == 3
    assert _gate("safety", {"action": "leave_platform"})[0] == 0


def _items(**over):
    base = {k: {"key": k, "state": "synced", "evidence": "seen"} for k in ("login", "resume", "headline", "summary", "skills", "experience", "preferences", "contact")}
    for k, v in over.items():
        base[k] = {"key": k, **v}
    return list(base.values())


def test_sync_auto_fix_rules():
    ok = {"platform": "Naukri", "auto_fix_profiles": True, "items": _items(
        headline={"state": "fixed", "evidence": "read back: GenAI Engineer", "note": "was Software Engineer"},
        resume={"state": "manual", "note": "Upload Sample_Person.pdf on Naukri", "why_manual": "the browser cannot upload files"})}
    assert _gate("sync", ok)[0] == 0
    assert _gate("sync", {**ok, "items": _items(headline={"state": "stale", "note": "differs"})})[0] == 3
    assert _gate("sync", {**ok, "items": _items(summary={"state": "manual", "note": "fix it"})})[0] == 3
    assert _gate("sync", {**ok, "items": _items(headline={"state": "fixed", "note": "changed"})})[0] == 3
    assert _gate("sync", {**ok, "auto_fix_profiles": False, "items": _items(headline={"state": "stale", "note": "differs"})})[0] == 0


def test_edit_platform_profile_gate():
    a = lambda f, **k: _gate("safety", {"action": "edit_platform_profile", "field": f, **k})[0]
    assert a("headline", auto_fix_profiles=True) == 0 and a("preferences", auto_fix_profiles=True) == 0
    assert a("headline") == 3
    for f in ("contact", "resume", "login", "email", "phone"):
        assert a(f, auto_fix_profiles=True, user_approved=True) == 3
    assert a("experience", auto_fix_profiles=True) == 3 and a("experience", user_approved=True) == 0


def _blk(**kw):
    base = dict(current="new", new="blocked", reason="Company site needs a sign-up before the form opens", company="Contoso",
                role="Backend Engineer", kind="signup", url="https://example.com/careers/apply/1", next_step="You approve the account, the form is pre-filled, you type the password")
    base.update(kw)
    return g.transition_gate(g.TransitionInput(**base))


def test_blocked_needs_actionable_detail():
    assert _blk().allow
    assert not _blk(reason="Needs login.").allow
    assert not _blk(role="Role not recorded").allow
    assert not _blk(url="").allow
    assert not _blk(kind="").allow
    assert not _blk(next_step="").allow
    assert not _blk(company="").allow
    assert not _blk(new="failed", reason="Error.").allow


def test_blocked_off_platform_under_quick_apply_only_must_be_skipped():
    d = _blk(quick_apply_only=True)
    assert not d.allow and any("skipped" in r for r in d.reasons)
    assert _blk(quick_apply_only=True, user_queued=True).allow
    assert _blk(quick_apply_only=True, kind="captcha").allow
    assert g.transition_gate(g.TransitionInput(current="new", new="skipped", reason="Company site, quick apply only")).allow


def test_failed_without_a_page_is_allowed_but_blocked_still_needs_one():
    assert _blk(new="failed", kind="other", url="", reason="Browser crashed before the form loaded", next_step="the next run retries").allow
    assert not _blk(new="failed", kind="other", url="http://x", reason="Browser crashed before the form loaded").allow
    assert not _blk(url="").allow


def _years(value, rounding="exact", topic="total_exp", skill=None, total=3.6, skills=None):
    prof = dict(total_exp=total, skill_years=skills or {}, year_rounding=rounding)
    prop = dict(question="Years of experience", kind="years", topic=topic, skill=skill, value=value, source="stated", whole_number=True)
    return g.answer_gate(g.AnswerInput(profile=prof, proposal=prop))


def test_whole_number_needs_a_rounding_rule():
    d = _years(4)
    assert not d.allow and any("rounding" in r for r in d.reasons)
    assert _years(4, "nearest").allow and _years(4, "up").allow and _years(3, "down").allow
    assert not _years(4, "down").allow and not _years(3, "up").allow
    assert _years(4, "up", topic="skill", skill="python", skills={"python": 3.6}).allow
    assert not _years(5, "up").allow
    assert _years(3, total=3.0).allow                     # no decimals: no rule needed


def test_whole_number_skill_years_never_borrow_total_experience():
    prop = dict(question="Years of PyTorch", kind="years", topic="skill", skill="pytorch", value=4, source="estimate", whole_number=True)
    prof = dict(total_exp=3.6, skill_years={}, year_rounding="nearest")
    assert not g.answer_gate(g.AnswerInput(profile=prof, proposal=prop)).allow


def test_fit_drops_dead_foundit_links_and_dates_that_have_passed():
    from datetime import date
    today = date(2026, 12, 13)
    fit = lambda **jo: g.fit_gate(g.FitInput(profile=P, job={**J, **jo}, today=today))
    dead = fit(apply_url="https://www.monsterindia.com/event/triumph?x=1")
    assert not dead.allow and "dead external link" in dead.reasons[0]
    assert not fit(text="Walk-in drive on 10th December 2026 at our Pune office").allow
    assert fit(text="Walk-in drive on 20 Dec at our Pune office").allow
    assert "closed" in fit(text="Last date to apply: 05/12/2026").reasons[0]
    joins = fit(text="Immediate requirement, must join by Dec 15")
    assert not joins.allow and "notice period is 45 days" in joins.reasons[0]
    assert fit(text="Interview in Jan 5 round, virtual drive Jan 5").allow  # next January, not last
    assert fit(text="We celebrate Dec 1 as founders day").allow
    assert g.fit_gate(g.FitInput(profile=P, job={**J, "text": "walk-in on 1 Dec 2026"})).allow  # no date given, no check


def test_years_written_with_their_unit_are_read():
    assert ans(value="2 years").allow and ans(value="2 yrs").allow and ans(value="2 Years").allow
    assert ans(topic="skill", skill="python", value="3.5 years", source="stated").allow
    assert _years("4 years", "nearest").allow
    assert ans(kind="money", topic="ctc_current", value="22.9 LPA", source="stated").allow


def test_unclear_values_stay_denied():
    for v in ("2+ years", "2-3 years", "2 months", "about 2", "2 days"):
        assert not ans(value=v).allow, v
    assert not ans(kind="money", topic="ctc_current", value="22.9 years", source="stated").allow
