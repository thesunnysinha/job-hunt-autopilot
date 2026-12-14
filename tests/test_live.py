import json
import subprocess
import sys
from pathlib import Path

import jobhunt_live as live

ROOT = (Path(__file__).resolve().parents[1] / "plugin")


def test_plan_picks_the_right_check_per_ats():
    assert live.plan_one("https://jobs.lever.co/acme/123") == ("lever", "https://jobs.lever.co/acme/123")
    assert live.plan_one("https://job-boards.greenhouse.io/acme/jobs/42")[0] == "greenhouse"
    assert live.plan_one("https://acme.wd5.myworkdayjobs.com/en-US/External/job/Bengaluru/AI-Engineer_R1/apply") == (
        "workday", "https://acme.wd5.myworkdayjobs.com/wday/cxs/acme/External/job/Bengaluru/AI-Engineer_R1")
    assert live.plan_one("https://acme.bamboohr.com/careers/77") == ("bamboohr", "https://acme.bamboohr.com/careers/77/detail")
    assert live.plan_one("https://careers.example.com/job/1") is None
    assert live.plan_one("http://jobs.lever.co/acme/1") is None


def test_classify_only_clear_signs_are_closed():
    assert live.classify("lever", 404, "https://jobs.lever.co/a/1") == "closed"
    assert live.classify("lever", 429, "https://jobs.lever.co/a/1") == "unclear"
    assert live.classify("ashby", 404, "u", "<title>Jobs</title>") == "closed"
    assert live.classify("ashby", 404, "u", "<title>Other</title>") == "unclear"
    assert live.classify("greenhouse", 200, "https://job-boards.greenhouse.io/acme?error=true") == "closed"
    assert live.classify("workable", 200, "https://apply.workable.com/oops") == "closed"
    assert live.classify("bamboohr", 200, "https://acme.bamboohr.com/careers") == "closed"
    assert live.classify("paylocity", 200, "https://recruiting.paylocity.com/Recruiting/Jobs/JobNotFound") == "closed"
    assert live.classify("workday", 403, "u", '{"errorCode":"S22"}') == "closed"
    assert live.classify("workday", 403, "u", '{"errorCode":"X1"}') == "unclear"
    assert live.classify("workday", 200, "u", '{"jobPostingInfo":{}}') == "open"


def test_greenhouse_falls_back_to_the_board_api():
    asked = []

    def fake(target):
        asked.append(target)
        if "boards-api" in target:
            return 404, target, "{}"
        return 200, target, "<html>page_title</html>"

    r = live.check_one("https://job-boards.greenhouse.io/acme/jobs/42", fake)
    assert r["verdict"] == "closed" and r["check"] == "greenhouse_api"
    assert asked[-1] == "https://boards-api.greenhouse.io/v1/boards/acme/jobs/42"


def test_a_failed_request_is_unclear_never_closed():
    def boom(target):
        raise OSError("blocked")

    r = live.check_one("https://jobs.lever.co/acme/1", boom)
    assert r["verdict"] == "unclear" and "request failed" in r["reason"]


def test_cli_plan_makes_no_request_and_rejects_bad_input():
    script = ROOT / "scripts/jobhunt_live.py"
    out = subprocess.run([sys.executable, str(script), "plan"], input=json.dumps({"urls": ["https://jobs.lever.co/a/1", 5]}),
                         capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["plans"] == [{"url": "https://jobs.lever.co/a/1", "check": "lever", "target": "https://jobs.lever.co/a/1"}]
    bad = subprocess.run([sys.executable, str(script), "plan"], input="{", capture_output=True, text=True)
    assert bad.returncode == 2


def test_wired_into_crawler_and_company_site_steps():
    assert "jobhunt_live.py check" in (ROOT / "agents/job-crawler.md").read_text()
    boards = (ROOT / "skills/apply-job-boards/SKILL.md").read_text()
    assert "jobhunt_live.py check" in boards and "_choice-fields.md" in boards
    for name in ("greenhouse", "lever", "ashby", "workable", "workday", "smartrecruiters", "icims", "bamboohr", "recruitee"):
        text = (ROOT / f"skills/apply-job-boards/references/platforms/{name}.md").read_text()
        assert "AIHawk" in text and "THIRD_PARTY_NOTICES.md" in text
        assert "account_password" not in text and "finish_form" not in text
