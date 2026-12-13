import json
import subprocess
import sys
import urllib.error
from pathlib import Path

import jobhunt_feeds as feeds

ROOT = Path(__file__).resolve().parents[1]
NOW = "2026-12-13T00:00:00Z"


def test_boards_from_links_and_target_companies():
    out = feeds.boards({
        "urls": [
            "https://job-boards.greenhouse.io/acme/jobs/123",
            "https://boards.greenhouse.io/acme",
            "https://jobs.lever.co/beta/uuid-1/apply",
            "https://jobs.eu.lever.co/gamma/x",
            "https://jobs.ashbyhq.com/delta/uuid",
            "https://apply.workable.com/eps/j/ABC/",
            "https://jobs.smartrecruiters.com/Zeta/744000",
            "https://eta.recruitee.com/o/ml-engineer",
            "https://theta.keka.com/careers/jobdetails/42",
            "https://iota.darwinbox.in/ms/candidatev2/a1b2/careers/jobDetails/9",
            "https://kappa.zohorecruit.in/jobs/Careers/1",
            "https://www.keka.com/careers",
            "http://jobs.lever.co/insecure",
            "https://careers.example.com/jobs/1",
        ],
        "target_companies": "https://jobs.ashbyhq.com/delta, https://jobs.lever.co/beta",
    })
    keys = [b["key"] for b in out["boards"]]
    assert keys == ["greenhouse:acme", "lever:beta", "lever:gamma:eu", "ashby:delta", "workable:eps", "smartrecruiters:zeta",
                    "recruitee:eta", "keka:theta", "darwinbox:iota:a1b2", "zohorecruit:kappa"]
    assert "https://careers.example.com/jobs/1" in out["unsupported"]


def test_requests_are_built_from_the_vendor_host_only():
    assert feeds.requests_for({"ats": "greenhouse", "slug": "acme"})["url"] == "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"
    assert feeds.requests_for({"ats": "lever", "slug": "g", "region": "eu"})["url"].startswith("https://api.eu.lever.co/")
    assert feeds.requests_for({"ats": "recruitee", "slug": "x", "origin": "https://evil.example.com"}) is None
    assert feeds.requests_for({"ats": "keka", "slug": "x", "origin": "https://x.keka.com:8443/path"})["url"] == "https://x.keka.com/careers"
    d = feeds.requests_for({"ats": "darwinbox", "slug": "i", "origin": "https://i.darwinbox.in", "company_id": "a1"}, page=2)
    assert d["method"] == "POST" and d["body"]["page"] == 2


GH = {"jobs": [
    {"id": 1, "title": "Senior GenAI Engineer", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/1",
     "location": {"name": "Bengaluru, India"}, "first_published": "2026-12-01T10:00:00Z", "content": "&lt;p&gt;Build LLM agents&lt;/p&gt;"},
    {"id": 2, "title": "Account Executive", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/2",
     "location": {"name": "Bangalore"}, "first_published": "2026-12-01T10:00:00Z"},
    {"id": 3, "title": "GenAI Developer", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/3",
     "location": {"name": "Berlin"}, "first_published": "2026-12-01T10:00:00Z"},
    {"id": 4, "title": "GenAI Engineer", "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/4",
     "location": {"name": "Remote"}, "first_published": "2026-09-01T10:00:00Z"},
]}


