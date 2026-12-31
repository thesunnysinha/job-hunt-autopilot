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
    # Only the user writes pending: a hand-over is blocked with routeTo, which the Company site lane takes.
    assert all(w["doc"]["status"] == "blocked" and w["doc"]["routeTo"] == "Company site" for w in out.queue_writes)
    again = handover(HandoverInput(now="2026-12-13T20:05:00Z", jobs=jobs[:1],
                                   queue=[{"id": "h", "url": jobs[0]["url"], "status": "blocked", "routeTo": "Company site"}]))
    assert again.queue_writes == [] and again.skipped[0]["why"] == "already queued"
    assert out.extra_company_lane is True
    assert [s["why"] for s in out.skipped] == ["already queued", "already applied", "not an https link"]
    no_chrome = handover(HandoverInput(now="2026-12-13T20:00:00Z", jobs=jobs[2:3]))
    assert no_chrome.queue_writes == [] and "Chrome is not connected" in no_chrome.skipped[0]["why"]
    quick = handover(HandoverInput(now="2026-12-13T20:00:00Z", jobs=jobs[:1], quick_apply_only=True))
    assert quick.queue_writes == [] and quick.extra_company_lane is False


def test_recover_keeps_the_runs_note_and_the_check_reason():
    from jobhunt.workflow import RecoverInput, recover
    runs = [{"id": "r_old", "startedAt": "2026-12-13T08:00:00Z", "status": "aborted", "note": "naukri signed out", "stopReason": "recording stopped."},
            {"id": "r_now", "startedAt": "2026-12-13T12:00:00Z", "status": "running"}]
    apps = [{"id": "a", "runId": "r_old", "status": "applied", "platform": "hirist"}]
    c = recover(RecoverInput(now="2026-12-13T12:01:00Z", current_run_id="r_now", runs=runs, applications=apps)).close_runs[0]
    assert "note" not in c and c["applied"] == 1
    runs[0] = {"id": "r_old", "startedAt": "2026-12-13T08:00:00Z", "status": "aborted", "stopReason": "recording stopped."}
    c = recover(RecoverInput(now="2026-12-13T12:01:00Z", current_run_id="r_now", runs=runs, applications=apps)).close_runs[0]
    assert c["note"].startswith("recording stopped;")
    runs[0] = {"id": "r_old", "startedAt": "2026-12-13T08:00:00Z", "status": "aborted", "note": ["odd"], "stopReason": {"x": 1}}
    c = recover(RecoverInput(now="2026-12-13T12:01:00Z", current_run_id="r_now", runs=runs, applications=apps)).close_runs[0]
    assert c["note"].startswith("stopped before its report")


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


def _qp(**kw):
    from jobhunt.workflow import QueueLink
    base = dict(platforms=[Platform(name="LinkedIn"), Platform(name="Naukri", logged_in=False)], max_parallel=2)
    base.update(kw)
    base["queue"] = [QueueLink(**q) for q in base.get("queue", [])]
    return plan(PlanInput(**base))


def test_queue_links_go_to_the_company_site_lane_first_even_with_quick_apply_only():
    p = _qp(quick_apply_only=True, company_site_hunt=False,
            queue=[{"id": "q2", "url": "https://careers.example.com/jobs/2", "addedAt": "2026-12-13T05:00:00Z"},
                   {"id": "q1", "url": "https://www.naukri.com/job-listings-x-1", "addedAt": "2026-12-13T04:00:00Z"}])
    assert p.queue_lanes == {"Company site": ["q1", "q2"]}  # oldest first, every link validated and taken to the company's own site
    assert p.lanes[0] == "Company site" and p.waves[0][0] == "Company site" and p.company_site_lane is True
    assert p.queue_unrouted == []


def test_no_queue_keeps_the_plan_as_it_was():
    p = _qp(quick_apply_only=True, company_site_hunt=False)
    assert "Company site" not in p.lanes and p.queue_lanes == {} and p.new_platforms == []


def test_queue_link_on_an_unsaved_job_platform_is_proposed_as_a_platform():
    p = _qp(queue=[{"id": "q1", "url": "https://cutshort.io/job/ai-engineer-abc", "addedAt": "2026-12-13T04:00:00Z"},
                   {"id": "q2", "url": "https://www.linkedin.com/jobs/view/1", "addedAt": "2026-12-13T04:01:00Z"},
                   {"id": "q3", "url": "https://cutshort.io/job/other", "addedAt": "2026-12-13T04:02:00Z"}])
    assert p.new_platforms == [{"name": "Cutshort", "host": "cutshort.io", "queueId": "q1"}]  # once, and not LinkedIn (saved)
    assert p.queue_lanes["Company site"] == ["q1", "q2", "q3"]


