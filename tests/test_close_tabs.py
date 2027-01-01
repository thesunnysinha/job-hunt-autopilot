"""A run closes the browser tabs it opened, so Chrome drops the tab group instead of keeping one per run."""
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[1] / "plugin/skills"


def read(skill):
    return (SKILLS / skill / "SKILL.md").read_text()


def test_chrome_tabs_are_closed_and_waiting_ones_kept():
    text = read("browser-fallback")
    section = text[text.index("## Close the tabs you opened"):].split("\n## ")[0]
    for part in ("tabs_close_mcp", "waits on the user", "Never close a tab you did not create"):
        assert part in section, part


def test_the_pipeline_closes_tabs_before_the_run_check():
    text = read("run-pipeline")
    assert text.index("Close the tabs you opened") < text.index("## Last step: check the run")
