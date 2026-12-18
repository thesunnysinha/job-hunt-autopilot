"""One run at a time: decide whether this run may take the panel's run lock.

The run lock is the panel doc `lock/run`. A run creates it with no ifVersion before it writes its runs doc, so a second
run's create is refused. The refused run reads the lock and asks this check whether the holder is still alive. A live
holder keeps the lock and the new run stops, even past its time budget, because taking it over would leave two runs
working at once. A holder that stopped (its runs doc ended and it went quiet, or no beat from it or its lanes for a while) gives the lock
up, and the new run takes it over with the version it read. A run releases the lock by writing releasedAt rather than deleting it, because a Codex runner may not delete panel docs."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from pydantic import BeforeValidator, ConfigDict, Field, TypeAdapter, field_validator, model_validator

from .common import Strict, closed_by_check
from .workflow import _utc


_TIME = TypeAdapter(datetime)
UNKNOWN_COLLECTION = re.compile(r"unknown collection", re.I)


def _time_or_none(v: Any) -> datetime | None:
    """Panel docs are written by agents, so a time they wrote badly counts as no beat rather than stopping every run."""
    if v is None or isinstance(v, datetime):
        return v
    try:
        return _TIME.validate_python(v)
    except Exception:
        return None


Time = Annotated[datetime | None, BeforeValidator(_time_or_none)]
Text = Annotated[str, BeforeValidator(lambda v: v if isinstance(v, str) else "")]
OptText = Annotated[str | None, BeforeValidator(lambda v: v if isinstance(v, str) else None)]


def _unwrap(v: Any) -> Any:
    """The Codex Site returns a doc as {id, data, revision}. Read as it is, every field would be lost (a lock would name
    no run, a finished runs doc would read as running), so read the doc inside it."""
    if isinstance(v, dict) and isinstance(v.get("data"), dict) and "revision" in v:
        return v["data"]
    return v


class RunLock(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    runId: Text = ""
    acquiredAt: Time = None
    heartbeatAt: Time = None
    trigger: OptText = None
    releasedAt: Any = None

    _unwrap = model_validator(mode="before")(classmethod(lambda cls, v: _unwrap(v)))


class Holder(Strict):
    """The holder's runs doc, when it exists; its other fields are ignored."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    _unwrap = model_validator(mode="before")(classmethod(lambda cls, v: _unwrap(v)))

    status: Annotated[str, BeforeValidator(lambda v: v if isinstance(v, str) and v.strip() else "running")] = "running"
    finishedAt: Annotated[Any, BeforeValidator(lambda v: v if v not in ("", None) else None)] = None
    check: Any = None


class LockInput(Strict):
    now: datetime
    run_id: str = Field(min_length=1, description="the id this run is about to use")
    lock: RunLock | None = Field(None, description="the current lock/run doc, if any")
    holder: Holder | None = Field(None, description="the runs doc of lock.runId, if it exists")
    lane_beats: list[Time] = Field(default_factory=list, description="heartbeatAt (or startedAt) of the holder's lanes docs")
    trigger: str | None = Field(None, description="scheduled, manual or catch_up, for the lock this run writes")
    stale_minutes: int = Field(75, ge=15, le=240, description="no beat for this long means the holder stopped; above the 60-minute lane stall limit")
    ended_grace_minutes: int = Field(30, ge=1, le=60, description="a holder whose runs doc ended keeps the lock this long after its last beat, for its reporter, run check and release")
    store_error: str | None = Field(None, description="why the panel refused to create lock/run, when it did (empty text still means it was refused)")
    local_offset_minutes: int | None = Field(None, ge=-720, le=840, description="the user's UTC offset, for lock times written without one")

    @field_validator("now")
    @classmethod
    def _now_has_offset(cls, v: datetime) -> datetime:
        # A local time read as UTC would make live beats look hours old (or drop them as future), so refuse it.
        if v.tzinfo is None:
            raise ValueError("now must carry its offset, for example 2026-12-14T10:00:00Z")
        return v


