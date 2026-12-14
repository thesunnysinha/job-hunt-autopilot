"""One run at a time: decide whether this run may take the panel's run lock.

The run lock is the panel doc `lock/run`. A run creates it with no ifVersion before it writes its runs doc, so a second
run's create is refused. The refused run reads the lock and asks this check whether the holder is still alive. A live
holder keeps the lock and the new run stops, even past its time budget, because taking it over would leave two runs
working at once. A holder that stopped (its runs doc ended, or no beat from it or its lanes for a while) gives the lock
up, and the new run takes it over with the version it read. A run releases the lock by writing releasedAt rather than deleting it, because a Codex runner may not delete panel docs."""
from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import ConfigDict, Field

from .common import Strict
from .workflow import _utc


class RunLock(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    runId: str = Field(min_length=1)
    acquiredAt: datetime | None = None
    heartbeatAt: datetime | None = None
    trigger: str | None = None
    releasedAt: datetime | None = None


class Holder(Strict):
    """The holder's runs doc, when it exists; its other fields are ignored."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    status: str = "running"
    finishedAt: datetime | None = None


class LockInput(Strict):
    now: datetime
    run_id: str = Field(min_length=1, description="the id this run is about to use")
    lock: RunLock | None = Field(None, description="the current lock/run doc, if any")
    holder: Holder | None = Field(None, description="the runs doc of lock.runId, if it exists")
    lane_beats: list[datetime | None] = Field(default_factory=list, description="heartbeatAt (or startedAt) of the holder's lanes docs")
    trigger: str | None = Field(None, description="scheduled, manual or catch_up, for the lock this run writes")
    stale_minutes: int = Field(75, ge=15, le=240, description="no beat for this long means the holder stopped; above the 60-minute lane stall limit")


class LockDecision(Strict):
    take: bool
    mine: bool = False
    stale: bool = False
    abort_run: str | None = Field(None, description="the holder's runs doc to mark aborted when it is still marked running")
    reason: str
    write: RunLock | None = Field(None, description="the lock doc to write when take is true")


def decide(i: LockInput) -> LockDecision:
    now = _utc(i.now)
    new = RunLock(runId=i.run_id, acquiredAt=now, heartbeatAt=now, trigger=i.trigger)
    lock = i.lock
    if lock is None:
        return LockDecision(take=True, reason="no run holds the lock", write=new)
    if lock.releasedAt is not None:
        return LockDecision(take=True, reason=f"run {lock.runId} released the lock", write=new)
    if lock.runId == i.run_id:
        return LockDecision(take=True, mine=True, reason="this run already holds the lock",
                            write=RunLock(runId=i.run_id, acquiredAt=lock.acquiredAt or now, heartbeatAt=now, trigger=lock.trigger))
    # A time more than a few minutes in the future (for example local time written without its offset) is ignored, so
    # it cannot hold the lock for hours after its run stopped. A lock with no usable time at all is treated as stale.
    soon = now + timedelta(minutes=5)
    stamps = [lock.acquiredAt, lock.heartbeatAt, *i.lane_beats]
    beats = [b for b in (_utc(s) for s in stamps if s is not None) if b <= soon]
    last = max(beats) if beats else None
    started = _utc(lock.acquiredAt).isoformat() if lock.acquiredAt else "at an unknown time"
    h = i.holder
    # An aborted run with no finish time may only have been marked by a catch-up check while it still works, so it is
    # judged by its beats like a running one.
    if h is not None and (h.status not in ("running", "aborted") or h.finishedAt is not None):
        why = f"run {lock.runId} has ended ({h.status}) but left the lock"
    elif last is None:
        why = f"run {lock.runId} left a lock with no usable time"
    elif now - last > timedelta(minutes=i.stale_minutes):
        why = f"run {lock.runId} has not been heard from since {last.isoformat()}"
    else:
        return LockDecision(take=False, reason=f"run {lock.runId} is in progress (started {started}, last heard {last.isoformat()})")
    abort = lock.runId if h is not None and h.status == "running" and h.finishedAt is None else None
    return LockDecision(take=True, stale=True, abort_run=abort, reason=why, write=new)
