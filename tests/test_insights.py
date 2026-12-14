import json
import subprocess
import sys
from pathlib import Path

import jobhunt_insights as ins

SCRIPT = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_insights.py"
NOW = "2026-12-13T10:00:00Z"


def app(i, platform, status, **kw):
    base = {"id": f"a{i}", "company": f"Firm{i}", "role": "AI Engineer", "platform": platform, "status": status,
            "date": "2026-12-05"}
    base.update(kw)
    return base


def data():
    apps = [
        app(1, "LinkedIn", "applied", startedAt="2026-12-05T10:00:00Z", finishedAt="2026-12-05T10:06:00Z", fitScore=5, origin="search"),
        app(2, "LinkedIn", "applied", startedAt="2026-12-05T11:00:00Z", finishedAt="2026-12-05T11:10:00Z", fitScore=4, origin="search"),
        app(3, "LinkedIn", "blocked", blockedKind="CAPTCHA"),
        app(4, "LinkedIn", "blocked", blockedKind="captcha"),
        app(5, "LinkedIn", "failed", reason="Upload button missing."),
        app(6, "Naukri", "applied", fitScore=3, origin="queue"),
        app(7, "Naukri", "skipped", reason="fit gate"),
        app(8, "Naukri", "applied", date="2026-09-01"),
    ]
    runs = [{"startedAt": "2026-12-05T09:00:00Z", "lanes": [{"platform": "Naukri", "seconds": 1200, "applied": 1},
                                                             {"platform": "LinkedIn", "seconds": 1800, "applied": 2}]}]
    inbox = [
        {"company": "Firm1", "category": "interview_invite", "receivedAt": "2026-12-07T09:00:00Z"},
        {"company": "Firm2", "category": "application_confirmation", "receivedAt": "2026-12-05T12:00:00Z"},
        {"company": "Firm6", "category": "rejection", "receivedAt": "2026-12-08T09:00:00Z"},
        {"company": "Firm2", "category": "recruiter_message", "receivedAt": "2026-11-01T09:00:00Z"},
    ]
    return {"now": NOW, "applications": apps, "runs": runs, "inbox": inbox}


def test_scorecard_per_site():
    rows = {r["platform"]: r for r in ins.scorecard(data())["sites"]}
    li = rows["LinkedIn"]
    assert (li["attempts"], li["applied"], li["blocked"], li["failed"]) == (5, 2, 2, 1)
    assert li["success_rate"] == 0.4
    assert li["minutes_per_application"] == 8.0 and li["minutes_estimated"] is False
    assert (li["top_block_reason"], li["top_block_count"]) == ("captcha", 2)
    nk = rows["Naukri"]
    assert (nk["attempts"], nk["applied"], nk["skipped"]) == (1, 1, 1)
    assert nk["minutes_per_application"] == 20.0 and nk["minutes_estimated"] is True
    assert nk["small"] is True


def test_funnel_counts_replies_after_applying_only():
    f = ins.funnel(data())
    assert f["totals"] == {"applied": 3, "replied": 2, "interview": 1, "offer": 0}
    sites = {r["group"]: r for r in f["by_site"]}
    assert (sites["LinkedIn"]["applied"], sites["LinkedIn"]["replied"], sites["LinkedIn"]["interview"]) == (2, 1, 1)
    assert sites["Naukri"]["reply_rate"] == 1.0
    assert [r["group"] for r in f["by_fit"]] == ["fit 5", "fit 4", "fit 3"]
    assert {r["group"] for r in f["by_origin"]} == {"search", "queue"}


def test_window_zero_includes_everything_and_all_has_as_of():
    out = ins.everything({**data(), "days": 0})
    assert out["as_of"].startswith("2026-12-13")
    assert out["funnel"]["totals"]["applied"] == 4


def test_cli():
    assert subprocess.run([sys.executable, str(SCRIPT), "x"], capture_output=True).returncode == 2
    ok = subprocess.run([sys.executable, str(SCRIPT), "all"], input=json.dumps(data()), capture_output=True, text=True)
    assert ok.returncode == 0 and json.loads(ok.stdout)["sites"]
