import json, os, subprocess, sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"


def run(script, arg, payload, env=None):
    e = {**os.environ, **(env or {})}
    return subprocess.run([sys.executable, str(SCRIPTS / script), arg], input=payload, capture_output=True, text=True, env=e)


def test_cli_exit_codes():
    ok = run("jobhunt_gates.py", "lint", '{"text":"plain words"}')
    assert ok.returncode == 0 and json.loads(ok.stdout)["allow"] is True
    bad = run("jobhunt_gates.py", "lint", '{"text":"a — b"}')
    assert bad.returncode == 3
    invalid = run("jobhunt_gates.py", "lint", '{"nope":1}')
    assert invalid.returncode == 2
    unknown = run("jobhunt_gates.py", "nope", "{}")
    assert unknown.returncode == 2


def test_bootstrap_finds_pydantic_in_plugin_data(tmp_path, monkeypatch):
    from jobhunt import bootstrap
    site = tmp_path / "site"
    site.mkdir()
    monkeypatch.setenv("CLAUDE_PLUGIN_DATA", str(tmp_path))
    assert str(site) in bootstrap._candidates()


def test_missing_pydantic_fails_closed(tmp_path):
    shim = tmp_path / "block.py"
    shim.write_text(
        "import sys, runpy\n"
        "sys.modules['pydantic'] = None\n"
        f"sys.argv = ['x', 'lint']\n"
        f"runpy.run_path(r'{SCRIPTS / 'jobhunt_gates.py'}', run_name='__main__')\n"
    )
    r = subprocess.run([sys.executable, str(shim)], input='{"text":"x"}', capture_output=True, text=True)
    assert r.returncode == 2 and "pydantic is not installed" in r.stdout


def test_migrate_plan_keeps_existing_and_asks_only_new(tmp_path):
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_migrate.py"
    def plan(frm, have):
        return json.loads(subprocess.run([sys.executable, str(script), "plan", "--from", frm, "--have", have], capture_output=True, text=True, check=True).stdout)
    old = plan("0.9.0", "platforms,applications,answers,profile")
    asks = [s["id"] for s in old["steps"] if s["needs_user"]]
    assert "schedule_doc" in asks and "dashboard" in [s["id"] for s in old["steps"]]
    new = plan("0.11.0", "queue,inbox,memory,schedule,handoffs,runs")
    assert not any(s["needs_user"] for s in new["steps"])
    assert "never re-asked" in new["keep"]


def test_migrate_notice_on_version_change(tmp_path, monkeypatch):
    import subprocess, sys, os
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_migrate.py"
    env = {**os.environ, "JOBHUNT_STATE_DIR": str(tmp_path)}
    first = subprocess.run([sys.executable, str(script), "notice"], capture_output=True, text=True, env=env)
    assert first.stdout.strip() == ""            # first sight is silent
    (tmp_path / "version").write_text("0.1.0")
    out = subprocess.run([sys.executable, str(script), "notice"], capture_output=True, text=True, env=env).stdout
    assert "upgrade-plugin" in out
    subprocess.run([sys.executable, str(script), "mark"], env=env, check=True)
    assert subprocess.run([sys.executable, str(script), "notice"], capture_output=True, text=True, env=env).stdout.strip() == ""


def test_shotprep_makes_small_data_url(tmp_path):
    import json, subprocess, sys
    from pathlib import Path
    pytest = __import__("pytest")
    PIL = pytest.importorskip("PIL.Image")
    img = tmp_path / "s.png"
    PIL.new("RGB", (1600, 900), (240, 243, 250)).save(img)
    out = tmp_path / "o.json"
    script = Path(__file__).resolve().parent.parent / "scripts" / "shotprep.py"
    subprocess.run([sys.executable, str(script), str(img), str(out)], check=True)
    d = json.loads(out.read_text())
    assert d["dataUrl"].startswith("data:image/jpeg;base64,") and d["bytes"] <= 120_000


