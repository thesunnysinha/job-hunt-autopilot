from pathlib import Path

import pytest
from jobhunt.gates import PathInput, SafetyInput, TailorInput, drivepath_gate, safety_gate, tailor_gate
from jobhunt_runcheck import check

BASE = "Built RAG pipelines in Python and FastAPI. Cut latency by 40%. Led a platform used by 12 teams in 2024."


def T(**kw):
    d = dict(base_resume_text=BASE, tailored_resume_text=BASE, base_skills=["Python", "FastAPI", "RAG"], tailored_skills=["Python", "RAG"])
    d.update(kw)
    return TailorInput(**d)


def test_reorder_is_allowed():
    assert tailor_gate(T(tailored_resume_text="RAG pipelines in Python. 40% lower latency. 12 teams, 2024.")).allow


def test_new_skill_denied():
    r = tailor_gate(T(tailored_skills=["Python", "Kubernetes"]))
    assert not r.allow and "Kubernetes" in r.reasons[0]


def test_skill_found_in_base_text_is_not_invented():
    assert tailor_gate(T(base_skills=[], tailored_skills=["fastapi"])).allow


def test_new_number_denied_in_resume_and_letter():
    assert not tailor_gate(T(tailored_resume_text="Cut latency by 60%.")).allow
    r = tailor_gate(T(cover_letter_text="I scaled it for 50 teams."))
    assert not r.allow and "cover letter" in r.reasons[0]


def test_placeholder_denied():
    assert not tailor_gate(T(cover_letter_text="Dear [Hiring Manager], hello")).allow
    assert not tailor_gate(T(tailored_resume_text=BASE + " TODO")).allow


def test_page_limit():
    assert not tailor_gate(T(pages=2, max_pages=1)).allow


def test_gap_is_flagged_not_added():
    r = tailor_gate(T(job_skills=["Python", "Go"]))
    assert r.allow and r.flags == ["gap: job asks for Go, not in base resume, not added"]


def test_drive_path_sanitizes():
    r = drivepath_gate(PathInput(company="Acme/Corp: India?", role="Sr. AI Engineer (Agents)", candidate="Jane Doe"))
    assert r.allow
    assert r.flags[0] == "folder=Job Hunt/Acme Corp India/Sr. AI Engineer Agents"
    assert r.flags[1] == "resume=Resume - Jane Doe"


def test_drive_path_rejects_empty():
    assert not drivepath_gate(PathInput(company="///", role="x", candidate="a")).allow


def test_lint_gate():
    from jobhunt.gates import LintInput, lint_gate
    assert lint_gate(LintInput(text="I built RAG pipelines in Python.")).allow
    assert not lint_gate(LintInput(text="I built it — fast.")).allow
    assert not lint_gate(LintInput(text="It is not just a tool, but a platform.")).allow
    r = lint_gate(LintInput(text="I am passionate about agents."))
    assert r.allow and r.flags == ["stock word: passionate"]


def _check(profile, apps, **run):
    snap = {"now": "2030-01-01T11:00:00Z",
            "run": {"id": "r1", "status": "done", "startedAt": "2030-01-01T10:00:00Z",
                    "finishedAt": "2030-01-01T10:30:00Z", "syncRan": True, "emailsChecked": 0, **run},
            "applications": apps}
    if profile is not None:
        snap["profile"] = profile
    return {f["id"]: f for f in check(snap)["findings"]}


def _app(**app):
    return dict(dict(id="a1", company="Acme", role="Engineer", status="applied", runId="r1", verified=True), **app)


def _findings(setting, **app):
    profile = {"name": "Test User"} if setting is None else {"tailorResume": setting}
    f = _check(profile, [_app(**app)]).get("tailoring_recorded")
    return [f] if f else []


@pytest.mark.parametrize("setting", ["needed", "always"])
def test_applied_without_a_tailor_record_fails(setting):
    [f] = _findings(setting)
    assert f["severity"] == "fail" and "Acme" in f["message"]


@pytest.mark.parametrize("tailor", [{}, "tailored", {"decision": "skipped", "why": "x"}, {"decision": "not_needed"},
                                    {"decision": "not_possible", "why": "  "}, {"decision": ["tailored"], "why": "x"}])
def test_an_unusable_tailor_record_fails(tailor):
    assert _findings("needed", tailor=tailor)


@pytest.mark.parametrize("setting, decision", [("needed", "not_needed"), ("needed", "not_possible"), ("always", "not_possible")])
def test_a_reasoned_decision_passes(setting, decision):
    assert not _findings(setting, tailor={"decision": decision, "why": "Drive is not set up"})


def test_always_rejects_not_needed():
    [f] = _findings("always", tailor={"decision": "not_needed", "why": "the base resume already fits"})
    assert f["severity"] == "fail" and "always" in f["message"] and "Acme" in f["message"]


@pytest.mark.parametrize("profile", [None, {}, "x"])
def test_a_snapshot_without_a_profile_is_a_finding(profile):
    assert _check(profile, [_app()])["tailoring_recorded"]["severity"] == "fail"
    assert _check(profile, [])["tailoring_recorded"]["severity"] == "warn"


LANES = [{"platform": "naukri", "applied": 2}]


