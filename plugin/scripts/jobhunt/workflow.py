"""Typed workflow for one job moving through the hunt pipeline.

A Ticket carries a job through ordered stages. `advance` only moves it forward
when the evidence for the stage being left is present, so a stage cannot be
skipped. The CLI lives in cli.py.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import AliasChoices, ConfigDict, Field, field_validator, model_validator

from .common import Strict, closed_by_check


class Stage(str, Enum):
    DISCOVER = "discover"
    TRIAGE = "triage"
    PREPARE = "prepare"
    TAILOR = "tailor"
    APPLY = "apply"
    VERIFY = "verify"
    RECORD = "record"
    DONE = "done"
    DROPPED = "dropped"


ORDER = [Stage.DISCOVER, Stage.TRIAGE, Stage.PREPARE, Stage.TAILOR, Stage.APPLY, Stage.VERIFY, Stage.RECORD, Stage.DONE]


class Evidence(Strict):
    """Facts the previous agent must hand over before the ticket moves on."""

    fit_allowed: bool | None = Field(None, description="fit gate result")
    answers_checked: int = Field(0, ge=0, description="answers that passed the answer gate")
    answers_total: int = Field(0, ge=0, description="questions found on the form")
    safety_allowed: bool | None = Field(None, description="safety gate result for the submit action")
    submitted: bool | None = Field(None, description="submit control was used")
    confirmation: str | None = Field(None, description="confirmation text, status badge or 200 response seen")
    tailor_required: bool = Field(False, description="resume and cover letter must be made for this job")
    humanized: bool | None = Field(None, description="humanizer ran on the text before the gate")
    tailor_allowed: bool | None = Field(None, description="tailor gate result")
    drive_uploaded: bool | None = Field(None, description="files saved under Company/Role in Drive")
    sheet_required: bool = Field(False, description="tracker sheet is enabled")
    sheet_logged: bool | None = Field(None, description="row written to the tracker sheet")
    drop_reason: str | None = None


class Ticket(Strict):
    key: str = Field(..., min_length=3, description="company|role, lowercase")
    platform: str = Field(..., min_length=1)
    stage: Stage = Stage.DISCOVER
    attempts: int = Field(0, ge=0, description="failed tries at the current stage")
    max_retries: int = Field(3, ge=1, le=10, description="tries allowed per stage before the job is dropped")


class Result(Strict):
    ok: bool
    stage: Stage
    reasons: list[str] = Field(default_factory=list)
    next_agent: str | None = None
    attempts: int = 0


AGENT_FOR = {
    Stage.DISCOVER: "job-scout",
    Stage.TRIAGE: "fit-triager",
    Stage.PREPARE: "answer-preparer",
    Stage.TAILOR: "resume-tailor",
    Stage.APPLY: "applicator",
    Stage.VERIFY: "verifier",
    Stage.RECORD: "reporter",
}


def _exit_requirements(t: Ticket, e: Evidence) -> list[str]:
    s = t.stage
    if s == Stage.DISCOVER:
        return []
    if s == Stage.TRIAGE and e.fit_allowed is not True:
        return ["fit gate must allow before preparing"]
    if s == Stage.PREPARE:
        if e.answers_total and e.answers_checked < e.answers_total:
            return [f"{e.answers_total - e.answers_checked} answers have not passed the answer gate"]
    if s == Stage.TAILOR and e.tailor_required:
        out = []
        if e.humanized is not True:
            out.append("run the humanizer on the text before the tailor gate")
        if e.tailor_allowed is not True:
            out.append("tailor gate must allow the resume and cover letter")
        if e.drive_uploaded is not True:
            out.append("tailored files are not saved in Drive yet")
        return out
    if s == Stage.APPLY:
        out = []
        if e.safety_allowed is not True:
            out.append("safety gate must allow the submit")
        if e.submitted is not True:
            out.append("submit has not happened")
        return out
    if s == Stage.VERIFY and not (e.confirmation or "").strip():
        return ["no confirmation seen; an unconfirmed submit is not applied"]
    if s == Stage.RECORD and e.sheet_required and e.sheet_logged is not True:
        return ["tracker sheet row not written"]
    return []


def advance(t: Ticket, e: Evidence) -> Result:
    """Move one step forward, or drop, or refuse. Never skips a stage."""
    if t.stage in (Stage.DONE, Stage.DROPPED):
        return Result(ok=False, stage=t.stage, reasons=["ticket is closed"])
    if e.drop_reason:
        return Result(ok=True, stage=Stage.DROPPED, reasons=[e.drop_reason])
    missing = _exit_requirements(t, e)
    if missing:
        tries = t.attempts + 1
        if tries >= t.max_retries and t.stage == Stage.RECORD:
            return Result(ok=True, stage=Stage.DONE, reasons=["applied, but logging failed: " + "; ".join(missing)], attempts=tries)
        if tries >= t.max_retries:
            return Result(ok=True, stage=Stage.DROPPED, reasons=[f"{t.max_retries} tries used at {t.stage.value}: " + "; ".join(missing)], attempts=tries)
        return Result(ok=False, stage=t.stage, reasons=missing, next_agent=AGENT_FOR.get(t.stage), attempts=tries)
    nxt = ORDER[ORDER.index(t.stage) + 1]
    return Result(ok=True, stage=nxt, next_agent=AGENT_FOR.get(nxt))


COMPANY_SITE_LANE = "Company site"
COMPANY_SITE_SOURCES = ("web_crawler", "google_jobs", "company_sites")


class Platform(Strict):
    name: str
    needs_browser: bool = True
    logged_in: bool = True


# Job platforms a queued link may point to, by host. A link to one that is not saved is proposed as a new platform.
JOB_BOARDS = {
    "linkedin.com": "LinkedIn", "naukri.com": "Naukri", "foundit.in": "Foundit", "hirist.tech": "Hirist", "hirist.com": "Hirist",
    "instahyre.com": "Instahyre", "cutshort.io": "Cutshort", "wellfound.com": "Wellfound", "indeed.com": "Indeed",
    "glassdoor.com": "Glassdoor", "glassdoor.co.in": "Glassdoor", "iimjobs.com": "iimjobs", "shine.com": "Shine",
    "monster.com": "Monster", "foundit.com": "Foundit", "apna.co": "apna", "internshala.com": "Internshala",
    "timesjobs.com": "TimesJobs", "dice.com": "Dice", "ziprecruiter.com": "ZipRecruiter", "updazz.com": "Updazz",
}


class QueueLink(Strict):
    """One pending panel queue doc; other fields of the doc are ignored."""
    model_config = ConfigDict(extra="ignore")
    id: str
    url: str = ""
    addedAt: Any = None
    routeTo: str = Field("", description="set by the Company site lane (with status blocked) when the company's own site has no posting, so the link's job platform lane takes it; recover sets it to the lane a crashed link goes back to")

    @field_validator("url", "routeTo", mode="before")
    @classmethod
    def _none_is_empty(cls, v):
        return "" if v is None else v


def _link_host(url: str) -> str | None:
    """The host of an http(s) link, lower case and without www., or None when it is not a web link."""
    try:
        parts = urlsplit(str(url or "").strip())
        host = parts.hostname or ""
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or not host:
        return None
    return host[4:] if host.startswith("www.") else host


def _board(host: str | None) -> tuple[str, str] | None:
    """(name, board host) when the host is a known job platform or one of its subdomains; never a look-alike."""
    for b, name in JOB_BOARDS.items():
        if host and (host == b or host.endswith("." + b)):
            return name, b
    return None


def _board_of_name(name: str) -> str | None:
    """The job board a platform name stands for: "Naukri.com", "naukri", "LinkedIn Jobs" and "Indeed India" all
    name a board, so a saved platform is never proposed again under its board's own name."""
    n = name.strip().lower().removeprefix("www.")
    if not n:
        return None
    hit = _board(n)
    if hit:
        return hit[0].lower()
    return next((b.lower() for b in JOB_BOARDS.values() if re.match(rf"{re.escape(b.lower())}(?![a-z0-9])", n)), None)