class LockDecision(Strict):
    take: bool
    redeploy: bool = Field(False, description="the panel cannot store the run lock and must be redeployed before runs go on")
    mine: bool = False
    stale: bool = False
    abort_run: str | None = Field(None, description="the holder's runs doc to mark aborted when it is still marked running")
    reason: str
    write: RunLock | None = Field(None, description="the lock doc to write when take is true")


def _as_utc(t: datetime, offset: int | None, now: datetime) -> datetime:
    """A time written without its offset is read in the user's offset when it is known. When it is not, the time could
    be fresh in some time zone, so it counts as the latest it could be (never later than now): a live lock is never
    handed over because an agent wrote local time."""
    if t.tzinfo:
        return _utc(t)
    if offset is not None:
        return t.replace(tzinfo=timezone.utc) - timedelta(minutes=offset)
    return min(t.replace(tzinfo=timezone.utc) + timedelta(hours=12), now)


def decide(i: LockInput) -> LockDecision:
    now = _utc(i.now)
    new = RunLock(runId=i.run_id, acquiredAt=now, heartbeatAt=now, trigger=i.trigger)
    lock = i.lock
    if lock is None:
        if i.store_error is not None:
            # The create was refused yet no lock reads back. Running unlocked could start a second run beside this one,
            # so stop either way. Only a refused collection (a Codex Site deployed before the run lock) means the panel
            # cannot keep the lock and must be redeployed; any other refusal is a passing failure.
            if UNKNOWN_COLLECTION.search(i.store_error):
                return LockDecision(take=False, redeploy=True,
                                    reason=f"the panel did not store the run lock ({i.store_error}): redeploy the panel, then run again")
            return LockDecision(take=False,
                                reason=f"the run lock could not be created or read back ({i.store_error}): try the run again later")
        return LockDecision(take=True, reason="no run holds the lock", write=new)
    if lock.releasedAt not in (None, "", False):
        return LockDecision(take=True, reason=f"run {lock.runId or '(unnamed)'} released the lock", write=new)
    if lock.runId and lock.runId == i.run_id:
        return LockDecision(take=True, mine=True, reason="this run already holds the lock",
                            write=RunLock(runId=i.run_id, acquiredAt=lock.acquiredAt or now, heartbeatAt=now, trigger=lock.trigger))
    # A time more than a few minutes in the future (for example local time written without its offset) is ignored, so
    # it cannot hold the lock for hours after its run stopped. A lock with no usable time at all is treated as stale.
    name = lock.runId or "(unnamed)"
    soon = now + timedelta(minutes=5)
    stamps = [lock.acquiredAt, lock.heartbeatAt, *i.lane_beats]
    beats = [b for b in (_as_utc(s, i.local_offset_minutes, now) for s in stamps if s is not None) if b <= soon]
    last = max(beats) if beats else None
    started = _utc(lock.acquiredAt).isoformat() if lock.acquiredAt else "at an unknown time"
    h = i.holder
    # An aborted run with no finish time may only have been marked by a catch-up check while it still works, so it is
    # judged by its beats like a running one, unless its own last check closed it.
    # A holder whose runs doc says it ended still has its reporter, run check and release to do, so it keeps the lock
    # while it beats; once it has been quiet for a short while it has left the lock behind.
    ended = h is not None and (h.status not in ("running", "aborted") or h.finishedAt is not None or (h.status == "aborted" and closed_by_check(h.check)))
    if ended and (last is None or now - last > timedelta(minutes=i.ended_grace_minutes)):
        why = f"run {name} has ended ({h.status}) but left the lock"
    elif last is None:
        why = f"run {name} left a lock with no usable time"
    elif now - last > timedelta(minutes=i.stale_minutes):
        why = f"run {name} has not been heard from since {last.isoformat()}"
    else:
        return LockDecision(take=False, reason=f"run {name} is in progress (started {started}, last heard {last.isoformat()})")
    abort = (lock.runId or None) if h is not None and h.status == "running" and h.finishedAt is None else None
    return LockDecision(take=True, stale=True, abort_run=abort, reason=why, write=new)