def test_look_alike_host_is_not_a_job_platform():
    p = _qp(queue=[{"id": "q1", "url": "https://cutshort.io.evil.example/job", "addedAt": "2026-12-13T04:00:00Z"},
                   {"id": "q2", "url": "https://notcutshort.io/job", "addedAt": "2026-12-13T04:01:00Z"}])
    assert p.new_platforms == [] and p.queue_lanes["Company site"] == ["q1", "q2"]


def test_link_sent_back_to_its_platform_goes_to_that_lane_or_waits_for_sign_in():
    p = _qp(queue=[{"id": "q1", "url": "https://www.linkedin.com/jobs/view/1", "routeTo": "linkedin", "addedAt": "2026-12-13T04:00:00Z"},
                   {"id": "q2", "url": "https://www.naukri.com/job-listings-x-1", "routeTo": "Naukri", "addedAt": "2026-12-13T04:01:00Z"},
                   {"id": "q3", "url": "https://wellfound.com/jobs/1", "routeTo": "Wellfound", "addedAt": "2026-12-13T04:02:00Z"}])
    assert p.queue_lanes == {"LinkedIn": ["q1"]} and p.lanes[0] == "LinkedIn"
    assert [(u["id"], u["reason"]) for u in p.queue_unrouted] == [
        ("q2", "Naukri is signed out: sign in on the panel and the next run takes it"),
        ("q3", "Wellfound is not a saved platform yet: it was added to your platforms; sign in there and the next run takes it")]
    assert p.new_platforms == [{"name": "Wellfound", "host": "wellfound.com", "queueId": "q3"}]


def test_queue_link_that_is_not_a_web_link_is_not_routed():
    p = _qp(queue=[{"id": "q1", "url": "javascript:alert(1)"}, {"id": "q2", "url": ""}])
    assert p.queue_lanes == {} and [u["id"] for u in p.queue_unrouted] == ["q1", "q2"]
    assert all(u["reason"] == "not a web link: edit it on the panel" for u in p.queue_unrouted)


def test_undated_queue_links_come_after_dated_ones_in_the_order_given():
    p = _qp(queue=[{"id": "a", "url": "https://x.example/1"}, {"id": "b", "url": "https://x.example/2", "addedAt": "2026-12-13T04:00:00Z"},
                   {"id": "c", "url": "https://x.example/3", "addedAt": "soon"}])
    assert p.queue_lanes["Company site"] == ["b", "a", "c"]


def test_routed_back_to_company_site_goes_to_that_lane():
    p = _qp(queue=[{"id": "q1", "url": "https://x.example/1", "routeTo": "company site"}])
    assert p.queue_lanes == {"Company site": ["q1"]}


def test_disabled_platform_is_never_proposed_again_or_called_new():
    p = _qp(saved_platforms=["LinkedIn", "Naukri", "Cutshort"],
            queue=[{"id": "q1", "url": "https://cutshort.io/job/x", "addedAt": "2026-12-13T04:00:00Z"},
                   {"id": "q2", "url": "https://cutshort.io/job/y", "routeTo": "Cutshort", "addedAt": "2026-12-13T04:01:00Z"}])
    assert p.new_platforms == []
    assert p.queue_unrouted == [{"id": "q2", "reason": "Cutshort is turned off on the panel: turn it on and sign in, and the next run takes it"}]


def test_route_names_are_matched_through_the_link_and_board_hosts():
    for name in ("naukri.com", "Naukri.com", "NAUKRI"):
        p = _qp(platforms=[Platform(name="Naukri")], queue=[{"id": "q1", "url": "https://www.naukri.com/job-listings-x-1", "routeTo": name}])
        assert p.queue_lanes == {"Naukri": ["q1"]}, name
    # A name that is not a board still finds the platform the link is on.
    p = _qp(platforms=[Platform(name="LinkedIn")], queue=[{"id": "q1", "url": "https://www.linkedin.com/jobs/view/1", "routeTo": "LinkedIn Jobs"}])
    assert p.queue_lanes == {"LinkedIn": ["q1"]}


def test_null_fields_on_a_queue_doc_do_not_break_the_plan():
    p = _qp(queue=[{"id": "q1", "url": None, "routeTo": None}, {"id": "q2", "url": "https://x.example/2", "routeTo": None}])
    assert p.queue_lanes == {"Company site": ["q2"]} and [u["id"] for u in p.queue_unrouted] == ["q1"]


