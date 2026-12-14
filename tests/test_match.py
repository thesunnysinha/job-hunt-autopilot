import json
import subprocess
import sys
from pathlib import Path

import jobhunt_match as m

SCRIPT = (Path(__file__).resolve().parents[1] / "plugin") / "scripts" / "jobhunt_match.py"

PROFILE = {
    "roles": ["AI Engineer", "Machine Learning Engineer"],
    "keywords": "LangChain, RAG",
    "skill_years": {"Python": 6, "PyTorch": 3, "LLM": 2, "FastAPI": 4},
    "total_exp": 6,
    "max_exp_gap": 2,
    "locations": ["Bangalore", "Remote"],
    "ctc_min": 30,
    "ctc_expected": 40,
}

LONG = ("We are hiring an engineer to build retrieval systems with Python, PyTorch and LangChain. "
        "You will design RAG pipelines, ship FastAPI services, evaluate LLM outputs and work with product teams. ") * 3


def job(**kw):
    base = {"company": "Acme", "role": "Senior ML Engineer", "platform": "LinkedIn", "location": "Bengaluru",
            "exp_min": 5, "exp_max": 9, "salary_max_lpa": 45, "description": LONG}
    base.update(kw)
    return base


def test_strong_match_scores_five_with_high_confidence():
    r = m.score_job(job(), PROFILE)
    assert r["fit_score"] == 5 and r["fit_confidence"] == "high"
    assert r["fit_line"] == "Fit 5 of 5, high confidence"
    assert any("skills named" in x for x in r["fit_reasons"])


def test_off_target_title_and_low_pay_scores_low():
    r = m.score_job(job(role="Sales Manager", description="Sell things. " * 40, salary_max_lpa=10, location="Pune"), PROFILE)
    assert r["fit_score"] <= 2


def test_missing_fields_lower_confidence_not_score():
    r = m.score_job({"company": "Acme", "role": "AI Engineer"}, PROFILE)
    assert r["fit_confidence"] == "low"
    assert "not shown" in r["fit_line"]
    assert r["fit_score"] == 5


def test_score_ranks_and_applies_minimum_only_when_confident():
    d = {"profile": PROFILE, "min_score": 4, "jobs": [
        job(role="Sales Manager", description="Sell things. " * 40, salary_max_lpa=10, location="Pune", link="a"),
        job(link="b"),
        {"company": "X", "role": "Data Analyst", "link": "c"},
    ]}
    out = m.score(d)
    assert [j["link"] for j in out["jobs"]] == ["b", "c"]
    assert [j["link"] for j in out["below"]] == ["a"]
    assert "under your minimum" in out["below"][0]["reason"]


def test_user_queued_job_is_never_held_back_by_minimum():
    out = m.score({"profile": PROFILE, "min_score": 5, "jobs": [job(role="Sales Manager", user_queued=True)]})
    assert len(out["jobs"]) == 1 and not out["below"]


def test_identity_reads_ats_and_board_ids():
    ids = m.identity({"urls": [
        "https://boards.greenhouse.io/acme/jobs/4012345",
        "https://acme.com/careers?gh_jid=4012345",
        "https://jobs.lever.co/acme/1a2b3c4d-1111-2222-3333-444455556666/apply",
        "https://acme.wd5.myworkdayjobs.com/en-US/careers/job/Bengaluru/ML-Engineer_R12345",
        "https://www.linkedin.com/jobs/view/ml-engineer-at-acme-3999888777",
        "https://www.naukri.com/job-listings-ml-engineer-acme-3-to-6-years-121224500123",
        "https://example.com/careers",
    ]})["ids"]
    assert list(ids.values()) == ["greenhouse:acme:4012345", "greenhouse:*:4012345",
                                  "lever:acme:1a2b3c4d-1111-2222-3333-444455556666", "workday:acme:R12345",
                                  "linkedin:3999888777", "naukri:121224500123", None]


def test_same_listing_on_an_embedded_board_matches_the_direct_link():
    out = m.dedupe({"jobs": [job(link="https://acme.com/careers?gh_jid=4012345")],
                    "known": [{"company": "Acme", "role": "Senior ML Engineer", "id": "app1",
                               "link": "https://boards.greenhouse.io/acme/jobs/4012345"}]})
    assert out["jobs"][0]["dedupe"] == "same_listing" and out["jobs"][0]["dedupe_ref"] == "app1"


def test_same_title_with_new_id_and_same_text_is_a_repost():
    out = m.dedupe({"jobs": [job(link="https://boards.greenhouse.io/acme/jobs/5000001")],
                    "known": [{**job(link="https://boards.greenhouse.io/acme/jobs/4012345"), "id": "app1"}]})
    assert out["jobs"][0]["dedupe"] == "repost"


def test_same_title_with_new_id_and_different_text_is_a_separate_opening():
    other = ("This role sits in the payments team in Mumbai and owns fraud models, feature stores, "
             "batch scoring jobs and the on-call rotation for risk services across three regions. ") * 3
    out = m.dedupe({"jobs": [job(link="https://boards.greenhouse.io/acme/jobs/5000001", description=other)],
                    "known": [{**job(link="https://boards.greenhouse.io/acme/jobs/4012345"), "id": "app1"}]})
    assert out["jobs"][0]["dedupe"] == "separate_opening"
    assert out["counts"]["separate_opening"] == 1


def test_same_title_without_ids_or_text_counts_as_repost():
    out = m.dedupe({"jobs": [{"company": "Acme", "role": "Sr. ML Engineer"}],
                    "known": [{"company": "acme", "role": "Senior ML Engineer", "id": "app1"}]})
    assert out["jobs"][0]["dedupe"] == "repost"


def test_batch_duplicates_are_marked():
    out = m.dedupe({"jobs": [job(link="https://jobs.lever.co/acme/abc"), job(link="https://jobs.lever.co/acme/abc/apply")],
                    "known": []})
    assert [j["dedupe"] for j in out["jobs"]] == ["new", "duplicate_in_batch"]


def test_cli_usage_and_bad_json():
    bad = subprocess.run([sys.executable, str(SCRIPT), "nope"], capture_output=True, text=True)
    assert bad.returncode == 2
    broken = subprocess.run([sys.executable, str(SCRIPT), "score"], input="{", capture_output=True, text=True)
    assert broken.returncode == 2
    ok = subprocess.run([sys.executable, str(SCRIPT), "identity"], input=json.dumps({"urls": ["https://jobs.ashbyhq.com/acme/x1"]}),
                        capture_output=True, text=True)
    assert json.loads(ok.stdout)["ids"]["https://jobs.ashbyhq.com/acme/x1"] == "ashby:acme:x1"


def test_fit_gate_listing_rules():
    import jobhunt.gates as g
    from test_gates import J, P
    applied = ["acme|ai engineer"]
    same = g.fit_gate(g.FitInput(profile=P, job={**J, "listing_id": "greenhouse:acme:1"}, applied=applied,
                                 applied_listings=["greenhouse:acme:1"], user_queued=True))
    assert not same.allow and same.reasons == ["already applied to this listing"]
    auto = g.fit_gate(g.FitInput(profile=P, job={**J, "listing_id": "greenhouse:acme:2"}, applied=applied,
                                 applied_listings=["greenhouse:acme:1"]))
    assert not auto.allow
    queued = g.fit_gate(g.FitInput(profile=P, job={**J, "listing_id": "greenhouse:acme:2"}, applied=applied,
                                   applied_listings=["greenhouse:acme:1"], user_queued=True))
    assert queued.allow and any("another opening" in f for f in queued.flags)
