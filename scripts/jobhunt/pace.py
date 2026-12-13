"""Pacing per site: how long to wait before the next page load, data call or apply.

Sites show "are you human" checks on fast, repeated page loads. Waiting a varied few seconds between actions, slowing
down after a check, and resting a site that keeps showing them keeps most runs free of checks. Nothing here gets past a
check: it only makes them rarer."""
from __future__ import annotations

import random
from datetime import datetime, timedelta
from typing import Literal

from pydantic import Field

from .common import Strict
from .workflow import _utc

BASE = {"data": (3.0, 7.0), "page": (8.0, 20.0), "apply": (30.0, 75.0)}
HOURLY = {"data": 240, "page": 60, "apply": 20}


class PaceInput(Strict):
    now: datetime
    site: str = Field(min_length=1)
    kind: Literal["data", "page", "apply"] = "page"
    recent: list[datetime] = Field(default_factory=list, description="times of this site's actions of the same kind in this run")
    checks: list[datetime] = Field(default_factory=list, description="times this site showed a human check in the last day")
    seed: int | None = Field(None, description="fixed seed for tests; leave out in runs")


class Pace(Strict):
    wait_seconds: float
    rest_until: datetime | None = Field(None, description="leave this site alone until then; work other sites or park its jobs")
    reasons: list[str] = Field(default_factory=list)


def pace(i: PaceInput) -> Pace:
    now = _utc(i.now)
    rng = random.Random(i.seed)
    lo, hi = BASE[i.kind]
    checks = sorted(_utc(c) for c in i.checks if now - _utc(c) <= timedelta(hours=24))
    last_hour_checks = [c for c in checks if now - c <= timedelta(hours=1)]
    reasons = []
    if len(last_hour_checks) >= 2:
        until = last_hour_checks[-1] + timedelta(hours=2)
        return Pace(wait_seconds=0, rest_until=until,
                    reasons=[f"{i.site} showed {len(last_hour_checks)} human checks in the last hour: rest it for 2 hours"])
    factor = 1.0
    if last_hour_checks:
        factor = 3.0
        reasons.append("a human check in the last hour: three times slower")
    elif checks:
        factor = 1.5
        reasons.append("a human check today: a little slower")
    recent = sorted(_utc(t) for t in i.recent if now - _utc(t) <= timedelta(hours=1))
    if len(recent) >= HOURLY[i.kind]:
        until = recent[0] + timedelta(hours=1)
        return Pace(wait_seconds=0, rest_until=until, reasons=[f"{len(recent)} {i.kind} actions on {i.site} in the last hour: rest until the hour is up"])
    wait = rng.uniform(lo, hi) * factor
    if recent:
        since = (now - recent[-1]).total_seconds()
        wait = max(0.0, wait - since)
    reasons.append(f"wait {wait:.0f}s before the next {i.kind} on {i.site}")
    return Pace(wait_seconds=round(wait, 1), reasons=reasons)
