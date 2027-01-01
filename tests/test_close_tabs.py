"""Every agent closes the browser tabs it opened, so Chrome drops the tab group instead of keeping one per run."""
import re
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "plugin"
RULE = '"Close the tabs you opened" in `browser-fallback`'
# Drive pages without naming the browser.
ALSO_DRIVE = {"skills/answer-recruiter-questions", "skills/crawl-jobs", "skills/explore-sources", "agents/verifier", "agents/job-crawler"}
# Name a browser but open no tab.
EXEMPT = {
    "skills/browser-fallback",  # holds the rule
    "skills/setup-dashboard", "skills/setup-schedule",  # describe what runs do
    "skills/validate-link", "agents/link-validator",  # must not open the page
    "agents/answer-preparer", "agents/fit-triager",  # need no browser
}


def instructions():
    for path in [*PLUGIN.glob("skills/*/SKILL.md"), *PLUGIN.glob("agents/*.md")]:
        name = path.parent.name if path.name == "SKILL.md" else path.stem
        yield f"{path.relative_to(PLUGIN).parts[0]}/{name}", path.read_text()


def test_every_file_that_drives_a_browser_closes_its_tabs():
    missing = [
        key for key, text in instructions()
        if key not in EXEMPT and (key in ALSO_DRIVE or re.search("browser|chrome|playwright", text, re.I))
        and RULE not in text
    ]
    assert not missing, sorted(missing)


def test_the_rule_closes_only_own_tabs_and_keeps_waiting_ones():
    section = dict(instructions())["skills/browser-fallback"].split("## Close the tabs you opened")[1]
    for part in ("tabs_close_mcp", "Close only your own", "waits on the user", "open a new tab"):
        assert part in section, part
    assert "tabs_context_mcp" not in section  # parallel lanes share one tab group


def test_waiting_tabs_are_not_closed_by_other_instructions():
    files = dict(instructions())
    assert "Close your tab at the end, unless it waits on the user" in files["agents/platform-runner"]
    assert "close it last, unless it waits on the user" in files["agents/platform-syncer"]
    assert "open a new tab for the next job" in (PLUGIN / "skills/handoff-to-user/references/human-checks.md").read_text()
    assert "close that tab" in files["skills/run-pipeline"]