def test_parsers_normalize_each_vendor():
    b = lambda ats, **k: {"key": f"{ats}:x", "ats": ats, "slug": "x", **k}
    j = feeds.parse_greenhouse(GH, b("greenhouse"))[0]
    assert j["role"] == "Senior GenAI Engineer" and j["posted"] == "2026-12-01" and j["description"] == "Build LLM agents"
    assert j["source"] == "feed" and j["apply_mode"] == "external" and j["ats"] == "greenhouse"
    lv = feeds.parse_lever([{"text": "ML Engineer", "hostedUrl": "https://jobs.lever.co/x/1", "createdAt": 1764547200000,
                             "categories": {"allLocations": ["Pune", "Remote"]}, "workplaceType": "remote", "descriptionPlain": "Hi"}], b("lever"))[0]
    assert lv["location"] == "Pune; Remote" and lv["remote"] is True and lv["posted"] == "2025-12-01"
    ab = feeds.parse_ashby({"jobs": [{"title": "AI Engineer", "jobUrl": "https://jobs.ashbyhq.com/x/1", "location": "Hyderabad",
                                      "secondaryLocations": [{"location": "Chennai"}], "isRemote": False, "publishedAt": "2026-12-02"},
                                     {"title": "Hidden", "jobUrl": "https://jobs.ashbyhq.com/x/2", "isListed": False}]}, b("ashby"))
    assert len(ab) == 1 and ab[0]["location"] == "Hyderabad; Chennai"
    wk = feeds.parse_workable({"name": "Eps Ltd", "jobs": [{"title": "AI Lead", "shortlink": "https://apply.workable.com/j/A", "city": "Noida", "country": "India", "telecommuting": True},
                                                          {"title": "AI Lead", "shortlink": "https://apply.workable.com/j/A"}]}, b("workable"))
    assert len(wk) == 1 and wk[0]["company"] == "Eps Ltd" and wk[0]["remote"] is True
    sr = feeds.parse_smartrecruiters({"content": [{"id": "744", "name": "Data Scientist", "location": {"fullLocation": "Mumbai, India"}, "releasedDate": "2026-12-05T00:00:00Z"},
                                                  {"id": "../x", "name": "Bad id"}]}, b("smartrecruiters"))
    assert [x["link"] for x in sr] == ["https://jobs.smartrecruiters.com/x/744"]
    rc = feeds.parse_recruitee({"offers": [{"title": "Engineer (Sample)", "careers_url": "https://x.recruitee.com/o/s"},
                                           {"title": "AI Engineer", "careers_url": "https://x.recruitee.com/o/ai", "location": "Delhi"}]}, b("recruitee", origin="https://x.recruitee.com"))
    assert [x["role"] for x in rc] == ["AI Engineer"]
    kk = feeds.parse_keka([{"id": "42", "title": "LLM Engineer", "jobLocations": [{"city": "Gurugram", "countryName": "India"}], "publishedOn": "2026-12-03T00:00:00"}],
                          b("keka", origin="https://x.keka.com"))
    assert kk[0]["link"] == "https://x.keka.com/careers/jobdetails/42" and kk[0]["location"] == "Gurugram, India"
    assert feeds.keka_identifier('<script src="/ats/documents/0f8fad5b-d9cb-469f-a165-70867728950e/careerportal/x.js">') == "0f8fad5b-d9cb-469f-a165-70867728950e"
    db = feeds.parse_darwinbox({"status": "success", "data": [{"id": "9", "title": "AI &amp; ML Engineer", "tool_tip_locations": ["Bengaluru , India"], "posted_on": 1764979200}]},
                               b("darwinbox", origin="https://x.darwinbox.in", company_id="a1"))
    assert db[0]["role"] == "AI & ML Engineer" and db[0]["link"].endswith("/ms/candidatev2/a1/careers/jobDetails/9")
    page = '<input type="hidden" id="jobs" value="[{&quot;id&quot;:&quot;5&quot;,&quot;Posting_Title&quot;:&quot;AI Engineer&quot;,&quot;City&quot;:&quot;Pune&quot;,&quot;Publish&quot;:true},{&quot;id&quot;:&quot;6&quot;,&quot;Posting_Title&quot;:&quot;Filled&quot;,&quot;Is_Locked&quot;:true}]">'
    zr = feeds.parse_zohorecruit(page, b("zohorecruit", origin="https://x.zohorecruit.in"))
    assert [x["link"] for x in zr] == ["https://x.zohorecruit.in/jobs/Careers/5"]


