"""The Company site lane applies in the plugin's Playwright browser, so no per-site Chrome prompt stops a run."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(p):
    return (ROOT / p).read_text()


def test_company_site_lane_uses_the_plugin_browser_and_keeps_every_stop():
    s = read("skills/apply-job-boards/SKILL.md")
    for need in ["plugin's Playwright browser", "Only this lane drives Playwright", "never opened in Playwright instead",
                 "Never pass `own_browser: true`", "`browser: \"chrome\"`"]:
        assert need in s, need
    assert "no other lane uses Playwright" in read("skills/browser-fallback/SKILL.md")
    assert "plugin's Playwright browser" in read("agents/platform-runner.md")
    checks = read("skills/handoff-to-user/references/human-checks.md")
    assert "Playwright or DevTools browser" in checks and "reopened in the user's Chrome" in checks


def test_upgrade_notice_tells_existing_users():
    assert '"0.42.2", "career_sites_in_plugin_browser"' in read("scripts/jobhunt_migrate.py")