def _by_board(names: dict[str, str]) -> dict[str, str]:
    """Add each name's board as another key for the same display name; an exact name keeps its own entry."""
    out = dict(names)
    for k, v in names.items():
        b = _board_of_name(k)
        if b and b not in out:
            out[b] = v
    return out


def _added(v) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00")) if isinstance(v, str) else None
    except ValueError:
        return None
    return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)) if d else None


class PlanInput(Strict):
    platforms: list[Platform]
    shared_browser: bool = Field(True, description="one logged-in browser window for all platforms (each lane still gets its own tab)")
    max_parallel: int = Field(3, ge=1, le=6, description="platform lanes that may run at the same time; 1 means one platform after another")
    keep_exploring: bool = Field(False, description="profile keepExploring: also look for new platforms and jobs outside the saved platforms")
    explore_sources: list[str] = Field(default_factory=list, description="subset of google_jobs, new_platforms, company_sites, web_search, web_crawler the user turned on")
    quick_apply_only: bool = Field(False, description="profile quickApplyOnly: company-site discovery is dropped because those jobs cannot be applied to")
    company_site_hunt: bool = Field(True, description="profile companySiteHunt (unset means on): every run searches the web, Google Jobs and company career pages and applies in a Company site lane, whether or not keep_exploring is on")
    budget_minutes: int = Field(0, ge=0, le=720, description="total minutes for one run; 0 means no limit")
    explore_percent: int = Field(30, ge=0, le=100, description="share of the budget spent exploring when exploring is on")
    queue: list[QueueLink] = Field(default_factory=list, description="the panel queue docs with status pending, and blocked ones with routeTo set")
    saved_platforms: list[str] = Field(default_factory=list, description="names of every saved platform, turned on or off, so a link to one the user turned off is never proposed again")


class Plan(Strict):
    serial_browser_lane: list[str]
    parallel_lane: list[str]
    skipped: list[str]
    notes: list[str]
    lanes: list[str] = Field(default_factory=list, description="one lane agent per platform, in start order")
    max_parallel: int = 3
    waves: list[list[str]] = Field(default_factory=list, description="start order in groups of max_parallel; start the next lane as soon as one finishes")
    explore: list[str] = Field(default_factory=list, description="exploration sources to run; empty when exploring is off")
    apply_minutes: int = Field(0, description="minutes for the platform lanes; 0 means no limit")
    explore_minutes: int = Field(0, description="minutes for exploration; 0 means no limit")
    company_site_lane: bool = Field(False, description="a Company site lane applies on company career sites and ATS forms this run")
    queue_lanes: dict[str, list[str]] = Field(default_factory=dict, description="queue ids per lane, oldest first; each lane takes them before anything else")
    queue_unrouted: list[dict] = Field(default_factory=list, description="queue links no lane takes this run: write the reason as their result with this run's lastRunId")
    new_platforms: list[dict] = Field(default_factory=list, description="job platforms queued links point to that are not saved: add each to the panel's platforms")
    company_site_queue_only: bool = Field(False, description="the Company site lane is open only for queued links (quick apply only on or the company-site hunt off): jobs found by discovery are saved as leads, not given to it")


def plan(i: PlanInput) -> Plan:
    """Split work: browser-bound stages share one lane, pure prep can fan out."""
    skipped = [p.name for p in i.platforms if not p.logged_in]
    active = [p for p in i.platforms if p.logged_in]
    browser = [p.name for p in active if p.needs_browser]
    other = [p.name for p in active if not p.needs_browser]
    lanes = browser + other
    notes = ["each platform is one lane agent with its own browser tab; jobs inside a lane run one at a time"]
    if i.max_parallel == 1:
        notes.append("max_parallel is 1: lanes run one after another")
    else:
        notes.append(f"up to {i.max_parallel} lanes at once; a platform never has two lanes, so one account is never driven twice")
    allowed = {"google_jobs", "new_platforms", "company_sites", "web_search", "web_crawler"}
    explore = [x for x in i.explore_sources if x in allowed] if i.keep_exploring else []
    company_lane = False
    if i.company_site_hunt:
        explore += [x for x in COMPANY_SITE_SOURCES if x not in explore]
        if i.quick_apply_only:
            notes.append("company-site hunt is on but quick apply only is on: jobs found on company sites are saved as leads for the user to apply, not applied")
        else:
            if not any(n.lower() == COMPANY_SITE_LANE.lower() for n in lanes):
                lanes.append(COMPANY_SITE_LANE)
            company_lane = True
            notes.append("company-site hunt: every run searches the web, Google Jobs and company career pages, and the Company site lane applies on the company's own site or ATS")
    if i.quick_apply_only and "company_sites" in explore:
        explore = [x for x in explore if x != "company_sites"]
        notes.append("quick apply only: company career pages are not explored")
    q_lanes, unrouted, new_platforms = _route_queue(i, active)
    queue_only = False
    if COMPANY_SITE_LANE in q_lanes and not company_lane:
        if not any(n.lower() == COMPANY_SITE_LANE.lower() for n in lanes):
            lanes.append(COMPANY_SITE_LANE)
        company_lane = queue_only = True
        notes.append("queued links: the Company site lane takes them this run, whatever the company-site hunt and quick apply only settings say")
    # Lanes holding the user's links start first, in the order of their oldest link, so a short run still takes them.
    # The hunt's own Company site lane waits for discovery as before (its queue links still go first inside it).
    first = [n for n in q_lanes if n != COMPANY_SITE_LANE or queue_only]
    lanes = [n for n in first if n in lanes] + [n for n in lanes if n not in first]
    waves = [lanes[k:k + i.max_parallel] for k in range(0, len(lanes), i.max_parallel)]
    if explore:
        notes.append("exploring is on: sources are read-only until the user approves a new platform or account")
    apply_m = explore_m = 0
    if i.budget_minutes:
        explore_m = round(i.budget_minutes * i.explore_percent / 100) if explore else 0
        apply_m = i.budget_minutes - explore_m
        notes.append(f"time budget {i.budget_minutes} min: {apply_m} applying, {explore_m} exploring; stop starting new jobs when a share is used")
    return Plan(serial_browser_lane=browser, explore=explore, apply_minutes=apply_m, explore_minutes=explore_m, parallel_lane=other, skipped=skipped, notes=notes, lanes=lanes,
                max_parallel=i.max_parallel, waves=waves, company_site_lane=company_lane,
                queue_lanes=q_lanes, queue_unrouted=unrouted, new_platforms=new_platforms, company_site_queue_only=queue_only)