@pytest.mark.parametrize("run", [{"applied": 2}, {"lanes": LANES}, {"applied": 0, "lanes": LANES}])
@pytest.mark.parametrize("setting, severity", [("needed", "fail"), ("always", "fail"), ("never", "warn")])
def test_applications_missing_from_the_records_are_a_finding(run, setting, severity):
    ok = {"tailor": {"decision": "not_possible", "why": "one-click apply"}}
    f = _check({"tailorResume": setting}, [_app(**ok), _app(id="a2", runId=None)], **run)["applied_recorded"]
    assert f["severity"] == severity and "2" in f["message"] and "1" in f["message"]


@pytest.mark.parametrize("second", ["applied", "rejected"])
def test_matching_totals_give_no_finding(second):
    apps = [_app(), _app(id="a2", status=second)]
    assert "applied_recorded" not in _check({"tailorResume": "never"}, apps, applied=2, lanes=LANES)


def test_tailored_needs_a_saved_file():
    t = {"decision": "tailored", "why": "the job leads with agents"}
    [f] = _findings("needed", tailor=t)
    assert f["severity"] == "fail" and "no saved file" in f["message"]
    assert not _findings("needed", tailor=t, resumeFile="https://drive.google.com/file/d/x/view")


@pytest.mark.parametrize("setting", ["never", None])
def test_tailoring_off_gives_no_finding(setting):
    assert not _findings(setting)


@pytest.mark.parametrize("app", [{"runId": "r0"}, {"runId": None}, {"status": "blocked"}, {"status": "to_submit"}])
def test_only_this_runs_applied_records_are_judged(app):
    assert not _findings("needed", **app)


ROOT = Path(__file__).resolve().parents[1] / "plugin"


@pytest.mark.parametrize("path", [
    "agents/platform-runner.md", "agents/reporter.md", "skills/apply-job-boards/SKILL.md",
    "skills/apply-linkedin/SKILL.md", "skills/run-platforms/SKILL.md", "skills/run-pipeline/SKILL.md",
    "skills/answer-recruiter-questions/SKILL.md", "skills/referrals/SKILL.md", "skills/report-blocker/SKILL.md",
    "skills/apply-job-boards/references/data-first.md", "skills/setup-dashboard/SKILL.md"])
def test_every_writer_of_applied_records_is_told_to_record_tailoring(path):
    assert "`tailor: {decision" in (ROOT / path).read_text()


def test_lane_tailors_before_any_upload_and_reports_the_counts():
    lane = (ROOT / "agents/platform-runner.md").read_text()
    assert "`tailor-resume` skill before any upload" in lane and "`runId`" in lane
    for path in ("agents/reporter.md", "skills/run-platforms/SKILL.md", "skills/run-pipeline/SKILL.md"):
        assert "tailored, not needed, not possible" in (ROOT / path).read_text()
    assert "`resumeFile`" in (ROOT / "workflows/hunt.js").read_text()


def _text_of(path):
    return (ROOT / path).read_text()


def test_tailoring_instructions_give_the_upload_gate_what_it_needs():
    for path in ("skills/tailor-resume/SKILL.md", "skills/apply-job-boards/SKILL.md", "agents/resume-tailor.md",
                 "agents/platform-runner.md"):
        text = _text_of(path)
        assert "basedOn" in text and "profile.baseResumeVersion.version" in text and "tailor_allowed" in text, path


def test_a_tailored_file_passes_the_upload_gate_as_instructed():
    ok = dict(action="upload_file", file_kind="resume", file_version="v1", base_version="v1", tailor_allowed=True)
    assert safety_gate(SafetyInput(**ok, approved_version="v1")).allow
    assert safety_gate(SafetyInput(**ok, always_allowed=True)).allow
    assert not safety_gate(SafetyInput(**{**ok, "file_version": ""}, always_allowed=True)).allow


@pytest.mark.parametrize("path", ["agents/platform-runner.md", "skills/apply-job-boards/SKILL.md",
                                  "skills/run-platforms/SKILL.md", "skills/run-pipeline/SKILL.md",
                                  "skills/tailor-resume/SKILL.md", "agents/resume-tailor.md"])
def test_without_drive_nothing_is_tailored(path):
    assert "Drive is not set up" in _text_of(path)


def test_later_edits_and_unconfirmed_records():
    assert "never overwrites a `resumeFile` that is already set" in _text_of("skills/apply-job-boards/SKILL.md")
    assert 'blocked `unconfirmed`' in _text_of("agents/reporter.md")


def test_a_blocked_record_applied_by_a_later_run_takes_that_runs_id_and_tailor():
    taken_over = _app(tailor={"decision": "not_possible", "why": "one-click apply"})
    assert not {"applied_recorded", "tailoring_recorded"} & set(_check({"tailorResume": "needed"}, [taken_over], applied=1))
    rule = _text_of("skills/apply-job-boards/SKILL.md")
    assert "takes the applying run's `runId`, `tailor` and `resumeFile`" in rule
    assert "already `applied`, `to_submit` or blocked `unconfirmed`" in rule
    assert "A later edit never changes an existing record's" not in rule
    for path in ("agents/platform-runner.md", "agents/reporter.md", "skills/run-platforms/SKILL.md",
                 "skills/run-pipeline/SKILL.md", "skills/setup-dashboard/SKILL.md"):
        assert "first moves to" in _text_of(path), path
