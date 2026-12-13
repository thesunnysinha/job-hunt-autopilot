import sys, pathlib
import pytest
from pydantic import ValidationError
from jobhunt.workflow import Ticket, Evidence, Stage, advance, plan, PlanInput, Platform


def T(stage, attempts=0):
    return Ticket(key="acme|ai engineer", platform="linkedin", stage=stage, attempts=attempts)


def test_discover_moves_to_triage():
    r = advance(T(Stage.DISCOVER), Evidence())
    assert r.ok and r.stage == Stage.TRIAGE and r.next_agent == "fit-triager"


def test_triage_needs_fit_allow():
    assert not advance(T(Stage.TRIAGE), Evidence()).ok
    assert not advance(T(Stage.TRIAGE), Evidence(fit_allowed=False)).ok
    assert advance(T(Stage.TRIAGE), Evidence(fit_allowed=True)).stage == Stage.PREPARE


def test_prepare_blocks_unchecked_answers():
    r = advance(T(Stage.PREPARE), Evidence(answers_total=4, answers_checked=3))
    assert not r.ok and "1 answers" in r.reasons[0]
    assert advance(T(Stage.PREPARE), Evidence(answers_total=4, answers_checked=4)).stage == Stage.TAILOR


def test_apply_needs_safety_and_submit():
    assert not advance(T(Stage.APPLY), Evidence(submitted=True)).ok
    assert not advance(T(Stage.APPLY), Evidence(safety_allowed=True)).ok
    assert advance(T(Stage.APPLY), Evidence(safety_allowed=True, submitted=True)).stage == Stage.VERIFY


def test_unconfirmed_submit_is_not_applied():
    assert not advance(T(Stage.VERIFY), Evidence(confirmation="  ")).ok
    assert advance(T(Stage.VERIFY), Evidence(confirmation="Application sent")).stage == Stage.RECORD


def test_full_walk_never_skips():
    seen, t = [], T(Stage.DISCOVER)
    ev = Evidence(fit_allowed=True, answers_total=1, answers_checked=1, safety_allowed=True, submitted=True, confirmation="ok")
    while t.stage != Stage.DONE:
        r = advance(t, ev)
        assert r.ok
        seen.append(r.stage)
        t = t.model_copy(update={"stage": r.stage})
    assert seen == [Stage.TRIAGE, Stage.PREPARE, Stage.TAILOR, Stage.APPLY, Stage.VERIFY, Stage.RECORD, Stage.DONE]


def test_drop_and_attempt_cap_and_closed():
    assert advance(T(Stage.TRIAGE), Evidence(drop_reason="CAPTCHA")).stage == Stage.DROPPED
    assert advance(T(Stage.APPLY, attempts=3), Evidence()).stage == Stage.DROPPED
    assert not advance(T(Stage.DONE), Evidence()).ok


def test_strict_inputs():
    with pytest.raises(ValidationError):
        Evidence(surprise=1)
    with pytest.raises(ValidationError):
        Ticket(key="x", platform="p")


def test_plan_lanes():
    p = plan(PlanInput(platforms=[Platform(name="linkedin"), Platform(name="naukri", logged_in=False), Platform(name="api-board", needs_browser=False)]))
    assert p.serial_browser_lane == ["linkedin"] and p.parallel_lane == ["api-board"] and p.skipped == ["naukri"]


def test_tailor_stage_only_binds_when_required():
    assert advance(T(Stage.TAILOR), Evidence()).stage == Stage.APPLY
    need = Evidence(tailor_required=True)
    unhumanized = Evidence(tailor_required=True, tailor_allowed=True, drive_uploaded=True)
    r = advance(T(Stage.TAILOR), unhumanized)
    assert not r.ok and "humanizer" in r.reasons[0]
    assert not advance(T(Stage.TAILOR), need).ok
    assert not advance(T(Stage.TAILOR), Evidence(tailor_required=True, tailor_allowed=True)).ok
    ok = Evidence(tailor_required=True, humanized=True, tailor_allowed=True, drive_uploaded=True)
    assert advance(T(Stage.TAILOR), ok).stage == Stage.APPLY


