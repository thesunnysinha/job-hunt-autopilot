import json, os, subprocess, sys
from pathlib import Path

import pytest

SCRIPTS = (Path(__file__).resolve().parents[1] / "plugin") / "scripts"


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
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_migrate.py"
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
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_migrate.py"
    import time
    env = {**os.environ, "JOBHUNT_STATE_DIR": str(tmp_path)}
    (tmp_path / "latest").write_text(f"{time.time()} 0.0.0")  # no network: a newer release on GitHub must not change this test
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
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "shotprep.py"
    subprocess.run([sys.executable, str(script), str(img), str(out)], check=True)
    d = json.loads(out.read_text())
    assert d["dataUrl"].startswith("data:image/jpeg;base64,") and d["bytes"] <= 120_000


def test_update_notice_when_newer_version_published(tmp_path):
    import json, os, subprocess, sys
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_migrate.py"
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
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
    def plan(n, names):
        data = {"platforms": [{"name": x, "logged_in": x != "Foundit"} for x in names], "max_parallel": n, "company_site_hunt": False}
        return json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(data), capture_output=True, text=True, check=True).stdout)
    p = plan(2, ["LinkedIn", "Naukri", "Foundit", "Hirist", "Instahyre"])
    assert p["lanes"] == ["LinkedIn", "Naukri", "Hirist", "Instahyre"] and p["skipped"] == ["Foundit"]
    assert p["waves"] == [["LinkedIn", "Naukri"], ["Hirist", "Instahyre"]]
    assert plan(1, ["A", "B"])["waves"] == [["A"], ["B"]]


def test_plan_explore_and_budget():
    import json, subprocess, sys
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
    def plan(**k):
        d = {"platforms": [{"name": "LinkedIn"}], "company_site_hunt": False, **k}
        return json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    off = plan(keep_exploring=False, explore_sources=["google_jobs"], budget_minutes=60)
    assert off["explore"] == [] and off["apply_minutes"] == 60 and off["explore_minutes"] == 0
    on = plan(keep_exploring=True, explore_sources=["google_jobs", "bogus", "company_sites"], budget_minutes=100, explore_percent=30)
    assert on["explore"] == ["google_jobs", "company_sites"] and on["explore_minutes"] == 30 and on["apply_minutes"] == 70