def _route_queue(i: PlanInput, active: list[Platform]) -> tuple[dict[str, list[str]], list[dict], list[dict]]:
    """Every queued link goes to the Company site lane, which checks it with link-validator and applies on the
    company's own careers site. A link the lane sent back (no posting on the company's site) goes to its job
    platform's lane. Links to job platforms that are not saved are proposed as new platforms."""
    live = _by_board({p.name.lower(): p.name for p in active})
    on = _by_board({p.name.lower(): p.name for p in i.platforms})
    saved = {**_by_board({x.strip().lower(): x.strip() for x in i.saved_platforms if x.strip()}), **on}
    dated = sorted((x for x in i.queue if _added(x.addedAt)), key=lambda x: _added(x.addedAt))
    order = dated + [x for x in i.queue if not _added(x.addedAt)]
    lanes: dict[str, list[str]] = {}
    unrouted: list[dict] = []
    new: dict[str, dict] = {}
    for q in order:
        host = _link_host(q.url)
        board = _board(host)
        if board and board[0].lower() not in saved and board[0] not in new:
            new[board[0]] = {"name": board[0], "host": board[1], "queueId": q.id}
        route = q.routeTo.strip()
        if host is None:
            unrouted.append({"id": q.id, "reason": "not a web link: edit it on the panel"})
        elif not route or route.lower() == COMPANY_SITE_LANE.lower():
            lanes.setdefault(COMPANY_SITE_LANE, []).append(q.id)
        else:
            # The lane may write the platform as named on the panel, as a host ("naukri.com") or loosely
            # ("LinkedIn Jobs"): try the name, then the board it names, then the board the link itself is on.
            named_b = _board_of_name(route)
            named = next(((n, b) for b, n in JOB_BOARDS.items() if n.lower() == named_b), None)
            names = [route.lower()] + [x[0].lower() for x in (named, board) if x]
            name = next((n for n in names if n in saved), None)
            if name in live:
                lanes.setdefault(live[name], []).append(q.id)
            elif name in on:
                unrouted.append({"id": q.id, "reason": f"{on[name]} is signed out: sign in on the panel and the next run takes it"})
            elif name:
                unrouted.append({"id": q.id, "reason": f"{saved[name]} is turned off on the panel: turn it on and sign in, and the next run takes it"})
            elif (named or board) and (named or board)[0] in new:
                unrouted.append({"id": q.id, "reason": f"{(named or board)[0]} is not a saved platform yet: it was added to your platforms; sign in there and the next run takes it"})
            else:
                unrouted.append({"id": q.id, "reason": f"{route} is not a saved platform: add it on the panel and sign in, and the next run takes it"})
    return lanes, unrouted, list(new.values())


