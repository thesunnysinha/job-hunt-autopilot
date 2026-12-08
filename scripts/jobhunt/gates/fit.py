"""fit gate: should this job be applied to at all."""
from __future__ import annotations

from pydantic import Field

from ..common import Decision, Strict, deny
from ..models import Job, Profile


class FitInput(Strict):
    profile: Profile
    job: Job
    applied: list[str] = Field(default_factory=list, description="'company|role' keys, lowercase")


def fit_gate(i: FitInput) -> Decision:
    p, j = i.profile, i.job
    key = f"{j.company}|{j.role}".lower()
    if key in {a.lower() for a in i.applied}:
        return deny("already applied to this company and role")
    if j.ats and any(a.lower() == j.ats.lower() for a in p.avoid_ats):
        return deny(f"applies through {j.ats}, which the user avoids")
    blob = f"{j.role} {j.text}".lower()
    hits = [d for d in p.deal_breakers if d and d.lower() in blob]
    if hits:
        return deny("deal-breaker found: " + ", ".join(hits))
    if j.min_exp is not None and j.min_exp > p.total_exp + p.max_exp_gap:
        return deny(f"needs {j.min_exp} years, profile has {p.total_exp}")
    if j.salary_max_lpa is not None and p.ctc_min is not None and j.salary_max_lpa < p.ctc_min:
        if not (j.is_mnc and p.mnc_relax):
            return deny(f"top of range {j.salary_max_lpa} is below the minimum {p.ctc_min}")
    if p.locations and not j.remote and j.location:
        loc = j.location.lower()
        if not any(x.lower() in loc or loc in x.lower() for x in p.locations):
            return deny(f"location {j.location} is not in the target list")
    return Decision(allow=True, reasons=["passes fit checks"])