def test_retry_loop_counts_and_drops():
    t = T(Stage.TRIAGE)
    for expected in (1, 2):
        r = advance(t, Evidence())
        assert not r.ok and r.attempts == expected and r.next_agent == "fit-triager"
        t = t.model_copy(update={"attempts": r.attempts})
    r = advance(t, Evidence())
    assert r.ok and r.stage == Stage.DROPPED and "3 tries" in r.reasons[0]


def test_custom_max_retries_and_reset_on_success():
    t = Ticket(key="a|b", platform="p", stage=Stage.TRIAGE, max_retries=1)
    assert advance(t, Evidence()).stage == Stage.DROPPED
    t2 = T(Stage.TRIAGE, attempts=2)
    r = advance(t2, Evidence(fit_allowed=True))
    assert r.stage == Stage.PREPARE and r.attempts == 0


def test_max_retries_bounds():
    with pytest.raises(ValidationError):
        Ticket(key="a|b", platform="p", max_retries=0)
    with pytest.raises(ValidationError):
        Ticket(key="a|b", platform="p", max_retries=11)


def test_record_failure_never_unapplies():
    t = T(Stage.RECORD, attempts=2)
    r = advance(t, Evidence(sheet_required=True))
    assert r.stage == Stage.DONE and "applied" in r.reasons[0]
    assert not advance(T(Stage.RECORD), Evidence(sheet_required=True)).ok
    assert advance(T(Stage.RECORD), Evidence(sheet_required=True, sheet_logged=True)).stage == Stage.DONE


def test_board_redirects_and_upload_blocks_go_to_the_company_site_lane_once():
    from jobhunt.workflow import HandoverInput, handover
    jobs = [
        {"url": "https://careers.example.com/jobs/1?utm_source=naukri", "company": "Example", "role": "AI Engineer", "fromPlatform": "naukri"},
        {"url": "https://careers.example.com/jobs/1", "company": "Example", "role": "AI Engineer", "fromPlatform": "foundit"},
        {"url": "https://boards.greenhouse.io/acme/jobs/9?gh_jid=9", "company": "Acme", "role": "ML Engineer", "fromPlatform": "naukri", "reason": "upload"},
        {"url": "https://jobs.example.org/2", "company": "Done Co", "role": "GenAI Engineer"},
        {"url": "http://insecure.example.com/3"},
    ]
    out = handover(HandoverInput(now="2026-12-13T20:00:00Z", jobs=jobs, applied_keys=["done co|genai engineer"], chrome_connected=True))
    urls = [w["doc"]["url"] for w in out.queue_writes]
    assert urls == ["https://careers.example.com/jobs/1?utm_source=naukri", "https://boards.greenhouse.io/acme/jobs/9?gh_jid=9"]
    assert out.queue_writes[1]["doc"]["browser"] == "chrome" and out.queue_writes[0]["doc"]["origin"] == "board_handover"
    assert out.extra_company_lane is True
    assert [s["why"] for s in out.skipped] == ["already queued", "already applied", "not an https link"]
    no_chrome = handover(HandoverInput(now="2026-12-13T20:00:00Z", jobs=jobs[2:3]))
    assert no_chrome.queue_writes == [] and "Chrome is not connected" in no_chrome.skipped[0]["why"]
    quick = handover(HandoverInput(now="2026-12-13T20:00:00Z", jobs=jobs[:1], quick_apply_only=True))
    assert quick.queue_writes == [] and quick.extra_company_lane is False