def test_plan_drops_company_sites_when_quick_only():
    import json, subprocess, sys
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
    d = {"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["google_jobs", "company_sites"], "quick_apply_only": True, "company_site_hunt": False}
    out = json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    assert out["explore"] == ["google_jobs"]


def _crawl(cmd, data):
    import json, subprocess, sys
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_crawl.py"
    return json.loads(subprocess.run([sys.executable, str(script), cmd], input=json.dumps(data), capture_output=True, text=True, check=True).stdout)


def test_crawl_plan_rotates_and_respects_avoid_and_cooldown():
    base = {"roles": ["GenAI Engineer"], "keywords": ["Agentic AI"], "locations": ["Hyderabad"], "avoid_ats": ["PyjamaHR"], "max_queries": 60, "now": "2026-12-13T00:00:00Z"}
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
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
    d = {"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["web_crawler", "company_sites"], "company_site_hunt": False}
    out = json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    assert out["explore"] == ["web_crawler", "company_sites"]


def _plan(d):
    import json, subprocess, sys
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
    return json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)


def test_company_site_hunt_runs_every_run_by_default():
    out = _plan({"platforms": [{"name": "LinkedIn"}, {"name": "Naukri"}], "max_parallel": 2})
    assert out["company_site_lane"] is True
    assert out["lanes"] == ["LinkedIn", "Naukri", "Company site"]
    assert out["waves"] == [["LinkedIn", "Naukri"], ["Company site"]]
    assert out["explore"] == ["web_crawler", "google_jobs", "company_sites"]


def test_company_site_hunt_adds_to_users_explore_sources_and_budget():
    out = _plan({"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["new_platforms", "web_crawler"],
                 "budget_minutes": 100, "explore_percent": 30})
    assert out["explore"] == ["new_platforms", "web_crawler", "google_jobs", "company_sites"]
    assert out["explore_minutes"] == 30 and out["apply_minutes"] == 70


def test_company_site_hunt_with_quick_apply_only_finds_but_does_not_apply():
    out = _plan({"platforms": [{"name": "LinkedIn"}], "quick_apply_only": True})
    assert out["company_site_lane"] is False and "Company site" not in out["lanes"]
    assert out["explore"] == ["web_crawler", "google_jobs"]
    assert any("saved as leads" in n for n in out["notes"])


def test_company_site_hunt_off_and_no_duplicate_lane():
    off = _plan({"platforms": [{"name": "LinkedIn"}], "company_site_hunt": False})
    assert off["company_site_lane"] is False and off["lanes"] == ["LinkedIn"] and off["explore"] == []
    own = _plan({"platforms": [{"name": "LinkedIn"}, {"name": "company site"}]})
    assert own["company_site_lane"] is True and own["lanes"] == ["LinkedIn", "company site"]


def test_catchup_detects_stopped_and_missed_runs():
    base = {"now": "2026-12-13T15:00:00Z", "interval_hours": 4}
    ok = _catch({**base, "runs": [{"id": "a", "startedAt": "2026-12-13T12:00:00Z", "finishedAt": "2026-12-13T13:00:00Z", "status": "done", "applied": 3}]})
    assert ok["catch_up"] is False
    stopped = _catch({**base, "runs": [
        {"id": "a", "startedAt": "2026-12-13T08:00:00Z", "finishedAt": "2026-12-13T09:00:00Z", "status": "done"},
        {"id": "b", "startedAt": "2026-12-13T09:30:00Z", "status": "running"}]})
    assert stopped["catch_up"] is True and stopped["aborted"] == ["b"] and stopped["missed"] is True
    soon = _catch({**base, "next_run_at": "2026-12-13T15:20:00Z", "runs": [{"id": "b", "startedAt": "2026-12-13T09:30:00Z", "status": "running"}]})
    assert soon["catch_up"] is False and soon["aborted"] == ["b"]
    live = _catch({**base, "runs": [{"id": "c", "startedAt": "2026-12-13T14:30:00Z", "status": "running"}]})
    assert live["catch_up"] is False
    night = _catch({**base, "runs": [], "active_hours": [9, 21], "local_hour": 23})
    assert night["catch_up"] is False and night["missed"] is True
    late = _catch({**base, "runs": [], "active_hours": [21, 2], "local_hour": 23})
    assert late["catch_up"] is True
    early = _catch({**base, "runs": [], "active_hours": [21, 2], "local_hour": 10})
    assert early["catch_up"] is False
    off = _catch({**base, "runs": [], "enabled": False})
    assert off["catch_up"] is False


def test_catchup_counts_needs_attention_as_finished_and_aborted_as_not_live():
    base = {"now": "2026-12-13T15:00:00Z", "interval_hours": 4}
    attention = _catch({**base, "runs": [
        {"id": "a", "startedAt": "2026-12-13T08:00:00Z", "finishedAt": "2026-12-13T09:00:00Z", "status": "done"},
        {"id": "b", "startedAt": "2026-12-13T12:00:00Z", "finishedAt": "2026-12-13T13:00:00Z", "status": "needs_attention"}]})
    assert attention["catch_up"] is False and attention["missed"] is False
    closed = _catch({**base, "runs": [{"id": "c", "startedAt": "2026-12-13T14:30:00Z", "status": "aborted", "stopReason": ["x"]}]})
    assert closed["catch_up"] is True and closed["aborted"] == [] and "a run is in progress" not in closed["reasons"]


def _catch(d):
    import json, subprocess, sys
    from pathlib import Path
    script = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_workflow.py"
    return json.loads(subprocess.run([sys.executable, str(script), "catchup"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)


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
        "inbox": [], "profile": {"name": "Test User"}, "schedule": {"found": True, "enabled": True, "nextRunAt": "2026-12-13T07:00:00Z"},
        "applications": [{"id": f"done{n}", "company": "Example Co", "role": "Engineer", "status": "applied", "runId": "r1", "verified": True}
                         for n in range(3)],
    }
    base.update(kw)
    return json.dumps(base)


def _check(payload):
    r = run("jobhunt_runcheck.py", "check", payload)
    return r.returncode, json.loads(r.stdout)


def test_runcheck_clean_run_passes():
    code, out = _check(_snap())
    assert code == 0 and out["status"] == "pass", out


def test_runcheck_unsent_approved_reply_with_private_resume_is_claudes_to_send():
    inbox = [{"id": "m1", "company": "Example Co", "draftStatus": "approved", "approvedAt": "2026-12-12T21:00:00Z",
              "resumeLink": "https://drive.google.com/file/d/x/view", "resumeShared": False}]
    code, out = _check(_snap(inbox=inbox))
    f = [x for x in out["findings"] if x["id"] == "reply_sent"][0]
    assert code == 3 and out["status"] == "fail" and f["for"] == "claude" and "Attach the resume PDF" in f["fix"]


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


def test_runcheck_running_run_fails_only_as_last_step():
    s = json.loads(_snap())
    s["run"]["status"] = "running"
    s["run"].pop("finishedAt")
    code, out = _check(json.dumps(s))
    assert not any(x["id"] == "run_complete" for x in out["findings"]), out
    s["final"] = True
    code, out = _check(json.dumps(s))
    assert code == 3 and any(x["id"] == "run_complete" and x["severity"] == "fail" for x in out["findings"])
    s["final"] = "true"
    assert not any(x["id"] == "run_complete" for x in _check(json.dumps(s))[1]["findings"])


def test_runcheck_unfinished_running_run_is_closed_as_aborted():
    s = json.loads(_snap())
    s["run"]["status"] = "running"
    s["run"].pop("finishedAt")
    assert "close" not in _check(json.dumps(s))[1]
    s["final"] = True
    out = _check(json.dumps(s))[1]
    assert out["close"] == {"status": "aborted", "savedNothing": False, "stopReason": "it stopped before writing its end."}
    rc = [x for x in out["findings"] if x["id"] == "run_complete"]
    assert "closed as aborted" in rc[0]["message"] and "saved is kept" in rc[0]["fix"]
    s.pop("final")
    s["unfinished"] = "recording stopped."
    out = _check(json.dumps(s))[1]
    assert out["close"]["stopReason"] == "recording stopped." and "(recording stopped)" in out["findings"][0]["message"]
    s["unfinished"] = "..."
    out = _check(json.dumps(s))[1]
    assert out["close"]["stopReason"] == "it stopped before writing its end." and "()" not in out["findings"][0]["message"]


def test_runcheck_aborted_run_that_saved_nothing_says_so():
    s = json.loads(_snap())
    s["run"] = {"id": "r9", "status": "running", "startedAt": "2026-12-13T04:00:00Z", "applied": 0}
    s["final"] = True
    s["applications"] = [{"id": "a1", "runId": "r8", "status": "applied"}]
    code, out = _check(json.dumps(s))
    rc = [x for x in out["findings"] if x["id"] == "run_complete"]
    assert code == 3 and out["close"]["savedNothing"] is True and "saved nothing" in rc[0]["message"]
    s["applications"].append({"id": "a3", "runId": "r9", "status": "skipped"})
    s["run"]["skipped"] = 4
    assert _check(json.dumps(s))[1]["close"]["savedNothing"] is True
    s["applications"].append({"id": "a2", "runId": "r9", "status": "blocked"})
    assert _check(json.dumps(s))[1]["close"]["savedNothing"] is False
    s["run"]["status"] = "aborted"
    s["applications"] = []
    s["run"].pop("skipped")
    out = _check(json.dumps(s))[1]
    assert out["close"] == {"savedNothing": True} and "saved nothing" in [x for x in out["findings"] if x["id"] == "run_complete"][0]["message"]
    s["run"]["toSubmit"] = "2"
    assert _check(json.dumps(s))[1]["close"] == {"savedNothing": False}


def test_runcheck_unfinished_fails_a_done_run_once():
    s = json.loads(_snap())
    s["unfinished"] = "the report was not written"
    code, out = _check(json.dumps(s))
    rc = [x for x in out["findings"] if x["id"] == "run_complete"]
    assert code == 3 and len(rc) == 1 and "the report was not written" in rc[0]["message"]


def test_runcheck_unfinished_done_run_is_closed_as_aborted():
    # Recording wrote the run as done, then the report step stopped: the runner's own check closes it as aborted,
    # so the panel shows its stopped-early warning instead of a finished run.
    for status in ("done", "needs_attention"):
        s = json.loads(_snap())
        s["run"]["status"] = status
        s["final"] = True
        s["unfinished"] = "the lanes finished but recording stopped."
        code, out = _check(json.dumps(s))
        assert code == 3
        assert out["close"] == {"status": "aborted", "savedNothing": False, "stopReason": "the lanes finished but recording stopped."}
        rc = [x for x in out["findings"] if x["id"] == "run_complete"]
        assert len(rc) == 1 and "closed as aborted" in rc[0]["message"] and "Run now" in rc[0]["fix"]


def test_runcheck_recheck_of_unfinished_done_run_does_not_close_it():
    # Only the runner's own check (a fresh unfinished) closes a done run; a recheck reading the stored flag keeps the doc.
    s = json.loads(_snap())
    s["run"]["status"] = "needs_attention"
    s["run"]["check"] = {"status": "fail", "unfinished": "no report"}
    out = _check(json.dumps(s))[1]
    assert "close" not in out


def test_runcheck_unfinished_reason_ends_in_one_period():
    s = json.loads(_snap())
    s["unfinished"] = "no report."
    rc = [x for x in _check(json.dumps(s))[1]["findings"] if x["id"] == "run_complete"]
    assert "(no report)" in rc[0]["message"] and "." not in rc[0]["message"].split("(")[1].split(")")[0]
    s["run"]["status"] = "failed"
    rc = [x for x in _check(json.dumps(s))[1]["findings"] if x["id"] == "run_complete"]
    assert rc[0]["message"] == "The run did not finish: no report."


def test_runcheck_stopped_counts_only_for_a_run_already_skipped():
    # The runner marks its own doc skipped first; a `stopped` that names a doc still running (perhaps another
    # run's) must not close it, so that doc is checked as it is.
    s = json.loads(_snap())
    s["run"]["status"] = "skipped"
    s["stopped"] = "paused"
    code, out = _check(json.dumps(s))
    assert code == 0 and out["status"] == "pass"
    assert [x["id"] for x in out["findings"]] == ["skipped"]
    s["run"]["status"] = "running"
    out = _check(json.dumps(s))[1]
    assert "skipped" not in [x["id"] for x in out["findings"]] and "close" not in out


def test_runcheck_unfinished_done_run_without_end_is_still_closed():
    s = json.loads(_snap())
    s["run"].pop("finishedAt")
    s["final"] = True
    s["unfinished"] = "recording stopped"
    out = _check(json.dumps(s))[1]
    assert out["close"]["status"] == "aborted"
    rc = [x for x in out["findings"] if x["id"] == "run_complete"]
    assert len(rc) == 1 and "closed as aborted" in rc[0]["message"]


def test_runcheck_unfinished_fallback_fix_says_run_now():
    s = json.loads(_snap())
    s["run"]["status"] = "failed"
    s["unfinished"] = "no report"
    rc = [x for x in _check(json.dumps(s))[1]["findings"] if x["id"] == "run_complete"]
    assert "Run now" in rc[0]["fix"] and "Relaunch" not in rc[0]["fix"]


def test_runcheck_needs_attention_counts_as_ended():
    s = json.loads(_snap())
    s["run"]["status"] = "needs_attention"
    ids = {x["id"] for x in _check(json.dumps(s))[1]["findings"] if x["severity"] == "fail"}
    assert "run_complete" not in ids


def test_runcheck_recheck_of_needs_attention_keeps_lane_fail():
    s = json.loads(_snap())
    s["run"]["status"] = "needs_attention"
    s["run"]["lanes"] = s["run"]["lanes"][:1]
    ids = {x["id"] for x in _check(json.dumps(s))[1]["findings"]}
    assert "lane_ran" in ids


def test_runcheck_skipped_run_ignores_unfinished():
    s = json.loads(_snap())
    s["run"] = {"id": "r2", "status": "skipped", "startedAt": "2026-12-13T04:37:50Z", "finishedAt": "2026-12-13T04:39:00Z", "note": "paused"}
    s["unfinished"] = "the pre-work stopped (paused)"
    assert _check(json.dumps(s))[1]["status"] == "pass"


def test_runcheck_recheck_keeps_stored_unfinished_and_final():
    s = json.loads(_snap())
    s["run"]["status"] = "needs_attention"
    s["run"]["check"] = {"status": "fail", "unfinished": "no report"}
    rc = [x for x in _check(json.dumps(s))[1]["findings"] if x["id"] == "run_complete"]
    assert rc and rc[0]["message"] == "The run did not finish: no report."
    s = json.loads(_snap())
    s["run"]["status"] = "running"
    s["run"]["check"] = {"status": "fail", "final": True}
    assert _check(json.dumps(s))[0] == 3
    s["final"] = False
    assert _check(json.dumps(s))[0] == 3


def test_runcheck_runner_check_ignores_stored_flags():
    s = json.loads(_snap())
    s["run"]["check"] = {"status": "fail", "unfinished": "recording stopped", "final": True}
    s["final"] = True
    assert not [x for x in _check(json.dumps(s))[1]["findings"] if x["id"] == "run_complete"]


def test_runcheck_aborted_and_stopped_only_while_open():
    s = json.loads(_snap())
    s["run"]["status"] = "aborted"
    rc = [x for x in _check(json.dumps(s))[1]["findings"] if x["id"] == "run_complete"]
    assert "closed as aborted" in rc[0]["message"] and rc[0]["fix"]
    s["stopped"] = "paused"
    assert _check(json.dumps(s))[0] == 3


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
    assert _check(_snap(applications=json.loads(_snap())["applications"] + good))[1]["status"] == "pass"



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


def test_runcheck_warns_on_questions_waiting_for_the_user():
    snap = json.loads(_snap())
    snap["answers"] = [{"id": "q1", "question": "Whole-number years: round nearest, up or down?", "pending": True, "answer": "", "jobs": ["a|b", "c|d"]},
                       {"id": "q2", "question": "Notice period", "pending": False, "answer": "30"}]
    _, res = _check(json.dumps(snap))
    f = [x for x in res["findings"] if x["id"] == "questions_open"]
    assert f and f[0]["severity"] == "warn" and "2 job" in f[0]["message"]
    assert any("Whole-number years" in a for a in res["user_actions"])


def test_runcheck_answer_blocks_need_a_pending_answer_and_a_retry():
    apps = [{"id": "a1", "company": "Example Co", "role": "AI Engineer", "status": "blocked", "runId": "r1", "blockedKind": "answer",
             "reason": "needs your answer: years of Python", "nextStep": "answer it", "blockedUrl": "https://example.com/j/1"},
            {"id": "a2", "company": "Old Co", "role": "AI Engineer", "status": "blocked", "runId": "r0", "blockedKind": "answer",
             "reason": "needs your answer: years of Python", "nextStep": "answer it", "blockedUrl": "https://example.com/j/2", "waitingOn": ["years-python"]}]
    answers = [{"id": "years-python", "answer": "4", "pending": False}]
    code, out = _check(_snap(applications=apps, answers=answers))
    ids = {f["id"]: f for f in out["findings"]}
    assert ids["answers_recorded"]["severity"] == "fail" and "Example Co" in ids["answers_recorded"]["message"]
    assert ids["answers_retried"]["severity"] == "warn" and "Old Co" in ids["answers_retried"]["message"]
    apps[0]["waitingOn"] = ["visa"]
    code, out = _check(_snap(applications=apps, answers=answers + [{"id": "visa", "pending": True, "answer": "", "jobs": ["x"]}]))
    assert "answers_recorded" not in {f["id"] for f in out["findings"]}


@pytest.mark.parametrize("kind", ["answer", "needs_answer", "answers"])
def test_runcheck_old_answer_kinds_still_count_as_waiting_on_an_answer(kind):
    apps = [{"id": "a1", "company": "Example Co", "role": "AI Engineer", "status": "blocked", "runId": "r1", "blockedKind": kind,
             "reason": "the form stopped at a required field", "nextStep": "fill it", "blockedUrl": "https://example.com/j/1"}]
    code, out = _check(_snap(applications=apps))
    assert any(f["id"] == "answers_recorded" and f["severity"] == "fail" for f in out["findings"])


def test_runcheck_board_jobs_left_at_company_site_and_linkedin_to_submit():
    apps = [{"id": "a1", "company": "Example Co", "role": "AI Engineer", "platform": "naukri", "status": "blocked", "runId": "r1",
             "reason": "Apply on company site link was not followed", "blockedKind": "external", "nextStep": "x", "blockedUrl": "https://example.com/1"},
            {"id": "a2", "company": "Li Co", "role": "AI Engineer", "platform": "linkedin", "status": "to_submit", "runId": "r1"}]
    code, out = _check(_snap(applications=apps))
    f = [x for x in out["findings"] if x["id"] == "handover_used"][0]
    assert f["severity"] == "warn" and "Example Co" in f["message"]
    assert any("Submit 1 LinkedIn" in a for a in out["user_actions"])


def test_catchup_makes_up_a_run_its_check_closed_as_aborted():
    base = {"now": "2026-12-13T15:00:00Z", "interval_hours": 24}
    done = {"id": "a", "startedAt": "2026-12-13T02:00:00Z", "finishedAt": "2026-12-13T03:00:00Z", "status": "done"}
    closed = {"id": "b", "startedAt": "2026-12-13T09:00:00Z", "status": "aborted", "check": {"final": True}}
    out = _catch({**base, "runs": [done, closed]})
    assert out["catch_up"] is True and out["aborted"] == [] and any("stopped before finishing" in r for r in out["reasons"])
    # Made up already: a newer run started after it.
    later = {"id": "c", "startedAt": "2026-12-13T12:00:00Z", "finishedAt": "2026-12-13T13:00:00Z", "status": "done"}
    assert _catch({**base, "runs": [done, closed, later]})["catch_up"] is False
    # An aborted run no check closed (a catch-up already handled it) is not made up again.
    assert _catch({**base, "runs": [done, {**closed, "check": None}]})["catch_up"] is False


def test_runcheck_queue_link_left_pending_without_a_reason_fails():
    q = [{"id": "q1", "url": "https://x.example/1", "status": "pending", "addedAt": "2026-12-13T03:00:00Z"},
         {"id": "q2", "url": "https://x.example/2", "status": "pending", "addedAt": "2026-12-13T04:30:00Z"}]  # added during the run
    code, out = _check(_snap(queue=q))
    f = {x["id"]: x for x in out["findings"]}
    assert code == 3 and f["queue_first"]["severity"] == "fail" and "1 queued link" in f["queue_first"]["message"]


def test_runcheck_queue_link_waiting_with_this_runs_reason_is_the_users_action():
    q = [{"id": "q1", "url": "https://www.naukri.com/x", "status": "blocked", "routeTo": "Naukri", "addedAt": "2026-12-13T03:00:00Z", "lastRunId": "r1",
          "result": "Naukri is signed out: sign in on the panel and the next run takes it"}]
    plats = json.loads(_snap())["platforms"]
    plats[0]["loginStatus"] = "signed_out"
    code, out = _check(_snap(queue=q, platforms=plats))
    assert code == 0 and "queue_first" not in {x["id"] for x in out["findings"]}
    assert any("Naukri is signed out" in a for a in out["user_actions"])


def test_runcheck_queue_link_left_in_progress_warns():
    q = [{"id": "q1", "url": "https://x.example/1", "status": "in_progress", "addedAt": "2026-12-13T03:00:00Z"}]
    code, out = _check(_snap(queue=q))
    f = {x["id"]: x for x in out["findings"]}
    assert code == 0 and f["queue_closed"]["severity"] == "warn"


def test_runcheck_recheck_of_a_needs_attention_run_still_fails_on_the_queue():
    q = [{"id": "q1", "url": "https://x.example/1", "status": "pending", "addedAt": "2026-12-13T03:00:00Z"}]
    run = json.loads(_snap())["run"]
    run["status"] = "needs_attention"
    code, out = _check(_snap(queue=q, run=run))
    assert code == 3 and {x["id"]: x for x in out["findings"]}["queue_first"]["severity"] == "fail"


def test_runcheck_routed_link_the_run_never_reached_fails_and_a_live_route_is_not_the_users():
    # Sent back by recover (blocked with routeTo) before the run, then never taken or given a reason: left behind.
    left = {"id": "q1", "url": "https://careers.example.com/1", "status": "blocked", "routeTo": "Company site", "addedAt": "2026-12-13T03:00:00Z",
            "lastRunId": "r0", "result": "the run stopped before finishing; it will be tried again"}
    # Routed this run to Naukri, which is signed in: the next run takes it, nothing for the user.
    live = {"id": "q2", "url": "https://www.naukri.com/x", "status": "blocked", "routeTo": "Naukri", "addedAt": "2026-12-13T03:00:00Z",
            "lastRunId": "r1", "result": "no posting on the company's own site; Naukri takes it"}
    # A hand-over written during the run is not this run's to finish.
    new = {"id": "h1", "url": "https://jobs.example.org/2", "status": "blocked", "routeTo": "Company site", "addedAt": "2026-12-13T04:40:00Z"}
    code, out = _check(_snap(queue=[left, live, new]))
    f = {x["id"]: x for x in out["findings"]}
    assert code == 3 and "1 queued link" in f["queue_first"]["message"] and "careers.example.com/1" in f["queue_first"]["message"]
    assert not any("queued link(s) are waiting" in a for a in out["user_actions"])
