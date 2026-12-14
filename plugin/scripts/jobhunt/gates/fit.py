"""fit gate: should this job be applied to at all."""
from __future__ import annotations

import re
from datetime import date

from pydantic import Field

from ..common import Decision, Strict, deny
from ..dates import blocking_date
from ..models import Job, Profile

# Apply links that are known to lead nowhere: Foundit's old monsterindia.com "event/triumph" redirect returns to the
# Foundit home page with no form.
DEAD_APPLY = re.compile(r"^https?://(?:[a-z0-9-]+\.)*monsterindia\.com(?:/|$)|/event/triumph\b", re.I)


class FitInput(Strict):
    profile: Profile
    job: Job
    applied: list[str] = Field(default_factory=list, description="'company|role' keys, lowercase")
    applied_listings: list[str] = Field(default_factory=list, description="listing ids already applied to, from jobhunt_match.py identity")
    user_queued: bool = Field(default=False, description="job came from the user's own queue: location, experience and salary become flags, not denials")
    today: date | None = Field(default=None, description="the run's date in the user's time zone; turns on the posting-date checks")


def fit_gate(i: FitInput) -> Decision:
    p, j = i.profile, i.job
    key = f"{j.company}|{j.role}".lower()
    if j.listing_id and j.listing_id.lower() in {a.lower() for a in i.applied_listings}:
        return deny("already applied to this listing")
    seen: list[str] = []
    if key in {a.lower() for a in i.applied}:
        # A second opening with the same title goes ahead only when the user queued it and its listing id is new.
        if not (i.user_queued and j.listing_id):
            return deny("already applied to this company and role")
        seen.append("another opening with the same title at this company was applied to before")
    if j.ats and any(a.lower() == j.ats.lower() for a in p.avoid_ats):
        return deny(f"applies through {j.ats}, which the user avoids")
    if p.quick_apply_only and j.apply_mode not in ("quick", "easy", "one_click"):
        why = f"apply mode is {j.apply_mode}" if j.apply_mode else "the page does not show a quick or easy apply"
        if not i.user_queued:
            return deny(f"quick apply only is on and {why}: not applying on a company or other site")
        return Decision(allow=True, reasons=["user-queued job: proceeding without a confirmed quick apply"], flags=[*seen, f"quick_apply_only: {why}"])
    if j.apply_url and DEAD_APPLY.search(j.apply_url):
        return deny("the apply link leads back to the board's home page with no form (dead external link): apply on the company's own careers page if you want it")
    if i.today:
        why = blocking_date(j.text, i.today, p.notice_days)
        if why:
            return deny(why)
    blob = f"{j.role} {j.text}".lower()
    hits = [d for d in p.deal_breakers if d and d.lower() in blob]
    if hits:
        return deny("deal-breaker found: " + ", ".join(hits))
    soft: list[str] = []
    if j.min_exp is not None and j.min_exp > p.total_exp + p.max_exp_gap:
        soft.append(f"needs {j.min_exp} years, profile has {p.total_exp}")
    if j.salary_max_lpa is not None and p.ctc_min is not None and j.salary_max_lpa < p.ctc_min:
        if not (j.is_mnc and p.mnc_relax):
            soft.append(f"top of range {j.salary_max_lpa} is below the minimum {p.ctc_min}")
    if p.locations and not j.remote and j.location:
        loc = j.location.lower()
        if not any(x.lower() in loc or loc in x.lower() for x in p.locations):
            soft.append(f"location {j.location} is not in the target list")
    if soft and not i.user_queued:
        return deny(soft[0])
    if soft:
        return Decision(allow=True, reasons=["user-queued job: proceeding despite fit flags"], flags=[*seen, *soft])
    return Decision(allow=True, reasons=["passes fit checks"], flags=seen)