def test_recover_totals_a_run_that_stopped_before_its_report():
    from jobhunt.workflow import RecoverInput, recover
    runs = [{"id": "r_old", "startedAt": "2026-12-13T08:00:00Z", "status": "running"},
            {"id": "r_done", "startedAt": "2026-12-13T06:00:00Z", "finishedAt": "2026-12-13T07:00:00Z", "status": "done"},
            {"id": "r_now", "startedAt": "2026-12-13T12:00:00Z", "status": "running"}]
    apps = [{"id": "a", "runId": "r_old", "status": "applied", "platform": "hirist"},
            {"id": "b", "runId": "r_old", "status": "blocked", "platform": "naukri"},
            {"id": "c", "runId": "r_old", "status": "to_submit", "platform": "linkedin"},
            {"id": "d", "runId": "r_done", "status": "applied", "platform": "hirist"}]
    out = recover(RecoverInput(now="2026-12-13T12:01:00Z", current_run_id="r_now", runs=runs, applications=apps))
    assert len(out.close_runs) == 1
    c = out.close_runs[0]
    assert c["id"] == "r_old" and c["status"] == "aborted" and c["applied"] == 1 and c["blocked"] == 1 and c["toSubmit"] == 1
    assert {l["platform"] for l in c["lanes"]} == {"hirist", "naukri", "linkedin"} and c["finishedAt"]
    assert recover(RecoverInput(now="2026-12-13T12:01:00Z", runs=runs, applications=apps)).close_runs == []


def test_expire_puts_away_old_blocked_rows_and_keeps_the_link():
    from jobhunt.workflow import ExpireInput, expire
    apps = [{"id": "old", "status": "blocked", "date": "2026-12-08", "link": "https://example.com/1"},
            {"id": "fresh", "status": "blocked", "updatedAt": "2026-12-12T10:00:00Z"},
            {"id": "waits", "status": "blocked", "date": "2026-12-03", "waitingOn": ["years-python"]},
            {"id": "waits_long", "status": "blocked", "date": "2026-11-20", "waitingOn": ["years-python"], "jobUrl": "https://example.com/4"},
            {"id": "closed", "status": "blocked", "updatedAt": "2026-12-13T09:00:00Z", "postingClosed": True},
            {"id": "done", "status": "applied", "date": "2026-11-01"},
            {"id": "sub", "status": "to_submit", "date": "2026-12-10"}]
    out = expire(ExpireInput(now="2026-12-15T10:00:00Z", applications=apps))
    got = {u["id"]: u for u in out.updates}
    assert set(got) == {"old", "waits_long", "closed"}
    assert got["old"]["link"] == "https://example.com/1" and got["old"]["status"] == "expired"
    assert got["waits_long"]["link"] == "https://example.com/4" and "your answer" in got["waits_long"]["expiredWhy"]
    assert got["closed"]["expiredWhy"] == "the posting closed"


def test_confirm_counts_only_what_the_platform_shows():
    from datetime import datetime, timezone
    from jobhunt.workflow import ConfirmInput, confirm
    now = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)
    out = confirm(ConfirmInput(now=now, platform="Naukri", claims=[
        {"id": "a", "company": "Acme Technologies Pvt Ltd", "role": "AI Engineer"},
        {"id": "b", "listingId": "123"},
        {"id": "c", "url": "https://www.naukri.com/job-listings-x-456?src=srp"},
        {"id": "d", "company": "Web Job Co", "role": "GenAI Developer"},
    ], history=[{"company": "Acme", "role": "AI  Engineer"}, {"listingId": "123"}, {"url": "https://www.naukri.com/job-listings-x-456"}]))
    st = {u["id"]: u["status"] for u in out.updates}
    assert st == {"a": "applied", "b": "applied", "c": "applied", "d": "blocked"}
    d = next(u for u in out.updates if u["id"] == "d")
    assert d["reason"] == "submitted, but the platform shows no proof yet" and d["blockedKind"] == "unconfirmed"
    w = confirm(ConfirmInput(now=now, platform="Wellfound", undo_minutes=5,
                             claims=[{"id": "e", "listingId": "9", "submittedAt": "2026-12-13T11:58:00Z"},
                                     {"id": "f", "listingId": "8", "submittedAt": "2026-12-13T11:50:00Z"}],
                             history=[{"listingId": "8"}]))
    assert w.wait == ["e"] and [u["id"] for u in w.updates] == ["f"] and w.updates[0]["status"] == "applied"