class RunRecord(Strict):
    """One panel runs doc; other fields of the doc are ignored."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    startedAt: datetime
    finishedAt: datetime | None = None
    status: str = "running"
    trigger: str | None = Field(None, description="scheduled, manual or catch_up")
    stopReason: Any = Field(None, description="why the run checker closed the run as aborted; used only when it is text")
    note: Any = Field(None, description="the run's own note; recovery leaves a text note as it is")
    check: Any = Field(None, description="the run check written on the doc; a run its own check closed as aborted is made up")


# activeHours on schedule/main is free text or a pair; these forms match the panel's savedWindow.
_NO_LIMIT = re.compile(r"any|any ?time|all day|always|24 ?h(ours)?|none")
_HOUR = r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?"
_WINDOW = re.compile(rf"(?:daytime(?:\s+only)?\s*)?\(?\s*({_HOUR})\s*(?:-|\u2013|\u2014|to)\s*({_HOUR})\s*\)?")


def _hour(v: Any, up: bool = False) -> int | None:
    """An hour from 9, "09:00" or "9 PM"; `up` rounds a start with minutes to the next hour."""
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*", str(v), re.IGNORECASE)
    if not m:
        return None
    h = int(m[1])
    if m[3]:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if m[3].lower() == "pm" else 0)
    if up and m[2] and int(m[2]):
        h += 1
    return h if h <= 24 else None


def _active_window(v: Any) -> tuple[int, int] | None:
    """The allowed hours as (start, end), or None for any hour. Raises when unreadable, so a typo never lifts the limit."""
    if v is None or v is False or v in ("", [], (), {}):
        return None
    pair = None
    if isinstance(v, (list, tuple)) and len(v) == 2:
        pair = v
    elif isinstance(v, dict):
        pair = (v.get("start"), v.get("end"))
    elif isinstance(v, str):
        text = v.strip().lower()
        m = _WINDOW.fullmatch(text)
        if m:
            # "9-5" does not say whether 5 is in the morning or the evening.
            bare = not re.search(r":|am|pm", m[1] + m[2])
            if not (bare and int(m[1]) > int(m[2])):
                pair = (m[1], m[2])
        elif text.startswith("daytime") and not re.search(r"\d", re.sub(r"\(?\s*0?9:00\s*(?:-|\u2013|\u2014|to)\s*21:00\s*\)?", "", text)):
            return (9, 21)  # setup-schedule's "daytime only (09:00 to 21:00 ...)"
        elif _NO_LIMIT.fullmatch(text):
            return None
    if pair is not None:
        lo, hi = _hour(pair[0], up=True), _hour(pair[1])
        if lo is not None and hi is not None:
            if hi == 0 and lo > 0:
                hi = 24
            if lo == 0 and hi >= 23:
                return None
            if lo <= 23:
                return (lo, hi)
    raise ValueError(f"active_hours {v!r} is not a readable window; use [start, end] or \"any\"")


class CatchUpInput(Strict):
    now: datetime
    interval_hours: float = Field(..., gt=0, le=168, description="schedule interval; 24 for once a day")
    runs: list[RunRecord] = Field(default_factory=list, description="recent runs docs, any order")
    next_run_at: datetime | None = Field(None, description="next scheduled start, if known")
    budget_minutes: int = Field(0, ge=0, le=720, description="profile runBudgetMinutes; 0 means no limit")
    enabled: bool = True
    active_hours: tuple[int, int] | None = Field(None, description="local start and end hour when runs may happen, e.g. (9, 21)")
    local_hour: int | None = Field(None, ge=0, le=23, description="the user's local hour now, needed with active_hours")

    @field_validator("active_hours", mode="before")
    @classmethod
    def _saved_hours(cls, v: Any) -> tuple[int, int] | None:
        return _active_window(v)

    @field_validator("next_run_at", mode="before")
    @classmethod
    def _blank_next_run(cls, v: Any) -> Any:
        return None if v == "" else v  # the panel saves "" when the task has no next run

    @field_validator("budget_minutes", mode="before")
    @classmethod
    def _blank_budget(cls, v: Any) -> Any:
        return 0 if v is None or v == "" else v


class CatchUp(Strict):
    catch_up: bool
    aborted: list[str] = Field(default_factory=list, description="runs still marked running that cannot be alive; mark them aborted")
    missed: bool = False
    reasons: list[str] = Field(default_factory=list)


def _utc(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def catch_up(i: CatchUpInput) -> CatchUp:
    """Decide whether a missed or stopped scheduled run should be made up now."""
    now = _utc(i.now)
    if not i.enabled:
        return CatchUp(catch_up=False, reasons=["schedule is off"])
    limit = timedelta(minutes=max(i.budget_minutes, 180) + 30)
    runs = sorted(i.runs, key=lambda r: _utc(r.startedAt))
    aborted = [r.id for r in runs if r.status == "running" and r.finishedAt is None and now - _utc(r.startedAt) > limit]
    live = [r for r in runs if r.status == "running" and r.finishedAt is None and r.id not in aborted]
    reasons: list[str] = []
    if aborted:
        reasons.append(f"{len(aborted)} run(s) stopped before finishing (usage limit, app closed or computer asleep)")
    # A run its own last check closed as aborted is dead too; make it up unless a newer run has started since.
    closed = bool(runs) and runs[-1].status == "aborted" and runs[-1].finishedAt is None and closed_by_check(runs[-1].check)
    if closed:
        reasons.append("the last run stopped before finishing and its check closed it")
    if live:
        return CatchUp(catch_up=False, aborted=aborted, reasons=reasons + ["a run is in progress"])
    # needs_attention is a run that finished but whose check failed, so it counts as finished here.
    done = [r for r in runs if r.status in ("done", "needs_attention")]
    last = _utc(done[-1].startedAt) if done else None
    missed = last is None or now - last > timedelta(hours=i.interval_hours * 1.5)
    if missed:
        reasons.append("no finished run in the last " + (f"{i.interval_hours * 1.5:g} hours" if last else "records"))
    if not (aborted or closed or missed):
        return CatchUp(catch_up=False, reasons=["last scheduled run finished on time"])
    # A time already past is a stale copy, not a run about to start.
    if i.next_run_at and timedelta(0) <= _utc(i.next_run_at) - now <= timedelta(minutes=30):
        return CatchUp(catch_up=False, aborted=aborted, missed=missed, reasons=reasons + ["the next scheduled run starts within 30 minutes"])
    if i.active_hours and i.local_hour is not None:
        lo, hi = i.active_hours
        inside = lo <= i.local_hour < hi if lo <= hi else (i.local_hour >= lo or i.local_hour < hi)  # (21, 2) runs past midnight
        if not inside:
            return CatchUp(catch_up=False, aborted=aborted, missed=missed, reasons=reasons + ["outside the hours the user allowed"])
    return CatchUp(catch_up=True, aborted=aborted, missed=missed, reasons=reasons)


PRE_SUBMIT = {Stage.DISCOVER, Stage.TRIAGE, Stage.PREPARE, Stage.TAILOR, Stage.APPLY}


class BudgetInput(Strict):
    now: datetime
    run_started_at: datetime | None = Field(None, description="the runs doc startedAt")
    run_minutes: int = Field(0, ge=0, le=720, description="minutes this lane may apply in: the plan's apply_minutes, or profile runBudgetMinutes; 0 means no limit")
    reserve_minutes: int = Field(5, ge=0, le=60, description="kept at the end of the run for recording and the report")
    typical_job_minutes: float | None = Field(None, ge=0, le=240, description="insights minutes_per_application for this site, if known")
    job_started_at: datetime | None = Field(None, description="when work on the current job began; null between jobs")
    job_minutes: int = Field(15, ge=0, le=120, description="profile applyMinutesPerJob; 0 means no limit")
    actions: int = Field(0, ge=0, description="browser actions taken on the current job so far")
    max_actions: int = Field(150, ge=0, le=2000, description="profile applyActionsPerJob; 0 means no limit")
    stage: Stage | None = Field(None, description="the current ticket's stage")
    submitted: bool = Field(False, description="the application form was already submitted")


class BudgetDecision(Strict):
    start_next_job: bool
    stop_job: bool
    run_minutes_left: float | None = None
    job_minutes_left: float | None = None
    reasons: list[str] = Field(default_factory=list)


def budget(i: BudgetInput) -> BudgetDecision:
    """Time and action caps: whether to start another job, and whether to give up on the current one.

    A job is never stopped once its form was submitted, or once it reached verify or record: those
    finish so an application is never left half recorded or submitted twice on a retry."""
    now = _utc(i.now)
    reasons: list[str] = []
    run_left = None
    if i.run_minutes and i.run_started_at:
        run_left = round(i.run_minutes - (now - _utc(i.run_started_at)).total_seconds() / 60, 1)
    job_left = None
    if i.job_minutes and i.job_started_at:
        job_left = round(i.job_minutes - (now - _utc(i.job_started_at)).total_seconds() / 60, 1)

    need = max(i.typical_job_minutes or 0, 3) + i.reserve_minutes
    start = run_left is None or run_left >= need
    if not start:
        reasons.append(f"{max(run_left, 0):g} minutes left in this run, a job here takes about {need - i.reserve_minutes:g} plus {i.reserve_minutes} to record")

    stop = False
    locked = i.submitted or (i.stage is not None and i.stage not in PRE_SUBMIT)
    if i.job_started_at is not None and not locked:
        if job_left is not None and job_left <= 0:
            stop = True
            reasons.append(f"this job used its {i.job_minutes} minutes" + (f" at the {i.stage.value} stage" if i.stage else ""))
        if i.max_actions and i.actions >= i.max_actions:
            stop = True
            reasons.append(f"this job used its {i.max_actions} browser actions")
        if run_left is not None and run_left <= i.reserve_minutes:
            stop = True
            reasons.append("the run's time is up; stopping before the submit")
    elif locked and i.job_started_at is not None and ((job_left is not None and job_left <= 0) or (run_left is not None and run_left <= 0)):
        reasons.append("over time, but the form was already submitted: finish verifying and recording")
    return BudgetDecision(start_next_job=start and not stop, stop_job=stop, run_minutes_left=run_left, job_minutes_left=job_left, reasons=reasons)


POST_SUBMIT = {Stage.VERIFY, Stage.RECORD, Stage.DONE}


class LaneJob(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    key: str = Field("", description="company|role or the claim key")
    queueId: str | None = None
    stage: Stage = Stage.DISCOVER


class LaneRecord(Strict):
    """One panel lanes/{runId}_{laneId} doc, written by the lane as it works."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    runId: str
    laneId: str
    platform: str = ""
    status: str = "running"
    startedAt: datetime
    heartbeatAt: datetime | None = None
    restarts: int = Field(0, ge=0, description="how many times this lane was already started again")
    currentJob: LaneJob | None = None