def test_company_site_lane_opened_only_for_the_queue_says_so():
    p = _qp(quick_apply_only=True, queue=[{"id": "q1", "url": "https://x.example/1"}])
    assert p.company_site_queue_only is True
    p = _qp(queue=[{"id": "q1", "url": "https://x.example/1"}])
    assert p.company_site_queue_only is False
    p = _qp(company_site_hunt=False, queue=[{"id": "q1", "url": "https://x.example/1"}])
    assert p.company_site_queue_only is True


def test_company_site_hunt_lane_still_waits_for_discovery_with_queue_links():
    p = _qp(company_site_hunt=True, quick_apply_only=False,
            queue=[{"id": "q1", "url": "https://careers.example.com/1", "addedAt": "2026-12-13T04:00:00Z"}])
    # The lane is open for the hunt anyway, so it keeps its place and gets the triaged jobs too.
    assert p.queue_lanes == {"Company site": ["q1"]} and p.company_site_queue_only is False
    assert p.lanes[-1] == "Company site" and p.lanes[0] != "Company site"


def test_saved_platform_names_match_job_boards_loosely():
    from jobhunt.workflow import Platform
    p = _qp(platforms=[Platform(name="LinkedIn Jobs"), Platform(name="Naukri.com", logged_in=False)],
            saved_platforms=["Indeed India"],
            queue=[{"id": "q1", "url": "https://www.linkedin.com/jobs/view/1", "routeTo": "LinkedIn", "addedAt": "2026-12-13T04:00:00Z"},
                   {"id": "q2", "url": "https://www.naukri.com/x", "routeTo": "naukri.com", "addedAt": "2026-12-13T04:01:00Z"},
                   {"id": "q3", "url": "https://in.indeed.com/viewjob?jk=1", "routeTo": "Indeed", "addedAt": "2026-12-13T04:02:00Z"}])
    assert p.new_platforms == []
    assert p.queue_lanes == {"LinkedIn Jobs": ["q1"]}
    why = {u["id"]: u["reason"] for u in p.queue_unrouted}
    assert why["q2"].startswith("Naukri.com is signed out") and why["q3"].startswith("Indeed India is turned off")


def _catchup_input(**kw):
    from jobhunt.workflow import CatchUpInput
    return CatchUpInput(**{"now": "2026-12-13T15:00:00Z", "interval_hours": 4, **kw})


@pytest.mark.parametrize("value", [None, "", "any", "Any time", "all day", "always", "24 hours", "none", False, [], {}, "00:00-24:00", [0, 23]])
def test_catchup_active_hours_any_means_no_limit(value):
    assert _catchup_input(active_hours=value).active_hours is None


@pytest.mark.parametrize("value, window", [
    ("daytime only (09:00 to 21:00)", (9, 21)),  # the wording setup-schedule offers
    ("Daytime only (09:00 to 21:00 in the user's timezone)", (9, 21)),
    ("daytime only", (9, 21)),
    ("daytime", (9, 21)),
    ("daytime only (08:00 to 20:00)", (8, 20)),
    ([9, 21], (9, 21)),  # what the panel writes
    (["9 AM", "9 PM"], (9, 21)),
    ({"start": "09:00", "end": "21:00"}, (9, 21)),
    ("9:30 AM to 9 PM", (10, 21)),
    ("21:00-02:00", (21, 2)),
    ("6 PM to 12 AM", (18, 24)),
])
def test_catchup_active_hours_saved_forms(value, window):
    assert _catchup_input(active_hours=value).active_hours == window


@pytest.mark.parametrize("value", ["weekends", "daytime from 8", "9-5", "25:00 to 26:00", [9], [9, 30], ["soon", 21], {"start": 9}, True, 9])
def test_catchup_active_hours_unreadable_is_refused(value):
    with pytest.raises(ValueError, match="active_hours"):
        _catchup_input(active_hours=value)


def test_catchup_stale_next_run_is_ignored():
    from jobhunt.workflow import catch_up
    assert catch_up(_catchup_input(next_run_at="2026-12-12T15:00:00Z")).catch_up is True
    assert catch_up(_catchup_input(next_run_at="2026-12-13T15:00:00Z")).catch_up is False


def test_catchup_blank_next_run_is_unknown():
    assert _catchup_input(next_run_at="").next_run_at is None


@pytest.mark.parametrize("value", [None, ""])
def test_catchup_null_budget_is_zero(value):
    assert _catchup_input(budget_minutes=value).budget_minutes == 0