def _q(i, url, day):
    return {"id": i, "url": url, "addedAt": f"2026-12-{day:02d}T00:00:00Z"}


def test_queue_routes_by_host_and_starts_first():
    p = plan(PlanInput(max_parallel=1, platforms=[Platform(name="linkedin", hosts=["linkedin.com"]), Platform(name="foundit"), Platform(name="hirist")],
                       queue=[_q("q2", "https://www.hirist.tech/j/2", 11), _q("q1", "https://in.linkedin.com/jobs/view/1", 12), _q("q3", "https://www.hirist.tech/j/3", 10)]))
    assert p.queue_lanes == {"hirist": ["q3", "q2"], "linkedin": ["q1"]}
    assert p.lanes[:2] == ["hirist", "linkedin"] and p.waves[0] == ["hirist"] and not p.queue_unrouted


def test_queue_company_links_get_a_lane_even_when_hunt_off_or_quick_apply_only():
    for kw in ({"company_site_hunt": False}, {"quick_apply_only": True}):
        p = plan(PlanInput(platforms=[Platform(name="linkedin")], queue=[_q("q1", "https://jobs.lever.co/acme/1", 10)], **kw))
        assert p.company_site_lane and p.lanes[0] == "Company site" and p.queue_lanes == {"Company site": ["q1"]}


def test_queue_signed_out_platform_and_bad_link_are_reported_not_dropped():
    p = plan(PlanInput(platforms=[Platform(name="naukri", logged_in=False)], company_site_hunt=False,
                       queue=[_q("q1", "https://www.naukri.com/job/1", 10), _q("q2", "naukri job", 11)]))
    assert [(m.id, m.reason, m.platform) for m in p.queue_unrouted] == [("q1", "signed_out", "naukri"), ("q2", "not_a_link", None)]
    assert p.queue_lanes == {} and "Company site" not in p.lanes


def test_plan_without_queue_keeps_order():
    p = plan(PlanInput(platforms=[Platform(name="a"), Platform(name="b")]))
    assert p.lanes == ["a", "b", "Company site"] and p.queue_lanes == {}


def test_queue_link_with_user_info_is_not_a_link():
    p = plan(PlanInput(platforms=[Platform(name="linkedin", hosts=["linkedin.com"])],
                       queue=[_q("q1", "https://linkedin.com@example.com/apply", 10), _q("q2", "https://user:pw" + "@" + "www.linkedin.com/jobs/view/2", 11)]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "not_a_link"), ("q2", "not_a_link")] and p.queue_lanes == {}


def test_queue_disabled_platform_and_unsaved_board_wait_with_a_reason():
    p = plan(PlanInput(platforms=[Platform(name="linkedin")], company_site_hunt=False,
                       other_platforms=[Platform(name="indeed", hosts=["indeed.com"])],
                       queue=[_q("q1", "https://in.indeed.com/viewjob?jk=1", 10), _q("q2", "https://www.glassdoor.co.in/job/2", 11),
                              _q("q3", "https://boards.greenhouse.io/acme/jobs/3", 12)]))
    assert [(m.id, m.reason, m.platform) for m in p.queue_unrouted] == [("q1", "disabled", "indeed"), ("q2", "board_not_saved", "Glassdoor")]
    assert p.queue_lanes == {"Company site": ["q3"]}


def test_company_site_lane_for_queue_only_does_not_take_discovered_jobs():
    for kw in ({"company_site_hunt": False}, {"quick_apply_only": True}):
        p = plan(PlanInput(platforms=[Platform(name="linkedin")], queue=[_q("q1", "https://jobs.lever.co/acme/1", 10)], **kw))
        assert p.company_site_lane and not p.company_site_discover
    full = plan(PlanInput(platforms=[Platform(name="linkedin")], queue=[_q("q1", "https://jobs.lever.co/acme/1", 10)]))
    assert full.company_site_lane and full.company_site_discover