def test_filter_keeps_matching_role_location_and_recent():
    from datetime import datetime, timezone
    jobs = feeds.parse_greenhouse(GH, {"key": "greenhouse:acme", "ats": "greenhouse", "slug": "acme"})
    kept, why = feeds.filter_jobs(jobs, {"roles": ["GenAI Engineer"], "locations": ["Bengaluru", "Remote"],
                                         "known_urls": []}, datetime(2026, 12, 13, tzinfo=timezone.utc))
    assert [j["role"] for j in kept] == ["Senior GenAI Engineer"]
    assert why == {"title does not match roles or keywords": 1, "location does not fit": 1, "older than 45 days": 1}
    assert feeds.title_matches("Senior GenAI Developer", ["GenAI Engineer"], [])
    assert not feeds.title_matches("AI Product Manager", ["AI Engineer"], [])
    assert feeds.title_matches("Agentic AI Specialist", [], ["Agentic AI"])


def test_fetch_runs_boards_in_order_and_stops_an_ats_that_refuses():
    asked = []

    def fake(req):
        asked.append(req["url"])
        if "boards-api.greenhouse.io/v1/boards/acme" in req["url"]:
            return 200, json.dumps(GH)
        if "greenhouse" in req["url"]:
            return 429, ""
        return 200, "[]"

    out = feeds.fetch({
        "now": NOW, "roles": ["GenAI Engineer"], "locations": ["Bengaluru"],
        "known_urls": ["https://job-boards.greenhouse.io/acme/jobs/3"],
        "boards": [
            {"key": "greenhouse:zz", "ats": "greenhouse", "slug": "zz", "lastFetchAt": "2026-12-12T00:00:00Z"},
            {"key": "greenhouse:acme", "ats": "greenhouse", "slug": "acme"},
            {"key": "greenhouse:yy", "ats": "greenhouse", "slug": "yy", "lastFetchAt": "2026-12-13T00:00:00Z"},
            {"key": "lever:beta", "ats": "lever", "slug": "beta"},
            {"key": "ashby:a", "ats": "ashby", "slug": "a"},
        ],
        "avoid_ats": ["Ashby"],
    }, fetcher=fake, sleep=lambda s: None)
    status = {r["key"]: r["status"] for r in out["boards"]}
    assert status == {"greenhouse:acme": "ok", "lever:beta": "ok", "ashby:a": "skipped", "greenhouse:zz": "error", "greenhouse:yy": "skipped"}
    assert [j["link"] for j in out["jobs"]] == ["https://job-boards.greenhouse.io/acme/jobs/1"]
    assert not any("/yy/" in u for u in asked)


def test_cli_boards_and_plan_need_no_network():
    script = ROOT / "scripts/jobhunt_feeds.py"
    run = lambda cmd, d: json.loads(subprocess.run([sys.executable, str(script), cmd], input=json.dumps(d), capture_output=True, text=True, check=True).stdout)
    b = run("boards", {"urls": ["https://jobs.lever.co/beta/1"]})["boards"]
    assert run("plan", {"boards": b})["plans"][0]["request"]["url"] == "https://api.lever.co/v0/postings/beta?mode=json"
    assert subprocess.run([sys.executable, str(script), "nope"], input="{}", capture_output=True, text=True).returncode == 2


def test_feeds_wired_and_hosts_declared():
    agent = (ROOT / "agents/job-crawler.md").read_text()
    assert "jobhunt_feeds.py fetch" in agent and "jobhunt_feeds.py boards" in agent
    sk = (ROOT / "skills/crawl-jobs/SKILL.md").read_text()
    assert "crawl/main" in sk and "boards" in sk and "targetCompanies" in sk
    hosts = json.loads((ROOT / ".claude-plugin/plugin.json").read_text())["network"]["hosts"]
    for h in ("boards-api.greenhouse.io", "api.lever.co", "api.ashbyhq.com", "apply.workable.com", "api.smartrecruiters.com"):
        assert h in hosts
