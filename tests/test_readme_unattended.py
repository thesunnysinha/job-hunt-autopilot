from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()
PLUGIN = ROOT / "plugin"


def _section() -> str:
    start = README.index("### When a scheduled run meets a step that needs you")
    return README[start:README.index("\n## ", start)]


def _bullet(label: str) -> str:
    sec = _section()
    start = sec.index(f"- **{label}**:")
    end = sec.find("\n- **", start + 1)
    return sec[start:end if end != -1 else len(sec)]


def test_each_kind_of_step_has_its_line():
    for label in ("LinkedIn Easy Apply", "Signed-out platforms", "New accounts and site sign-ins", "Human checks",
                  "Resume uploads", "Mail, referral and LinkedIn messages", "Answers"):
        assert _bullet(label), label


def test_lines_match_the_plugin():
    linkedin = (PLUGIN / "skills/apply-linkedin/SKILL.md").read_text()
    assert "`linkedinSubmit`" in _bullet("LinkedIn Easy Apply") and "linkedinSubmit" in linkedin
    assert "useChromeWhenSignedOut" in _bullet("Signed-out platforms")
    assert "useChromeWhenSignedOut" in (PLUGIN / "skills/browser-fallback/SKILL.md").read_text()
    assert "approve it" in _bullet("Mail, referral and LinkedIn messages")
    assert "as an estimate" in _bullet("Answers")
    assert "resume already on that site" in _bullet("Resume uploads")
    assert "resume already on the account" in (PLUGIN / "agents/applicator.md").read_text()


def test_linkedin_lane_does_not_wait_for_a_sign_in():
    linkedin = (PLUGIN / "skills/apply-linkedin/SKILL.md").read_text()
    assert "sign in and wait" not in linkedin
    assert "browser-fallback" in linkedin


def test_answer_and_upload_lines_match_the_gates():
    gate = (PLUGIN / "scripts/jobhunt/gates/answer.py").read_text()
    answers = (PLUGIN / "scripts/jobhunt_answers.py").read_text()
    panel = (PLUGIN / "skills/setup-dashboard/references/dashboard.html").read_text()
    line = _bullet("Answers")
    assert "ask instead of estimating" in gate and "yes/no or choice questions" in line
    assert '"draft"' in answers and "drafts for you to approve" in line
    assert "Cover letters still ask each time" in panel and "not cover letters" in _bullet("Resume uploads")
    assert "Claude in Chrome is connected" in _bullet("Signed-out platforms")
    assert "fills nothing" in _bullet("New accounts and site sign-ins")
    assert "do not fill or submit anything" in (PLUGIN / "agents/account-creator.md").read_text()


def test_linkedin_never_estimates_a_choice():
    linkedin = (PLUGIN / "skills/apply-linkedin/SKILL.md").read_text()
    assert "answer the conservative option" not in linkedin
    assert "never answered as an estimate" in linkedin
