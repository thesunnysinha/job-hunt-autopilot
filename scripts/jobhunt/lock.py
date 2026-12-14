"""One run at a time: decide whether this run may take the panel's run lock.

The run lock is the panel doc `lock/run`. A run creates it with no ifVersion before it writes its runs doc, so a second
run's create is refused. The refused run reads the lock and asks this check whether the holder is still alive. A live
holder keeps the lock and the new run stops; a holder that stopped (its runs doc ended, no beat from it or its lanes for
a while, or past its time budget) gives the lock up, and the new run takes it over with the version it read. A run
releases the lock by writing releasedAt rather than deleting it, because a Codex runner may not delete panel docs."""
from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import Field

from .common import Strict
from .workflow import _utc


class RunLock(Strict):
    runId: str = Field(min_length=1)
    acquiredAt: datetime
    heartbeatAt: datetime | None = None
    trigger: str | None = None
    releasedAt: datetime | None = None


class Holder(Strict):
    """The holder's runs doc, when it exists."""

    status: str = "running"
    finishedAt: datetime | None = None


class LockInput(Strict):
    now: datetime
    run_id: str = Field(min_length=1, description="the id this run is about to use")
    lock: RunLock | None = Field(None, description="the current lock/run doc, if any")
    holder: Holder | None = Field(None, description="the runs doc of lock.runId, if it exists")
    lane_beats: list[datetime] = Field(default_factory=list, description="heartbeatAt of the holder's lanes docs")
    budget_minutes: int = Field(0, ge=0, le=720, description="profile runBudgetMinutes; 0 means no limit")
    stale_minutes: int = Field(45, ge=15, le=240, description="no beat for this long means the holder stopped")


class LockDecision(Strict):
    take: bool
    mine: bool = False
    stale: bool = False
    abort_run: str | None = Field(None, description="the holder's runs doc to mark aborted when it is still marked running")
    reason: str
    write: RunLock | None = Field(None, description="the lock doc to write when take is true")


def decide(i: LockInput) -> LockDecision:
    now = _utc(i.now)
    new = RunLock(runId=i.run_id, acquiredAt=now, heartbeatAt=now)
    lock = i.lock
    if lock is None:
        return LockDecision(take=True, reason="no run holds the lock", write=new)
    if lock.releasedAt is not None:
        return LockDecision(take=True, reason=f"run {lock.runId} released the lock", write=new)
    if lock.runId == i.run_id:
        return LockDecision(take=True, mine=True, reason="this run already holds the lock",
                            write=RunLock(runId=i.run_id, acquiredAt=lock.acquiredAt, heartbeatAt=now, trigger=lock.trigger))
    acquired = _utc(lock.acquiredAt)
    beats = [acquired] + ([_utc(lock.heartbeatAt)] if lock.heartbeatAt else []) + [_utc(b) for b in i.lane_beats]
    last = max(beats)
    ceiling = timedelta(minutes=max(i.budget_minutes, 180) + 60)
    h = i.holder
    if h is not None and (h.status != "running" or h.finishedAt is not None):
        why = f"run {lock.runId} has ended ({h.status}) but left the lock"
    elif now - last > timedelta(minutes=i.stale_minutes):
        why = f"run {lock.runId} has not been heard from since {last.isoformat()}"
    elif now - acquired > ceiling:
        why = f"run {lock.runId} started at {acquired.isoformat()} and is past its time budget"
    else:
        return LockDecision(take=False, reason=f"run {lock.runId} is in progress (started {acquired.isoformat()}, last heard {last.isoformat()})")
    abort = lock.runId if h is not None and h.status == "running" and h.finishedAt is None else None
    return LockDecision(take=True, stale=True, abort_run=abort, reason=why, write=new)
