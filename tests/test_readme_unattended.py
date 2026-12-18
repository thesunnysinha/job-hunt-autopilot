from pathlib import Path

README = (Path(__file__).resolve().parents[1] / "README.md").read_text()


def test_readme_says_what_a_scheduled_run_leaves_for_the_user():
    start = README.index("### When a scheduled run meets a step that needs you")
    section = README[start:README.index("\n## ", start)]
    for must in ("Your turn", "LinkedIn", "linkedinSubmit", "password", "Human checks", "Resume uploads", "approve"):
        assert must in section, must
