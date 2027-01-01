"""A run closes the browser tabs it opened, so Chrome drops the tab group instead of keeping one per run."""
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugin/skills"


def read(skill):
    return (SKILLS / skill / "SKILL.md").read_text()


def test_chrome_tabs_are_closed_and_waiting_ones_kept():
    text = read("browser-fallback")
    section = text[text.index("## Close the tabs you opened"):].split("\n## ")[0]
    for part in ("tabs_close_mcp", "waits on the user", "Close only your own"):
        assert part in section, part




def test_no_agent_closes_a_tab_that_is_not_its_own_or_is_waiting():
    section = read("browser-fallback").split("## Close the tabs you opened")[1]
    assert "tabs_context_mcp" not in section and "this run opened" not in section  # lanes share one tab group
    assert "open a new tab" in section
    lane = (SKILLS.parent / "agents/platform-runner.md").read_text()
    assert "Close your tab at the end, unless it waits on the user" in lane
    checks = (SKILLS / "handoff-to-user/references/human-checks.md").read_text()
    assert "open a new tab for the next job" in checks
    assert "close that tab" in read("run-pipeline")