def test_saved_company_site_platform_in_other_case_is_one_lane():
    p = plan(PlanInput(platforms=[Platform(name="linkedin"), Platform(name="company site")], company_site_hunt=False,
                       queue=[_q("q1", "https://jobs.lever.co/acme/1", 10)]))
    assert [x for x in p.lanes if x.lower() == "company site"] == ["company site"] and p.queue_lanes == {"company site": ["q1"]}


def test_queue_look_alike_and_backslash_hosts_do_not_reach_a_platform_lane():
    plats = [Platform(name="linkedin", hosts=["linkedin.com"]), Platform(name="naukri")]
    p = plan(PlanInput(platforms=plats, company_site_hunt=False,
                       queue=[_q("q1", "https://linkedin.com.example.net/jobs/view/1", 10), _q("q2", "https://naukri.example.org/1", 11),
                              _q("q3", "https://example.net\\.linkedin.com/jobs/view/1", 12)]))
    assert p.queue_lanes == {"Company site": ["q1", "q2"]}
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q3", "not_a_link")]


def test_queue_short_link_and_board_name_route_to_the_saved_platform():
    p = plan(PlanInput(platforms=[Platform(name="LinkedIn", hosts=["www.linkedin.com/jobs"]), Platform(name="Glassdoor")],
                       queue=[_q("q1", "https://lnkd.in/gXyz", 10), _q("q2", "https://www.glassdoor.co.in/job/2", 11)]))
    assert p.queue_lanes == {"LinkedIn": ["q1"], "Glassdoor": ["q2"]}


def test_queue_doc_without_url_does_not_break_the_plan():
    p = plan(PlanInput(platforms=[Platform(name="linkedin")], queue=[{"id": "q1", "url": None}, {"id": "q2"}]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "not_a_link"), ("q2", "not_a_link")]


def test_board_look_alike_tld_shared_hosts_and_sibling_subdomains():
    p = plan(PlanInput(platforms=[Platform(name="Naukri")], company_site_hunt=False, queue=[_q("q1", "https://naukri.co/jobs/1", 10)]))
    assert p.queue_lanes == {"Company site": ["q1"]}
    p = plan(PlanInput(platforms=[Platform(name="Google Jobs", hosts=["www.google.com"]), Platform(name="Acme careers", hosts=["jobs.lever.co"])],
                       company_site_hunt=False, queue=[_q("q1", "https://careers.google.com/jobs/1", 10), _q("q2", "https://jobs.lever.co/other/1", 11)]))
    assert p.queue_lanes == {"Company site": ["q1", "q2"]}
    p = plan(PlanInput(platforms=[Platform(name="Indeed India", hosts=["in.indeed.com"])], queue=[_q("q1", "https://www.indeed.com/viewjob?jk=1", 10)]))
    assert p.queue_lanes == {"Indeed India": ["q1"]} and not p.queue_unrouted


def test_hostless_platform_never_claims_a_link_by_name():
    p = plan(PlanInput(platforms=[Platform(name="Turing"), Platform(name="Lever")], company_site_hunt=False,
                       queue=[_q("q1", "https://turing.xyz/jobs/1", 10), _q("q2", "https://jobs.lever.co/acme/1", 11),
                              _q("q3", "https://www.turing.com/jobs/1", 12)]))
    assert p.queue_lanes == {"Company site": ["q2"]}
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "missing_hosts"), ("q3", "missing_hosts")]


def test_platform_host_covers_its_registered_domain_only():
    p = plan(PlanInput(platforms=[Platform(name="Turing", hosts=["app.turing.com"], browser="chrome")], company_site_hunt=False,
                       queue=[_q("q1", "https://turing.com/jobs/1", 10), _q("q2", "https://jobs.turing.com/2", 11),
                              _q("q3", "https://turing.com.example.net/3", 12), _q("q4", "https://notturing.com/4", 13)]))
    assert p.queue_lanes == {"Turing": ["q1", "q2"], "Company site": ["q3", "q4"]}


