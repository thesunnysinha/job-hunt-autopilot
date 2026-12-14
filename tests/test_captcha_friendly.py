import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jobhunt.gates as g
from jobhunt.pace import PaceInput, pace
from jobhunt.workflow import RouteInput, routes

ROOT = (Path(__file__).resolve().parents[1] / "plugin")
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def test_pace_varies_slows_after_a_check_and_rests_a_busy_site():
    waits = {pace(PaceInput(now=NOW, site="naukri", kind="page", seed=s)).wait_seconds for s in range(5)}
    assert len(waits) > 1 and all(8 <= w <= 20 for w in waits)
    slow = pace(PaceInput(now=NOW, site="naukri", kind="page", seed=1, checks=[NOW - timedelta(minutes=10)]))
    assert slow.wait_seconds >= 24
    rest = pace(PaceInput(now=NOW, site="hirist", checks=[NOW - timedelta(minutes=30), NOW - timedelta(minutes=5)]))
    assert rest.rest_until == NOW - timedelta(minutes=5) + timedelta(hours=2)
    busy = pace(PaceInput(now=NOW, site="foundit", kind="page", recent=[NOW - timedelta(seconds=30 * k + 5) for k in range(60)]))
    assert busy.rest_until is not None
    soon = pace(PaceInput(now=NOW, site="foundit", kind="data", seed=2, recent=[NOW - timedelta(seconds=60)]))
    assert soon.wait_seconds == 0


def test_robots_skips_disallowed_pages_and_asks_for_missing_files():
    d = {"robots": {"https://careers.acme.example": "User-agent: *\nDisallow: /search\nCrawl-delay: 4\n", "https://jobs.beta.example": None},
         "urls": ["https://careers.acme.example/jobs/1", "https://careers.acme.example/search?q=ai",
                  "https://jobs.beta.example/anything", "https://gamma.example/jobs"]}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "jobhunt_robots.py")], input=json.dumps(d), capture_output=True, text=True)
    out = json.loads(r.stdout)
    assert out["allowed"] == ["https://careers.acme.example/jobs/1", "https://jobs.beta.example/anything"]
    assert out["disallowed"] == [{"url": "https://careers.acme.example/search?q=ai", "origin": "https://careers.acme.example"}]
    assert out["need_robots"] == ["https://gamma.example"] and out["crawl_delay"] == {"https://careers.acme.example": 4.0}


def test_routes_prefer_a_clean_signed_in_platform_then_mail_then_referral_then_park():
    out = routes(RouteInput(site="Hirist", sightings=[
        {"platform": "Hirist", "url": "https://hirist.example/j/1", "signed_in": True},
        {"platform": "Naukri", "url": "https://naukri.example/j/1", "signed_in": True, "checks_today": 2},
        {"platform": "Foundit", "url": "https://foundit.example/j/1", "signed_in": True},
        {"platform": "Instahyre", "url": "https://instahyre.example/j/1", "signed_in": False}],
        apply_email="jobs@example.com", apply_email_verified=True, referral_contacts=3))
    assert [r["kind"] for r in out.routes] == ["platform", "email", "referral", "park"]
    assert out.routes[0]["platform"] == "Foundit"
    bare = routes(RouteInput(site="Hirist", apply_email="hr@example.com", apply_email_verified=False))
    assert [r["kind"] for r in bare.routes] == ["park"]


def test_a_human_check_is_completed_only_on_the_users_own_allow():
    s = lambda **k: g.safety_gate(g.SafetyInput(action="complete_human_check", **k)).allow
    assert not s() and not s(own_browser=True) and not s(user_allowed_check=True)
    assert s(own_browser=True, user_allowed_check=True)
    for a in ("solve_captcha", "bypass_bot_check"):
        assert not g.safety_gate(g.SafetyInput(action=a, user_approved=True, user_allowed_check=True, own_browser=True)).allow


def test_panel_lists_human_checks_together():
    html = (ROOT / "skills/setup-dashboard/references/dashboard.html").read_text()
    for s in ('const isCheck=a=>', '"I cleared it"', 'userAction:"retry",userNote:"I cleared the human check"', "at.jobs.filter(a=>!isCheck(a))"):
        assert s in html, s
