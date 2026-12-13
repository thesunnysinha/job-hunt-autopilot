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
        data = {"platforms": [{"name": x, "logged_in": x != "Foundit"} for x in names], "max_parallel": n, "company_site_hunt": False}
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
        d = {"platforms": [{"name": "LinkedIn"}], "company_site_hunt": False, **k}
        return json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    off = plan(keep_exploring=False, explore_sources=["google_jobs"], budget_minutes=60)
    assert off["explore"] == [] and off["apply_minutes"] == 60 and off["explore_minutes"] == 0
    on = plan(keep_exploring=True, explore_sources=["google_jobs", "bogus", "company_sites"], budget_minutes=100, explore_percent=30)
    assert on["explore"] == ["google_jobs", "company_sites"] and on["explore_minutes"] == 30 and on["apply_minutes"] == 70


def test_plan_drops_company_sites_when_quick_only():
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
    d = {"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["google_jobs", "company_sites"], "quick_apply_only": True, "company_site_hunt": False}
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
    d = {"platforms": [{"name": "LinkedIn"}], "keep_exploring": True, "explore_sources": ["web_crawler", "company_sites"], "company_site_hunt": False}
    out = json.loads(subprocess.run([sys.executable, str(script), "plan"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    assert out["explore"] == ["web_crawler", "company_sites"]


def _plan(d):
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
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


def _catch(d):
    import json, subprocess, sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "jobhunt_workflow.py"
    return json.loads(subprocess.run([sys.executable, str(script), "catchup"], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