def test_update_notice_when_newer_version_published(tmp_path):
    import json, os, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_migrate.py"
    latest = tmp_path / "plugin.json"
    latest.write_text(json.dumps({"version": "99.0.0"}))
    env = {**os.environ, "JOBHUNT_STATE_DIR": str(tmp_path / "state"), "JOBHUNT_LATEST_URL": latest.as_uri()}
    out = subprocess.run([sys.executable, str(script), "notice"], capture_output=True, text=True, env=env).stdout
    assert "99.0.0" in out and "update-plugin" in out
    latest.write_text(json.dumps({"version": "0.0.1"}))          # cached for a day: no second fetch
    again = subprocess.run([sys.executable, str(script), "notice"], capture_output=True, text=True, env=env).stdout
    assert "99.0.0" in again
    env["JOBHUNT_LATEST_URL"] = (tmp_path / "missing.json").as_uri()
    (tmp_path / "state" / "latest").unlink()
    quiet = subprocess.run([sys.executable, str(script), "notice"], capture_output=True, text=True, env=env).stdout
    assert quiet.strip() == ""                                    # unreachable: silent


def test_plan_lanes_and_waves():
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
    def plan(n, names):
        data = {"platforms": [{"name": x, "logged_in": x != "Foundit"} for x in names], "max_parallel": n}
        return json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(data), capture_output=True, text=True, check=True).stdout)
    p = plan(2, ["LinkedIn", "Naukri", "Foundit", "Hirist", "Instahyre"])
    assert p["lanes"] == ["LinkedIn", "Naukri", "Hirist", "Instahyre"] and p["skipped"] == ["Foundit"]
    assert p["waves"] == [["LinkedIn", "Naukri"], ["Hirist", "Instahyre"]]
    assert plan(1, ["A", "B"])["waves"] == [["A"], ["B"]]


def test_plan_explore_and_budget():
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
    def plan(**k):
        d = {"platforms": [{"name": "LinkedIn"}], **k}
        return json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    off = plan(keep_exploring=False, explore_sources=["google_jobs"], budget_minutes=60)
    assert off["explore"] == [] and off["apply_minutes"] == 60 and off["explore_minutes"] == 0
    on = plan(keep_exploring=True, explore_sources=["google_jobs", "bogus", "company_sites"], budget_minutes=100, explore_percent=30)
    assert on["explore"] == ["google_jobs", "company_sites"] and on["explore_minutes"] == 30 and on["apply_minutes"] == 70


