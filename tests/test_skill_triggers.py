"""Each trigger phrase a user says leads to one skill, and the main phrases lead to the right one."""
import re
from pathlib import Path

import pytest

SKILLS = Path(__file__).resolve().parents[1] / "plugin" / "skills"


def frontmatter(skill):
    text = (SKILLS / skill / "SKILL.md").read_text()
    head = text.split("---\n")[1]
    fields = {}
    for line in head.strip().splitlines():
        if ": " in line and not line.startswith(" "):
            key, value = line.split(": ", 1)
            fields[key] = value.strip().strip("'\"") if key != "description" else value.strip()
    return fields


def phrases(description):
    return {p.lower().strip(" .,") for p in re.findall(r'"([^"]+)"', description)}


def model_skills():
    out = {}
    for path in sorted(SKILLS.glob("*/SKILL.md")):
        fields = frontmatter(path.parent.name)
        if fields.get("disable-model-invocation") == "true":
            continue
        out[path.parent.name] = phrases(fields["description"])
    return out


def owner(phrase):
    return [name for name, said in model_skills().items() if phrase in said]


def test_no_phrase_is_claimed_by_two_skills():
    seen = {}
    for name, said in model_skills().items():
        for phrase in said:
            seen.setdefault(phrase, []).append(name)
    shared = {p: names for p, names in seen.items() if len(names) > 1}
    assert not shared, shared


def test_no_phrase_sits_inside_another_skills_phrase():
    # "apply on all platforms" next to "apply on all platforms now" would send one ask to two skills.
    claims = [(p, n) for n, said in model_skills().items() for p in said]
    clashes = [(a, b) for a, na in claims for b, nb in claims
               if na != nb and a != b and re.search(rf"\b{re.escape(a)}\b", b)]
    assert not clashes, clashes


def test_a_whole_run_goes_to_the_pipeline_not_the_fallback():
    for phrase in ("run the hunt", "do a pass", "apply on my platforms", "apply on all platforms", "continue the hunt",
                   "apply to jobs for me"):
        assert owner(phrase) == ["run-pipeline"], phrase


def test_the_quick_start_phrase_has_an_owner():
    # README Quick start step 3 tells a new user to say this.
    assert owner("set up my job hunt") == ["setup-dashboard"]
    assert owner("start job hunt") == ["setup-dashboard"]
    # A returning user says it too, so the description must not limit it to a first setup.
    assert "no dashboard yet" not in frontmatter("setup-dashboard")["description"]


def test_only_the_pipeline_claims_the_scheduled_start():
    claims = [n for n in model_skills() if "schedul" in frontmatter(n)["description"].lower()
              and "start" in frontmatter(n)["description"].lower()]
    assert "run-pipeline" in claims
    assert "run-platforms" not in claims
    assert "schedul" not in frontmatter("run-platforms")["description"].lower()


def test_readme_phrases_have_owners():
    readme = (SKILLS.parents[1] / "README.md").read_text()
    said = re.findall(r'[Ss]ay "([^"]+)"', readme)
    assert "set up my job hunt" in said
    for phrase in said:
        assert len(owner(phrase.lower().strip(" .,"))) == 1, phrase


# Company-site uploads: a scheduled run has nobody to approve the built-in browser's upload.

def flat(path):
    return " ".join((SKILLS.parent / path).read_text().split())


def section(path, heading):
    text = (SKILLS.parent / path).read_text()
    assert f"\n## {heading}\n" in text, heading
    return " ".join(text.split(f"\n## {heading}\n")[1].split("\n## ")[0].split())


def uploads():
    return section("skills/browser-fallback/SKILL.md", "Resume uploads")


def test_unattended_uploads_go_through_chrome_and_never_the_built_in_browser():
    rule = uploads()
    assert "In an unattended run" in rule
    assert "Claude in Chrome `file_upload`" in rule
    assert "never the built-in browser" in rule
    # A refusal is not a tool limit: it must not send the same file through another tool.
    assert "do not try that upload again in any tool or browser" in rule