class ClaimRecord(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    runId: str
    laneId: str


class QueueRecord(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    status: str
    startedAt: datetime | None = None
    laneId: str | None = None
    retries: int = Field(0, ge=0)
    applicationId: str | None = None
    routeTo: str | None = None


class AppRecord(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    runId: str | None = None
    status: str = ""
    platform: str = ""


class RecoverInput(Strict):
    now: datetime
    current_run_id: str | None = Field(None, description="this run's id: every other run with no finish time stopped before its report")
    applications: list[AppRecord] = Field(default_factory=list, description="applications with runId, status and platform, to total a stopped run")
    stale_minutes: int = Field(20, ge=5, le=240, description="a lane with no heartbeat for this long has stopped")
    max_retries: int = Field(3, ge=1, le=10)
    runs: list[RunRecord] = Field(default_factory=list)
    lanes: list[LaneRecord] = Field(default_factory=list)
    claims: list[ClaimRecord] = Field(default_factory=list)
    queue: list[QueueRecord] = Field(default_factory=list)
    applied_ids: list[str] = Field(default_factory=list, description="application ids whose status is applied")


class Recovery(Strict):
    crashed_lanes: list[str] = Field(default_factory=list, description="set these lanes docs to status crashed")
    release_claims: list[str] = Field(default_factory=list, description="delete these claims docs: the job never reached submit")
    keep_claims: list[str] = Field(default_factory=list, description="the lane stopped after a submit: verify on the platform before anyone retries")
    queue_updates: list[dict] = Field(default_factory=list, description="merge these into queue docs")
    verify: list[dict] = Field(default_factory=list, description="jobs to check on the platform: submitted but not confirmed")
    restart: list[dict] = Field(default_factory=list, description="start one replacement lane for each")
    close_runs: list[dict] = Field(default_factory=list, description="merge into runs docs that stopped before their report: totals from what their lanes saved")
    reasons: list[str] = Field(default_factory=list)


def _claim_key(claim_id: str, run_id: str) -> str:
    return claim_id[len(run_id) + 1:] if claim_id.startswith(run_id + "_") else claim_id


def recover(i: RecoverInput) -> Recovery:
    """Free what a stopped lane left behind, so a crash never blocks a job or a queue item for good."""
    now = _utc(i.now)
    stale = timedelta(minutes=i.stale_minutes)
    running_runs = {r.id for r in i.runs if r.status == "running" and r.finishedAt is None}
    out = Recovery()
    crashed: dict[tuple[str, str], LaneRecord] = {}
    live_lanes: set[str] = set()
    for lane in i.lanes:
        if lane.status != "running":
            continue
        last = _utc(lane.heartbeatAt or lane.startedAt)
        if now - last > stale or lane.runId not in running_runs:
            crashed[(lane.runId, lane.laneId)] = lane
            out.crashed_lanes.append(lane.id)
        else:
            live_lanes.add(lane.laneId)
    post_submit_queue: set[str] = set()
    for lane in crashed.values():
        job = lane.currentJob
        if job and job.stage in POST_SUBMIT:
            out.verify.append({"lane": lane.id, "platform": lane.platform, "key": job.key, "queueId": job.queueId})
            if job.queueId:
                post_submit_queue.add(job.queueId)
        if lane.runId in running_runs and lane.restarts < 1:
            out.restart.append({"platform": lane.platform, "runId": lane.runId, "laneId": lane.laneId, "restarts": lane.restarts + 1})
    for c in i.claims:
        lane = crashed.get((c.runId, c.laneId))
        if not lane:
            continue
        job = lane.currentJob
        key = _claim_key(c.id, c.runId)
        if job and job.stage in POST_SUBMIT and key == job.key:
            out.keep_claims.append(c.id)
        else:
            out.release_claims.append(c.id)
    applied = set(i.applied_ids)
    for q in i.queue:
        if q.status != "in_progress":
            continue
        if q.laneId and q.laneId in live_lanes:
            continue
        if not q.laneId and q.startedAt and now - _utc(q.startedAt) <= stale:
            continue
        if q.applicationId and q.applicationId in applied:
            out.queue_updates.append({"id": q.id, "status": "applied", "result": "applied; the lane stopped before it updated the queue"})
        elif q.id in post_submit_queue:
            # routeTo cleared: only the verifier decides whether this link is tried again, so it is never applied twice.
            out.queue_updates.append({"id": q.id, "status": "blocked", "routeTo": "", "result": "submitted but not confirmed before the lane stopped; check the platform before trying again"})
        elif q.retries + 1 >= i.max_retries:
            out.queue_updates.append({"id": q.id, "status": "failed", "retries": q.retries + 1, "result": f"the run stopped on this link {q.retries + 1} times"})
        else:
            # Not pending: only the user writes that. Blocked with routeTo is taken again by the next plan.
            out.queue_updates.append({"id": q.id, "status": "blocked", "routeTo": q.routeTo or COMPANY_SITE_LANE, "retries": q.retries + 1,
                                      "result": "the run stopped before finishing; it will be tried again"})
    if i.current_run_id:
        for r in i.runs:
            if r.id == i.current_run_id or r.finishedAt is not None or r.status not in ("running", "aborted"):
                continue
            mine = [a for a in i.applications if a.runId == r.id]
            if not mine and r.status == "aborted":
                continue
            per: dict[str, dict] = {}
            tot = {"applied": 0, "blocked": 0, "failed": 0, "skipped": 0, "toSubmit": 0}
            for a in mine:
                k = "toSubmit" if a.status == "to_submit" else a.status
                if k in tot:
                    tot[k] += 1
                    lane = per.setdefault(a.platform or "unknown", {"platform": a.platform or "unknown", "applied": 0, "blocked": 0, "failed": 0, "skipped": 0, "toSubmit": 0})
                    lane[k] += 1
            item = {"id": r.id, "status": "aborted", "finishedAt": now.isoformat(), "closedByRecover": True, **tot, "lanes": list(per.values())}
            # Keep a note the run already has (the run checker keeps it and saves its own reason as stopReason).
            if not (isinstance(r.note, str) and r.note.strip()):
                reason = r.stopReason.strip().rstrip(".") if isinstance(r.stopReason, str) else ""
                item["note"] = (f"{reason}; " if reason else "stopped before its report; ") + "totals come from the applications its lanes saved"
            out.close_runs.append(item)
    if out.close_runs:
        out.reasons.append(f"{len(out.close_runs)} earlier run(s) stopped before their report; totals rebuilt from saved applications")
    if out.crashed_lanes:
        out.reasons.append(f"{len(out.crashed_lanes)} lane(s) stopped without finishing")
    if out.release_claims:
        out.reasons.append(f"{len(out.release_claims)} claim(s) freed for jobs that never reached submit")
    if out.verify:
        out.reasons.append(f"{len(out.verify)} job(s) were submitted but not confirmed: check them before any retry")
    if out.queue_updates:
        out.reasons.append(f"{len(out.queue_updates)} queue link(s) left in progress were reset")
    if not out.reasons:
        out.reasons.append("nothing to recover")
    return out


class HandoverJob(Strict):
    url: str
    company: str = ""
    role: str = ""
    fromPlatform: str = ""
    reason: Literal["external_apply", "upload"] = "external_apply"
    applicationId: str = ""


class QueueRef(Strict):
    id: str
    url: str
    status: str = "pending"
    routeTo: str | None = None


class HandoverInput(Strict):
    now: datetime
    jobs: list[HandoverJob]
    queue: list[QueueRef] = Field(default_factory=list)
    applied_keys: list[str] = Field(default_factory=list, description="company|role keys already applied anywhere")
    quick_apply_only: bool = False
    chrome_connected: bool = Field(False, description="Claude in Chrome answers in this run")


class Handover(Strict):
    queue_writes: list[dict] = Field(default_factory=list)
    skipped: list[dict] = Field(default_factory=list)
    extra_company_lane: bool = False
    reasons: list[str] = Field(default_factory=list)


def _norm_url(u: str) -> str:
    u = u.strip()
    u = re.sub(r"[?#].*$", "", u) if not re.search(r"[?&](gh_jid|jobId|job_id|jid|id)=", u) else re.sub(r"#.*$", "", u)
    return u.rstrip("/").lower()


def _key(company: str, role: str) -> str:
    return (re.sub(r"\s+", " ", company.strip().lower()) + "|" + re.sub(r"\s+", " ", role.strip().lower())).strip("|")


def handover(i: HandoverInput) -> Handover:
    """Jobs a board lane could not finish on its own site go to the Company site lane in the same run, once each.

    `external_apply`: the board sent the apply to the employer's site. `upload`: the form needs a file the lane's
    browser cannot upload; the Company site lane uploads it from the user's Chrome when it is connected."""
    out = Handover()
    seen = {_norm_url(q.url) for q in i.queue if q.status in ("pending", "in_progress", "applied") or (q.status == "blocked" and (q.routeTo or "").strip())}
    applied = {k.lower() for k in i.applied_keys}
    for j in i.jobs:
        if not j.url.startswith("https://"):
            out.skipped.append({"url": j.url, "why": "not an https link"})
            continue
        if i.quick_apply_only:
            out.skipped.append({"url": j.url, "why": "quick apply only is on: saved for you to apply"})
            continue
        if j.company and j.role and _key(j.company, j.role) in applied:
            out.skipped.append({"url": j.url, "why": "already applied"})
            continue
        n = _norm_url(j.url)
        if n in seen:
            out.skipped.append({"url": j.url, "why": "already queued"})
            continue
        if j.reason == "upload" and not i.chrome_connected:
            out.skipped.append({"url": j.url, "why": "needs a file upload and Chrome is not connected: saved for you to apply"})
            continue
        seen.add(n)
        qid = "h_" + re.sub(r"[^a-z0-9]+", "-", n.split("//", 1)[-1])[:80].strip("-")
        out.queue_writes.append({"id": qid, "doc": {
            # Only the user writes pending (the guard refuses it): blocked with routeTo is what the Company site lane takes.
            "url": j.url, "status": "blocked", "routeTo": COMPANY_SITE_LANE, "addedAt": i.now.isoformat(), "origin": "board_handover",
            "fromPlatform": j.fromPlatform, "handoverReason": j.reason, "company": j.company, "title": j.role,
            "note": ("from " + (j.fromPlatform or "a job board") + (": apply on the company site" if j.reason == "external_apply" else ": needs a resume upload")),
            **({"browser": "chrome"} if j.reason == "upload" else {}),
            **({"applicationId": j.applicationId} if j.applicationId else {})}})
    out.extra_company_lane = bool(out.queue_writes)
    out.reasons.append(f"{len(out.queue_writes)} job(s) handed to the Company site lane, {len(out.skipped)} not")
    return out


class StaleApp(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    status: str
    date: str | None = None
    updatedAt: datetime | None = None
    blockedAt: datetime | None = None
    waitingOn: list[str] = Field(default_factory=list)
    postingClosed: bool = False
    link: str = ""
    blockedUrl: str = ""
    jobUrl: str = ""


class ExpireInput(Strict):
    now: datetime
    applications: list[StaleApp]
    blocked_days: int = Field(7, ge=1, le=90, description="a blocked or failed job with no change for this long is put away")
    waiting_days: int = Field(14, ge=1, le=90, description="a job waiting on the user's answer, or filled for them to submit, is kept this long")


class Expiry(Strict):
    updates: list[dict] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


def expire(i: ExpireInput) -> Expiry:
    """Put away old blocked rows so the panel shows what can still be acted on. The link is always kept."""
    now = _utc(i.now)
    out = Expiry()
    for a in i.applications:
        if a.status not in ("blocked", "failed", "to_submit"):
            continue
        link = a.link or a.blockedUrl or a.jobUrl
        if a.postingClosed:
            out.updates.append({"id": a.id, "status": "expired", "expiredAt": now.isoformat(), "expiredWhy": "the posting closed", **({"link": link} if link else {})})
            continue
        seen = a.blockedAt or a.updatedAt
        if seen is None and a.date:
            try:
                seen = datetime.fromisoformat(a.date[:10]).replace(tzinfo=timezone.utc)
            except ValueError:
                seen = None
        if seen is None:
            continue
        limit = i.waiting_days if (a.waitingOn or a.status == "to_submit") else i.blocked_days
        age = (now - _utc(seen)).days
        if age >= limit:
            why = (f"filled for you {age} days ago and not submitted" if a.status == "to_submit"
                   else f"waited {age} days on your answer" if a.waitingOn else f"blocked for {age} days with no change")
            out.updates.append({"id": a.id, "status": "expired", "expiredAt": now.isoformat(), "expiredWhy": why, **({"link": link} if link else {})})
    out.reasons.append(f"{len(out.updates)} old row(s) put away")
    return out


class Claim(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    company: str = ""
    role: str = ""
    url: str = ""
    listingId: str = ""
    submittedAt: datetime | None = None


class HistoryItem(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    company: str = ""
    role: str = ""
    url: str = ""
    listingId: str = ""


class ConfirmInput(Strict):
    now: datetime
    platform: str = Field(min_length=1)
    claims: list[Claim] = Field(description="applications this run says it submitted on the platform")
    history: list[HistoryItem] = Field(description="what the platform's own applied list shows, read after the applies")
    undo_minutes: int = Field(0, ge=0, le=60, description="the platform's undo window (Wellfound 5): confirm only after it")


class Confirmation(Strict):
    updates: list[dict] = Field(default_factory=list)
    wait: list[str] = Field(default_factory=list, description="still inside the undo window: read the list again later")
    reasons: list[str] = Field(default_factory=list)


_CO_TAIL = re.compile(r"\b(private|pvt|limited|ltd|inc|llc|llp|corp(?:oration)?|co|company|india|technologies|technology|solutions)\b\.?", re.I)


def _co_key(company: str, role: str) -> str:
    c = re.sub(r"[^a-z0-9 ]+", " ", _CO_TAIL.sub(" ", company.lower()))
    r = re.sub(r"[^a-z0-9 ]+", " ", role.lower())
    return " ".join(c.split()) + "|" + " ".join(r.split())


def confirm(i: ConfirmInput) -> Confirmation:
    """An application counts only when the platform's own applied list shows it.

    A success message, a JSON 200 or a changed button is not proof: Naukri "web jobs" answer 200 without applying and
    Wellfound applies can still be undone for 5 minutes. Matching is by listing id, then link, then company and role."""
    now = _utc(i.now)
    ids = {h.listingId for h in i.history if h.listingId}
    urls = {_norm_url(h.url) for h in i.history if h.url}
    keys = {_co_key(h.company, h.role) for h in i.history if h.company and h.role}
    out = Confirmation()
    for c in i.claims:
        if i.undo_minutes and c.submittedAt and (now - _utc(c.submittedAt)).total_seconds() < i.undo_minutes * 60:
            out.wait.append(c.id)
            continue
        seen = ((c.listingId and c.listingId in ids) or (c.url and _norm_url(c.url) in urls)
                or (c.company and c.role and _co_key(c.company, c.role) in keys))
        if seen:
            out.updates.append({"id": c.id, "status": "applied", "confirmedAt": now.isoformat(),
                                "confirmation": f"shown in {i.platform}'s applied list"})
        else:
            out.updates.append({"id": c.id, "status": "blocked", "blockedKind": "unconfirmed",
                                "reason": "submitted, but the platform shows no proof yet",
                                "nextStep": f"the next run checks {i.platform}'s applied list again"})
    ok = sum(1 for u in out.updates if u["status"] == "applied")
    out.reasons.append(f"{ok} confirmed, {len(out.updates) - ok} not shown yet, {len(out.wait)} inside the undo window")
    return out


class Sighting(Strict):
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    platform: str
    url: str
    signed_in: bool = False
    checks_today: int = Field(0, ge=0, description="human checks this platform showed today")


class RouteInput(Strict):
    site: str = Field(min_length=1, description="where the human check appeared")
    sightings: list[Sighting] = Field(default_factory=list, description="the same job (company and role) seen elsewhere")
    apply_email: str = ""
    apply_email_verified: bool = Field(False, description="link-validator says the address is the employer's own")
    referral_contacts: int = Field(0, ge=0, description="saved contacts at the company")
    referral_mode: Literal["contacts", "off"] = "contacts"


class Routes(Strict):
    routes: list[dict] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


def routes(i: RouteInput) -> Routes:
    """Other ways to the same job when a site shows a human check, best first, before parking it for the user.

    A signed-in platform that showed no check today comes first, then the employer's own apply address (a drafted mail
    the user approves), then a referral ask, and last parking the job on the Your turn list."""
    out = Routes()
    here = i.site.strip().lower()
    for s in sorted(i.sightings, key=lambda s: (not s.signed_in, s.checks_today)):
        if s.platform.strip().lower() == here or not s.url.startswith("https://"):
            continue
        if s.signed_in and s.checks_today == 0:
            out.routes.append({"kind": "platform", "platform": s.platform, "url": s.url})
    if i.apply_email and i.apply_email_verified and re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", i.apply_email, re.I):
        out.routes.append({"kind": "email", "to": i.apply_email, "note": "draft the application mail with the resume; it goes out only after the user approves it"})
    if i.referral_mode == "contacts" and i.referral_contacts:
        out.routes.append({"kind": "referral", "note": f"ask saved contacts ({i.referral_contacts}) through the referrals flow"})
    out.routes.append({"kind": "park", "note": "keep the tab and answers, list it on Your turn, finish it on the next run"})
    out.reasons.append(f"{len(out.routes) - 1} other route(s) before parking")
    return out



class Invite(Strict):
    """One card from the platform's list of invites still waiting on the user. The lane reads only that list, so
    there is no state to classify here: a card that shows applied, declined, closed or expired is left out by the lane."""
    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True, populate_by_name=True)

    company: str = ""
    role: str = Field("", validation_alias=AliasChoices("role", "title"))
    url: str = Field("", validation_alias=AliasChoices("url", "link"))
    applyMode: str = Field("", validation_alias=AliasChoices("applyMode", "apply_mode"),
                           description="how the card applies, in the card's words (one click, quick, easy, external); blank when it does not show")

    @model_validator(mode="before")
    @classmethod
    def _first_filled(cls, d):
        """A card may carry both spellings of a key; an empty one never hides the other."""
        if isinstance(d, dict):
            d = dict(d)
            for name, alt in (("role", "title"), ("url", "link"), ("applyMode", "apply_mode")):
                if d.get(name) in (None, "") and d.get(alt) not in (None, ""):
                    d[name] = d.pop(alt)
        return d

    @field_validator("company", "role", "url", "applyMode", mode="before")
    @classmethod
    def _text(cls, v):
        if isinstance(v, (dict, list)):
            raise ValueError("not text")
        return "" if v is None else str(v)


class InviteInput(Strict):
    platform: str = Field(min_length=1)
    platform_hosts: list = Field(min_length=1, description="the platform's own hosts (from its searchUrl, loginUrl and invitesUrl), e.g. cutshort.io")
    invites: list = Field(default_factory=list, description="one object per pending invite card, in the page's order; one bad card never stops the rest")
    applied_keys: list = Field(default_factory=list, description="company|role keys already applied anywhere")
    enabled: bool = Field(True, description="profile applyToInvites is not false")

    @field_validator("invites", "applied_keys", mode="before")
    @classmethod
    def _none_is_empty(cls, v):
        return [] if v is None else v

    @field_validator("enabled", mode="before")
    @classmethod
    def _unset_is_on(cls, v):
        return True if v is None else v

    @field_validator("platform_hosts")
    @classmethod
    def _hosts(cls, v: list) -> list[str]:
        """The host of each entry, which may be a bare host or a URL template such as a searchUrl. Only the hosts
        given count as the board: a host still holding a template ({location}) is skipped and no parent domain is
        guessed, so an invite on any other host goes through the link check as off the board."""
        hosts: list[str] = []
        for h in v:
            if not isinstance(h, str) or not h.strip():
                continue
            netloc = re.split(r"[/?#]", re.sub(r"^[a-z]+://", "", h.strip(), flags=re.I), maxsplit=1)[0]
            host = "" if "{" in netloc or "}" in netloc else _host("https://" + netloc)
            if "." in host:
                hosts.append(host)
        if not hosts:
            raise ValueError("no usable platform host")
        return list(dict.fromkeys(hosts))


class InviteJobs(Strict):
    jobs: list[dict] = Field(default_factory=list)
    skipped: list[dict] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


_APPLY_MODES = {"one click": "one_click", "one click apply": "one_click", "1 click": "one_click", "1 click apply": "one_click",
                "quick": "quick", "quick apply": "quick", "easy": "easy", "easy apply": "easy", "external": "external",
                "apply on company site": "external", "manual": "manual"}
# A bare Apply or I'm interested says nothing about where the apply happens, so it maps to no mode: the lane passes
# `quick` itself only on a platform whose invite buttons apply on the platform (Cutshort), as run-platforms says.


def _host(url: str) -> str:
    """The host the browser would open, or "" when the link is not a plain https link (user info, backslashes)."""
    from urllib.parse import urlsplit
    try:
        parts = urlsplit(url.strip())
        host = parts.hostname or ""
    except ValueError:
        return ""
    if parts.scheme.lower() != "https" or "@" in parts.netloc or "\\" in url:
        return ""
    return host.lower().removeprefix("www.")


def _apply_mode(words: str, off: bool) -> str | None:
    if off:
        return "external"
    w = re.sub(r"[^a-z0-9' ]+", " ", words.lower().replace("\u2019", "'").replace("_", " ").replace("-", " "))
    w = re.sub(r"\s+", " ", w).strip()
    if w in _APPLY_MODES:
        return _APPLY_MODES[w]
    if re.search(r"\b(company('s)? (site|website|page)|apply externally|external)\b", w):
        return "external"
    return None


def invites(i: InviteInput) -> InviteJobs:
    """Jobs a company invited the user to on a platform (Cutshort "invited by companies" and the like) become this
    run's first candidates, in the page's order. They still go through dedupe, the fit gate and the answer gate like
    any found job: an invite is a reason to look first, not a reason to apply. Nothing is declined for the user.
    Copies are matched by company and role alone, the same key the rest of the run uses for "already applied"."""
    out = InviteJobs()
    if not i.enabled:
        out.reasons.append("company invites are off in the profile")
        return out
    applied = {_key(*(k.split("|", 1) + [""])[:2]) for k in i.applied_keys if isinstance(k, str)}
    seen: set[str] = set()
    for raw in i.invites:
        try:
            v = Invite.model_validate(raw)
        except Exception:  # noqa: BLE001 - one unreadable card is skipped, the rest go on
            out.skipped.append({"url": str(raw.get("url") or raw.get("link") or "") if isinstance(raw, dict) else "", "company": "", "role": "",
                                "why": "the invite card could not be read; check it on the site"})
            continue
        key = _key(v.company, v.role)
        why = ""
        host = _host(v.url)
        if not v.url.lower().startswith("https://"):
            why = "not an https link"
        elif not host:
            why = "the invite link could not be read safely"
        elif not v.company or not v.role:
            why = "the invite card shows no company or role"
        elif key in applied:
            why = "already applied"
        elif key in seen:
            why = "listed twice"
        if why:
            out.skipped.append({"url": v.url, "company": v.company, "role": v.role, "why": why})
            continue
        seen.add(key)
        off = not any(host == h or host.endswith("." + h) for h in i.platform_hosts)
        mode = _apply_mode(v.applyMode, off)
        # a card that says the apply leaves the board but links the board's own page: the lane follows the button and
        # validates the real employer link before any hand-over, so no apply_url is set from the card
        out.jobs.append({"company": v.company, "role": v.role, "link": v.url, "source": "invite", "origin": "invite",
                         "platform": i.platform, "leaves_platform": off or mode == "external", "apply_mode": mode,
                         **({"apply_url": v.url} if off else {})})
    out.reasons.append(f"{len(out.jobs)} open invite(s) on {i.platform} to triage first, {len(out.skipped)} skipped")
    return out