def test_unreadable_added_time_sorts_last_instead_of_stopping_the_plan():
    p = plan(PlanInput(platforms=[Platform(name="linkedin", hosts=["linkedin.com"])],
                       queue=[{"id": "q1", "url": "https://www.linkedin.com/jobs/view/1", "addedAt": ""},
                              {"id": "q2", "url": "https://www.linkedin.com/jobs/view/2", "addedAt": "not a time"},
                              _q("q3", "https://www.linkedin.com/jobs/view/3", 10)]))
    assert p.queue_lanes["linkedin"][0] == "q3" and set(p.queue_lanes["linkedin"]) == {"q1", "q2", "q3"}


def test_hostless_namesake_waits_instead_of_running_in_a_second_lane():
    p = plan(PlanInput(platforms=[Platform(name="Turing")], company_site_hunt=False,
                       queue=[_q("q1", "https://developers.turing.com/job/123", 10), _q("q2", "https://acme.com/jobs/1", 11)]))
    assert [(m.id, m.reason, m.platform) for m in p.queue_unrouted] == [("q1", "missing_hosts", "Turing")]
    assert p.queue_lanes == {"Company site": ["q2"]}


def test_hosting_domains_and_board_sign_in_hosts_do_not_widen_a_platform():
    plats = [Platform(name="Acme jobs", hosts=["https://jobs-acme.github.io/"]),
             Platform(name="SSO helper", hosts=["https://www.linkedin.com/oauth/v2"]),
             Platform(name="LinkedIn", hosts=["linkedin.com"])]
    p = plan(PlanInput(platforms=plats, company_site_hunt=False,
                       queue=[_q("q1", "https://otherco.github.io/careers/42", 10), _q("q2", "https://jobs-acme.github.io/r/1", 11),
                              _q("q3", "https://www.linkedin.com/jobs/view/9", 12)]))
    assert p.queue_lanes["Acme jobs"] == ["q2"] and p.queue_lanes["Company site"] == ["q1"]
    assert p.queue_lanes["LinkedIn"] == ["q3"] and "SSO helper" not in p.queue_lanes


def test_saved_board_name_with_suffix_still_owns_its_links():
    p = plan(PlanInput(platforms=[Platform(name="Naukri.com"), Platform(name="Indeed India")],
                       queue=[_q("q1", "https://www.naukri.com/job-listings-123", 10), _q("q2", "https://www.indeed.com/viewjob?jk=1", 11)]))
    assert p.queue_lanes == {"Naukri.com": ["q1"], "Indeed India": ["q2"]} and not p.queue_unrouted


def test_international_host_and_space_in_query_are_job_links():
    p = plan(PlanInput(platforms=[Platform(name="linkedin", hosts=["linkedin.com"])], company_site_hunt=False,
                       queue=[_q("q1", "https://karriere.m\u00fcller.de/jobs/7", 10), _q("q2", "https://acme.com/jobs?q=ai engineer", 11)]))
    assert p.queue_lanes == {"Company site": ["q1", "q2"]} and not p.queue_unrouted


def test_idna_letters_that_python_folds_are_not_links():
    p = plan(PlanInput(platforms=[Platform(name="Glassdoor", hosts=["glassdoor.com"])], company_site_hunt=False,
                       queue=[_q("q1", "https://www.gla\u00dfdoor.com/job/1", 10)]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "not_a_link")]


def test_sign_in_page_on_a_board_does_not_take_its_links():
    wellfound = Platform(name="Wellfound", hosts=["wellfound.com", "https://www.linkedin.com/oauth/v2"])
    p = plan(PlanInput(platforms=[wellfound], other_platforms=[Platform(name="LinkedIn", hosts=["linkedin.com"])],
                       queue=[_q("q1", "https://www.linkedin.com/jobs/view/9", 10)]))
    assert [(m.id, m.reason, m.platform) for m in p.queue_unrouted] == [("q1", "disabled", "LinkedIn")]
    p = plan(PlanInput(platforms=[wellfound], queue=[_q("q1", "https://www.linkedin.com/jobs/view/9", 10)]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "board_not_saved")]
    p = plan(PlanInput(platforms=[Platform(name="Dicetek Careers", hosts=["dicetek.com"]), Platform(name="US Tech Jobs", hosts=["dice.com"])],
                       queue=[_q("q1", "https://www.dice.com/job-detail/1", 10)]))
    assert p.queue_lanes == {"US Tech Jobs": ["q1"]}


