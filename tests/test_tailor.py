import sys, pathlib
from jobhunt.gates import TailorInput, tailor_gate, PathInput, drivepath_gate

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