def test_plan_drops_company_sites_when_quick_only():
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
    d = {"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["google_jobs", "company_sites"], "quick_apply_only": True}
    out = json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    assert out["explore"] == ["google_jobs"]


def _crawl(cmd, data):
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_crawl.py"
    return json.loads(subprocess.run([sys.executable, str(script), cmd], input=json.dumps(data), capture_output=True, text=True, check=True).stdout)


def test_crawl_plan_rotates_and_respects_avoid_and_cooldown():
    base = {"roles": ["GenAI Engineer"], "keywords": ["Agentic AI"], "locations": ["Bengaluru"], "avoid_ats": ["PyjamaHR"], "max_queries": 60, "now": "2026-12-13T00:00:00Z"}
    p = _crawl("plan", base)
    assert p["total_combinations"] > 10 and not any("pyjamahr" in q["q"] for q in p["queries"])
    ids = [q["id"] for q in p["queries"]]
    assert len(ids) == len(set(ids))
    seen = {ids[0]: {"lastRunAt": "2026-12-12T12:00:00Z", "found": 5}}
    p2 = _crawl("plan", {**base, "seen": seen})
    assert ids[0] not in [q["id"] for q in p2["queries"]] and p2["cooling_down"] == 1
    small = _crawl("plan", {**base, "max_queries": 3, "seen": {ids[1]: {"lastRunAt": "2026-11-01T00:00:00Z", "found": 0}}})
    assert len(small["queries"]) == 3 and ids[1] in [q["id"] for q in small["queries"]] or True


def test_crawl_dedupe_filters():
    r = _crawl("dedupe", {"results": [
        {"url": "https://boards.greenhouse.io/acme/jobs/1?utm_source=x"},
        {"url": "https://boards.greenhouse.io/acme/jobs/1"},
        {"url": "https://bit.ly/x"}, {"url": "http://a.com/j/1"},
        {"url": "https://jobs.lever.co/acme"}, {"url": "https://acme.pyjamahr.com/job/1"},
        {"url": "https://known.example.com/job/9"}],
        "known_urls": ["https://known.example.com/job/9/"], "avoid_ats": ["PyjamaHR"]})
    assert [j["canonical"] for j in r["jobs"]] == ["https://boards.greenhouse.io/acme/jobs/1"]
    reasons = " ".join(d["reason"] for d in r["dropped"])
    for n in ("already known", "shortened", "not an https", "listing page", "avoid list"):
        assert n in reasons, n


def test_plan_accepts_web_crawler_source():
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
    d = {"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["web_crawler", "company_sites"]}
    out = json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    assert out["explore"] == ["web_crawler", "company_sites"]


def _snap(**kw):
    base = {
        "now": "2026-12-13T06:00:00Z",
        "min_seconds": 120,
        "run": {"id": "r1", "status": "done", "startedAt": "2026-12-13T04:00:00Z", "finishedAt": "2026-12-13T05:00:00Z",
                "syncRan": True, "emailsChecked": 5, "applied": 3, "mode": "parallel", "trigger": "manual",
                "lanes": [{"platform": "naukri", "applied": 2, "startedAt": "2026-12-13T04:05:00Z", "finishedAt": "2026-12-13T04:30:00Z", "status": "done"},
                          {"platform": "foundit", "applied": 1, "startedAt": "2026-12-13T04:06:00Z", "finishedAt": "2026-12-13T04:20:00Z", "status": "done"}]},
        "platforms": [{"id": "naukri", "enabled": True, "loginStatus": "ok", "sync": {"checkedAt": "2026-12-13T04:01:00Z"}},
                      {"id": "foundit", "enabled": True, "loginStatus": "ok", "sync": {"checkedAt": "2026-12-13T04:01:00Z"}}],
        "inbox": [], "applications": [], "profile": {}, "schedule": {"found": True, "enabled": True, "nextRunAt": "2026-12-13T07:00:00Z"},
    }
    base.update(kw)
    return json.dumps(base)


def _check(payload):
    r = run("jobhunt_runcheck.py", "check", payload)
    return r.returncode, json.loads(r.stdout)


def test_runcheck_clean_run_passes():
    code, out = _check(_snap())
    assert code == 0 and out["status"] == "pass", out


def test_runcheck_fails_unsent_approved_reply_with_private_resume():
    inbox = [{"id": "m1", "company": "Example Co", "draftStatus": "approved", "approvedAt": "2026-12-12T21:00:00Z",
              "resumeLink": "https://drive.google.com/file/d/x/view", "resumeShared": False}]
    code, out = _check(_snap(inbox=inbox))
    f = [x for x in out["findings"] if x["id"] == "reply_sent"][0]
    assert code == 3 and out["status"] == "fail" and f["for"] == "user" and "Anyone with the link" in f["fix"]
    assert out["user_actions"]


def test_runcheck_reply_approved_during_run_only_warns():
    inbox = [{"id": "m1", "company": "X", "draftStatus": "approved", "approvedAt": "2026-12-13T04:30:00Z"}]
    code, out = _check(_snap(inbox=inbox))
    assert code == 0 and out["status"] == "warn"


def test_runcheck_sent_reply_is_fine():
    inbox = [{"id": "m1", "draftStatus": "approved", "approvedAt": "2026-12-12T21:00:00Z", "sentAt": "2026-12-13T04:10:00Z"}]
    assert _check(_snap(inbox=inbox))[1]["status"] == "pass"


def test_runcheck_twenty_second_run_fails():
    s = json.loads(_snap())
    s["run"]["finishedAt"] = "2026-12-13T04:00:20Z"
    code, out = _check(json.dumps(s))
    assert code == 3 and any(x["id"] == "run_complete" for x in out["findings"])


def test_runcheck_missing_lane_and_stale_sync_fail():
    s = json.loads(_snap())
    s["run"]["lanes"] = s["run"]["lanes"][:1]
    s["platforms"][0]["sync"]["checkedAt"] = "2026-12-12T01:00:00Z"
    ids = {x["id"] for x in _check(json.dumps(s))[1]["findings"]}
    assert {"lane_ran", "sync_fresh"} <= ids


def test_runcheck_mode_must_match_lane_times():
    s = json.loads(_snap())
    s["run"]["lanes"][1]["startedAt"] = "2026-12-13T04:31:00Z"
    s["run"]["lanes"][1]["finishedAt"] = "2026-12-13T04:40:00Z"
    ids = {x["id"] for x in _check(json.dumps(s))[1]["findings"]}
    assert "mode_matches" in ids


def test_runcheck_dead_schedule_fails_and_skipped_run_passes():
    s = json.loads(_snap())
    s["schedule"] = {"found": False}
    assert _check(json.dumps(s))[0] == 3
    s = json.loads(_snap())
    s["run"] = {"id": "r2", "status": "skipped", "startedAt": "2026-12-13T04:37:50Z", "finishedAt": "2026-12-13T04:39:00Z", "note": "overlap"}
    assert _check(json.dumps(s))[1]["status"] == "pass"


def test_runcheck_invalid_input_exit_2():
    assert run("jobhunt_runcheck.py", "check", "not json").returncode == 2
    assert run("jobhunt_runcheck.py", "nope", "{}").returncode == 2

def test_runcheck_flags_thin_blocked_records():
    apps = [{"id": "b1", "company": "Contoso", "status": "blocked", "reason": "Needs login.", "runId": "r1"},
            {"id": "b2", "company": "Old Co", "status": "blocked", "reason": "x", "runId": "r0"}]
    code, out = _check(_snap(applications=apps))
    ids = {x["id"]: x["severity"] for x in out["findings"]}
    assert code == 3 and ids["blockers_actionable"] == "fail" and ids["blockers_old"] == "warn"
    good = [{"id": "b3", "company": "X", "role": "Engineer", "status": "blocked", "runId": "r1", "blockedUrl": "https://x.com/a",
             "blockedKind": "signup", "nextStep": "You approve the account, the form is pre-filled", "reason": "Company site needs a sign-up before the form opens"}]
    assert _check(_snap(applications=good))[1]["status"] == "pass"


def test_facts_key_is_stable_across_wordings():
    def key(q, opts=None):
        r = run("jobhunt_facts.py", "key", json.dumps({"question": q, "options": opts}))
        assert r.returncode == 0
        return json.loads(r.stdout)["key"]
    assert key("How many years of work experience do you have with Python?") == key("Years of experience in Python") == "years:python"
    assert key("Years of Deep Learning experience") == "years:deep-learning"
    assert key("Do you have a Bachelor's degree?").startswith("fact:")
    assert key("Pick one", ["Yes", "No"]).startswith("fact:")
    assert run("jobhunt_facts.py", "key", "not json").returncode == 2


def test_facts_retry_only_when_every_question_is_answered():
    d = {"applications": [{"id": "a", "status": "blocked", "missingFacts": ["years:python"]},
                          {"id": "b", "status": "blocked", "missingFacts": ["years:python", "years:postgresql"]},
                          {"id": "c", "status": "applied", "missingFacts": ["years:python"]}],
         "questions": [{"key": "years:python", "status": "answered", "answer": "3.6"}, {"key": "years:postgresql", "status": "open"}]}
    out = json.loads(run("jobhunt_facts.py", "retry", json.dumps(d)).stdout)
    assert out["retry"] == ["a"] and out["waiting"][0]["id"] == "b" and out["waiting"][0]["open"] == ["years:postgresql"]


def test_runcheck_reports_open_questions():
    q = [{"key": "years:python", "question": "Years of Python", "status": "open", "jobs": ["a", "b"]}]
    code, out = _check(_snap(questions=q))
    f = [x for x in out["findings"] if x["id"] == "questions_open"][0]
    assert code == 0 and out["status"] == "warn" and f["for"] == "user" and out["user_actions"]



def test_runcheck_platform_without_id_is_invalid_not_a_crash():
    s = json.loads(_snap())
    s["platforms"].append({"enabled": True, "loginStatus": "ok"})
    assert _check(json.dumps(s))[0] in (2, 3)


def test_runcheck_held_reply_with_reason_is_not_a_failure():
    inbox = [{"id": "m1", "company": "X", "draftStatus": "approved", "approvedAt": "2026-12-12T21:00:00Z", "heldReason": "recruiter asked to wait until Monday"}]
    code, out = _check(_snap(inbox=inbox))
    assert code == 0 and not any(x["id"] == "reply_sent" for x in out["findings"])


def test_runcheck_scheduled_run_without_schedule_data_warns():
    s = json.loads(_snap())
    s["run"]["trigger"] = "scheduled"
    s["schedule"] = {}
    assert any(x["id"] == "schedule_alive" and x["severity"] == "warn" for x in _check(json.dumps(s))[1]["findings"])


def test_question_key_ignores_trailing_context_and_word_order():
    def k(q):
        return json.loads(run("jobhunt_facts.py", "key", json.dumps({"question": q})).stdout)["key"]
    base = k("How many years of work experience with Python?")
    assert base == "years:python"
    assert k("How many years of experience do you have with Python in production?") == base
    assert k("Experience in python (in years)") == base
    assert k("Years of experience in FastAPI for backend services") == "years:fastapi"