def test_the_playwright_fallback_uploads_from_the_session_folder():
    rule = uploads()
    copy, send = rule.index("copy the file into the session folder first"), rule.index("`browser_file_upload`")
    assert copy < send
    assert "outside allowed roots" in rule and "no modal state" in rule


def records():
    """Each fixed upload-related record in the skill: (kind, reason, next step)."""
    return re.findall(r'`blockedKind: "(\w+)"`[^\n]*?`reason: "([^"]+)"`[^\n]*?`nextStep: "([^"]+)"`',
                      (SKILLS / "browser-fallback" / "SKILL.md").read_text())


def gate_allows(kind, reason, next_step):
    from jobhunt.gates.transition import TransitionInput, transition_gate
    return transition_gate(TransitionInput(current="new", new="blocked", kind=kind, reason=reason, next_step=next_step,
                                           company="Example Co", role="Engineer",
                                           url="https://careers.example.com/apply/1")).allow


def test_an_upload_no_browser_can_make_is_blocked_once_with_a_record_the_gates_accept():
    [(reason, next_step)] = [(r, n) for k, r, n in records() if k == "upload"]
    assert "Chrome" in next_step and "Try again" in next_step
    # The run check reads these words as a board job that missed its hand-over.
    assert not re.search(r"company(?:'s)? site|redirect", reason, re.I)
    assert gate_allows("upload", reason, next_step)


def test_a_refused_approval_is_recorded_as_one_and_not_as_a_missing_browser():
    [(reason, next_step)] = [(r, n) for k, r, n in records() if k == "other"]
    assert "approval" in reason and "approve" in next_step and "Try again" in next_step
    assert "Chrome is not connected" not in next_step and "Connect" not in next_step
    assert gate_allows("other", reason, next_step)
    rule = uploads()
    assert '"New permissions required" prompt follows "Chrome\'s own site prompt"' in rule
    assert "never handed to another lane or browser" in rule
    assert "refused approval is not an upload this lane's browser cannot do" in flat("agents/platform-runner.md")


def parked_reason():
    """What the hand-over says when Chrome is off: the review lead keeps it, and the skip rule reads it back."""
    from datetime import datetime, timezone

    from jobhunt.workflow import HandoverInput, handover
    out = handover(HandoverInput(now=datetime.now(timezone.utc), chrome_connected=False,
                                 jobs=[{"url": "https://jobs.example.com/1", "reason": "upload"}]))
    return out.skipped[0]["why"].split(" and ")[0]


def test_a_lead_parked_for_an_upload_keeps_why():
    step = next(line for line in flat_lines("skills/run-pipeline/SKILL.md") if "Board hand-overs:" in line)
    assert "`result`" in step and "`why`" in step and "`company`" in step and "`role`" in step


def flat_lines(path):
    return (SKILLS.parent / path).read_text().splitlines()


@pytest.mark.parametrize("path", ["agents/platform-runner.md", "skills/run-platforms/SKILL.md", "agents/applicator.md",
                                  "skills/browser-fallback/SKILL.md"])
def test_every_apply_path_skips_a_parked_job_before_opening_it(path):
    text = flat(path)
    for need in ('`blockedKind: "upload"`', f'`result` starts "{parked_reason()}"', "Chrome is not connected",
                 "until the user presses Try again", "`lastRunId`", "Before opening"):
        assert need in text, need


def test_the_account_resume_is_sent_instead_of_parking():
    rule = uploads()
    assert "resume already on the account" in rule and "resume upload not allowed, sent the one on the account" in rule
    assert rule.index("resume already on the account") < rule.index("park the job once")


def test_a_playwright_form_is_finished_there_by_one_lane_only():
    rule = uploads()
    assert "fill and submit the form in that Playwright window" in rule
    assert "only the Company site lane" in rule


def test_the_apply_paths_point_at_the_upload_rules():
    for path in ("agents/platform-runner.md", "skills/apply-job-boards/SKILL.md"):
        assert '"Resume uploads" in `browser-fallback`' in flat(path), path