def test_namesake_with_only_a_sign_in_host_waits_and_turned_off_namesake_says_disabled():
    p = plan(PlanInput(platforms=[Platform(name="Turing", hosts=["https://accounts.google.com/o/oauth2"])], company_site_hunt=False,
                       queue=[_q("q1", "https://developers.turing.com/job/123", 10)]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "missing_hosts")]
    p = plan(PlanInput(platforms=[Platform(name="linkedin", hosts=["linkedin.com"])], other_platforms=[Platform(name="Turing")],
                       company_site_hunt=False, queue=[_q("q1", "https://turing.com/jobs/1", 10)]))
    assert [(m.id, m.reason, m.platform) for m in p.queue_unrouted] == [("q1", "disabled", "Turing")]


def test_epoch_added_time_keeps_its_order():
    p = plan(PlanInput(platforms=[Platform(name="linkedin", hosts=["linkedin.com"])],
                       queue=[_q("q1", "https://www.linkedin.com/jobs/view/1", 12),
                              {"id": "q2", "url": "https://www.linkedin.com/jobs/view/2", "addedAt": 1765238400000}]))
    assert p.queue_lanes["linkedin"] == ["q2", "q1"]


def test_board_platform_with_a_sign_in_host_and_board_only_by_sign_in_page():
    p = plan(PlanInput(platforms=[Platform(name="My LI", hosts=["linkedin.com", "https://accounts.google.com/o"])],
                       queue=[_q("q1", "https://www.linkedin.com/jobs/view/1", 10)]))
    assert p.queue_lanes == {"My LI": ["q1"]}
    p = plan(PlanInput(platforms=[Platform(name="Wellfound", hosts=["https://www.linkedin.com/oauth/v2"])],
                       queue=[_q("q1", "https://www.linkedin.com/jobs/view/1", 10)]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "board_not_saved")]
    p = plan(PlanInput(platforms=[Platform(name="Dice", hosts=["dicetek.com"])], queue=[_q("q1", "https://www.dice.com/job-detail/1", 10)]))
    assert [(m.id, m.reason) for m in p.queue_unrouted] == [("q1", "board_not_saved")]


def test_decomposed_host_is_a_link_and_zero_time_is_unreadable():
    p = plan(PlanInput(platforms=[Platform(name="linkedin", hosts=["linkedin.com"])], company_site_hunt=False,
                       queue=[_q("q1", "https://karriere.mu\u0308ller.de/x", 12),
                              {"id": "q2", "url": "https://acme.com/jobs/2", "addedAt": 0}]))
    assert p.queue_lanes == {"Company site": ["q1", "q2"]} and not p.queue_unrouted


def test_board_named_platform_with_shared_or_sign_in_hosts_keeps_its_links():
    for hosts in (["https://accounts.google.com/o/oauth2"], ["https://www.google.com/search?q=site:naukri.com"], ["login.naukri.com"], ["https://login.naukri.com"]):
        p = plan(PlanInput(platforms=[Platform(name="Naukri", hosts=hosts)], queue=[_q("q1", "https://www.naukri.com/job-listings-1", 10)]))
        assert p.queue_lanes == {"Naukri": ["q1"]}, hosts
    p = plan(PlanInput(platforms=[Platform(name="My Naukri", hosts=["https://www.naukri.com/sso-developer-jobs"])],
                       queue=[_q("q1", "https://www.naukri.com/job-listings-1", 10)]))
    assert p.queue_lanes == {"My Naukri": ["q1"]}
