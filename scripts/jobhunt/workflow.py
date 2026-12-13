"""Typed workflow for one job moving through the hunt pipeline.

A Ticket carries a job through ordered stages. `advance` only moves it forward
when the evidence for the stage being left is present, so a stage cannot be
skipped. The CLI lives in cli.py.
"""
from __future__ import annotations

import re
import unicodedata
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from .common import Strict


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
# Job boards a queue link can point at. A link to one of these is never treated as a company site:
# when the board is not a saved, enabled platform the link waits with a reason instead.
JOB_BOARDS = {
    "linkedin.com": "LinkedIn", "naukri.com": "Naukri", "indeed.com": "Indeed", "glassdoor.com": "Glassdoor",
    "glassdoor.co.in": "Glassdoor", "foundit.in": "Foundit", "monster.com": "Monster", "monsterindia.com": "Monster",
    "instahyre.com": "Instahyre", "hirist.tech": "Hirist", "hirist.com": "Hirist", "iimjobs.com": "iimjobs",
    "wellfound.com": "Wellfound", "angel.co": "Wellfound", "cutshort.io": "Cutshort", "ziprecruiter.com": "ZipRecruiter",
    "dice.com": "Dice", "shine.com": "Shine", "timesjobs.com": "TimesJobs", "apna.co": "apna", "internshala.com": "Internshala",
    "lnkd.in": "LinkedIn",
}
_HOST_CHARS = re.compile(r"^[a-z0-9.-]+$")
# Hosts many sites share (search, sign-in, ATS). A saved platform's host on this list never claims a link,
# because a link there belongs to whichever company it names, not to that platform.
SHARED_HOSTS = ("google.com", "accounts.google.com", "login.microsoftonline.com", "okta.com", "auth0.com",
                "lever.co", "greenhouse.io", "ashbyhq.com", "workable.com", "smartrecruiters.com", "myworkdayjobs.com",
                "icims.com", "jobvite.com", "bamboohr.com", "recruitee.com", "teamtailor.com")
# Hosting domains that many unrelated sites share: a platform on one of them owns only its own subdomain.
_BOARD_KEYS = {re.sub(r"[^a-z0-9]", "", v.lower()) for v in JOB_BOARDS.values()}
HOSTING_DOMAINS = ("github.io", "gitlab.io", "netlify.app", "vercel.app", "pages.dev", "web.app", "firebaseapp.com",
                   "herokuapp.com", "azurewebsites.net", "cloudfront.net", "amazonaws.com", "notion.site", "wixsite.com",
                   "wordpress.com", "blogspot.com", "webflow.io", "framer.website", "carrd.co", "squarespace.com")
_SECOND_LEVEL = {"co", "com", "org", "net", "ac", "gov", "edu", "ne", "or", "go", "ltd", "plc", "nic", "res", "gob", "mil"}


class Platform(Strict):
    name: str
    needs_browser: bool = True
    logged_in: bool = True
    hosts: list[str] = Field(default_factory=list, description="site hosts of this platform (from its searchUrl and loginUrl), so queue links route to it")
    browser: Literal["chrome", "run"] | None = Field(default=None, description="the browser the panel set for this platform, carried through unchanged")


class QueueItem(Strict):
    """One pending panel queue doc; the plan routes it to a lane by its link's host."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    url: str | None = None
    addedAt: datetime | None = None

    @field_validator("addedAt", mode="before")
    @classmethod
    def _readable_time(cls, v):
        """An unreadable addedAt sorts last instead of stopping the whole plan."""
        if v is None or isinstance(v, datetime):
            return v
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            if v < 946684800:  # before 2000: a placeholder, not a time
                return None
            try:
                return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, tz=timezone.utc)
            except (OverflowError, OSError, ValueError):
                return None
        try:
            d = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


class QueueMiss(Strict):
    id: str
    url: str
    reason: str = Field(..., description="signed_out (its platform has no lane this run), disabled (its saved platform is turned off), board_not_saved (a job board that is not a saved platform), missing_hosts (a saved platform named for the site has no search or sign-in link saved, so the plan cannot tell its site from a look-alike) or not_a_link")
    platform: str | None = None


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
    queue: list[QueueItem] = Field(default_factory=list, description="pending panel queue docs (user-added links); routed to lanes and started first")
    other_platforms: list[Platform] = Field(default_factory=list, description="saved platforms that are turned off, with their hosts, so a queue link to one waits with a reason instead of going to the Company site lane")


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
    company_site_discover: bool = Field(False, description="give the Company site lane the triaged crawler and explorer jobs; false when the lane runs only for queue links (hunt off or quick apply only)")
    queue_lanes: dict[str, list[str]] = Field(default_factory=dict, description="lane name to the queue ids it applies first, oldest first")
    queue_unrouted: list[QueueMiss] = Field(default_factory=list, description="queue links no lane can take this run; leave them pending and record why")


def _host(url: str) -> str:
    """The real host of an http(s) link, or "" when it is not one. A link with user info (user@host) is refused,
    because the part before @ can look like a trusted site while the browser opens the part after it."""
    text = (url or "").strip()
    if not re.match(r"^https?://", text, re.I):
        return ""
    try:
        parts = urlsplit(text)
        h = parts.hostname or ""
    except ValueError:
        return ""
    if "@" in parts.netloc or "\\" in parts.netloc or re.search(r"\s", parts.netloc) or not h:
        return ""
    h = h.rstrip(".")
    if not h.isascii():
        # Python's idna codec folds some letters (ß to ss) that browsers keep, so a host it changes
        # could open a different site than the one it names; refuse those.
        try:
            ace = h.encode("idna").decode("ascii")
            if ace.encode("ascii").decode("idna") != unicodedata.normalize("NFKC", h).lower():
                return ""
        except UnicodeError:
            return ""
        h = ace
    if not _HOST_CHARS.match(h):
        return ""
    return h[4:] if h.startswith("www.") else h


def _board(host: str) -> str | None:
    for h, name in JOB_BOARDS.items():
        if host == h or host.endswith("." + h):
            return name
    return None


def _name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def _shared(host: str) -> bool:
    return any(host == h or host.endswith("." + h) for h in SHARED_HOSTS)


def _registered(host: str) -> str:
    """The registered domain of a host: naukri.com for www.naukri.com, glassdoor.co.in for in.glassdoor.co.in."""
    labels = host.split(".")
    n = 3 if len(labels) >= 3 and labels[-2] in _SECOND_LEVEL and len(labels[-1]) == 2 else 2
    return ".".join(labels[-n:]) if len(labels) >= n else host


def _site_label(host: str) -> str:
    """The label a site is registered under: naukri for www.naukri.com, glassdoor for glassdoor.co.in."""
    reg = _registered(host).split(".")
    return reg[0] if len(reg) >= 2 else ""


def _own_domain(h: str) -> str:
    """What a platform host covers: its registered domain, or only itself on a shared hosting domain."""
    if any(h == d or h.endswith("." + d) for d in HOSTING_DOMAINS):
        return h
    return _registered(h)


_SIGN_IN_PATH = re.compile(r"^/(oauth2?|login|signin|sign-in|sso|authorize|auth)(/|$)", re.I)
_SIGN_IN_LABELS = {"login", "signin", "sso", "auth", "accounts", "account", "id", "oauth"}


def _sign_in_page(raw: str) -> bool:
    """A saved sign-in page (www.linkedin.com/oauth/..., login.naukri.com), not a search page."""
    text = raw if "://" in raw else "https://" + raw
    try:
        parts = urlsplit(text.strip())
    except ValueError:
        return False
    first = (parts.hostname or "").split(".")[0]
    return first in _SIGN_IN_LABELS or bool(_SIGN_IN_PATH.match(parts.path or ""))


def _own_hosts(p: Platform) -> list[str]:
    """The hosts that say where a platform's own site is: not shared search or sign-in hosts, not sign-in pages."""
    return [h for h, raw in zip(_hosts_raw(p), p.hosts) if h and not _shared(h) and not _sign_in_page(raw)]


def _hosts_raw(p: Platform) -> list[str]:
    return [_host(x if "://" in x else "https://" + x) for x in p.hosts]


def _hosts(p: Platform) -> list[str]:
    return [h for h in _hosts_raw(p) if h]


def _named_for(p: Platform, board: str) -> bool:
    """A platform named for a board: its own name, or the name with a suffix (Naukri.com, Indeed India),
    that has no hosts saved or at least one host on that board."""
    key, name = _name_key(board), _name_key(p.name)
    if name != key and not (len(key) >= 4 and name.startswith(key)):
        return False
    own = _own_hosts(p)
    return not own or any(_board(h) == board for h in own)


def _owner(host: str, platforms: list[Platform]) -> Platform | None:
    """The saved platform a link's host belongs to.

    1. A known job board belongs to the platform named for it, or else to one whose hosts are all on that
       board. A platform with only its sign-in page on the board never takes the board's links.
    2. Any other host belongs to a platform with a host on the same registered domain
       (app.turing.com covers jobs.turing.com). Shared search, sign-in and ATS hosts never count,
       and on a hosting domain such as github.io a platform owns only its own subdomain.
    A platform saved without hosts never claims a link by its name: a name cannot tell turing.com
    from turing.xyz (see _unclaimed_namesake).
    """
    board = _board(host)
    if board:
        named = [p for p in platforms if _named_for(p, board)]
        on_board = [p for p in platforms if _own_hosts(p) and all(_board(h) == board for h in _own_hosts(p))]
        return (named or on_board or [None])[0]
    for p in platforms:
        for h in _hosts(p):
            if _shared(h) or _board(h):
                continue
            own = _own_domain(h)
            if host == own or host.endswith("." + own):
                return p
    return None


def _unclaimed_namesake(host: str, platforms: list[Platform]) -> Platform | None:
    """A saved platform without hosts whose name is this site's label. Its link is left waiting rather than
    sent to the Company site lane, so the same account is never driven from two lanes at once."""
    if _shared(host):
        return None
    label = _site_label(host)
    for p in platforms:
        usable = [h for h in _hosts(p) if not _shared(h) and not _board(h)]
        if not usable and label and _name_key(p.name) == label and label not in _BOARD_KEYS:
            return p
    return None


def _route_queue(i: PlanInput, lanes: list[str]) -> tuple[dict[str, list[QueueItem]], list[QueueMiss]]:
    routed: dict[str, list[QueueItem]] = {}
    misses: list[QueueMiss] = []
    for q in i.queue:
        host = _host(q.url or "")
        if not host:
            misses.append(QueueMiss(id=q.id, url=q.url or "", reason="not_a_link"))
            continue
        board = _board(host)
        if board and not any(_named_for(p, board) for p in i.platforms) and any(_named_for(p, board) for p in i.other_platforms):
            owner = None
        else:
            owner = _owner(host, i.platforms)
        if owner is None:
            off = _owner(host, i.other_platforms) or (_unclaimed_namesake(host, i.other_platforms) if board is None else None)
            namesake = _unclaimed_namesake(host, i.platforms) if board is None else None
            if off is not None:
                misses.append(QueueMiss(id=q.id, url=q.url or "", reason="disabled", platform=off.name))
            elif board is not None:
                misses.append(QueueMiss(id=q.id, url=q.url or "", reason="board_not_saved", platform=board))
            elif namesake is not None:
                misses.append(QueueMiss(id=q.id, url=q.url or "", reason="missing_hosts", platform=namesake.name))
            else:
                routed.setdefault(COMPANY_SITE_LANE, []).append(q)
        elif owner.name in lanes:
            routed.setdefault(owner.name, []).append(q)
        else:
            misses.append(QueueMiss(id=q.id, url=q.url or "", reason="signed_out", platform=owner.name))
    far = datetime.max.replace(tzinfo=timezone.utc)
    for items in routed.values():
        items.sort(key=lambda q: _utc(q.addedAt) if q.addedAt else far)
    return routed, misses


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
    company_lane = discover = False
    if i.company_site_hunt:
        explore += [x for x in COMPANY_SITE_SOURCES if x not in explore]
        if i.quick_apply_only:
            notes.append("company-site hunt is on but quick apply only is on: jobs found on company sites are saved as leads for the user to apply, not applied")
        else:
            if not any(n.lower() == COMPANY_SITE_LANE.lower() for n in lanes):
                lanes.append(COMPANY_SITE_LANE)
            company_lane = discover = True
            notes.append("company-site hunt: every run searches the web, Google Jobs and company career pages, and the Company site lane applies on the company's own site or ATS")
    if i.quick_apply_only and "company_sites" in explore:
        explore = [x for x in explore if x != "company_sites"]
        notes.append("quick apply only: company career pages are not explored")
    routed, misses = _route_queue(i, lanes)
    if COMPANY_SITE_LANE in routed:
        cs = next((n for n in lanes if n.lower() == COMPANY_SITE_LANE.lower()), None)
        if cs is None:
            lanes.append(COMPANY_SITE_LANE)
            cs = COMPANY_SITE_LANE
            notes.append("the queue has company-site links, so a Company site lane runs for them only (no discovered jobs) even though the company-site hunt is off or quick apply only is on (user links are exempt)")
        if cs != COMPANY_SITE_LANE:
            routed[cs] = routed.pop(COMPANY_SITE_LANE)
        company_lane = True
    if routed:
        far = datetime.max.replace(tzinfo=timezone.utc)
        oldest = {k: (_utc(v[0].addedAt) if v[0].addedAt else far) for k, v in routed.items()}
        lanes = sorted((x for x in lanes if x in routed), key=lambda x: (oldest[x], lanes.index(x))) + [x for x in lanes if x not in routed]
        notes.append(f"queue first: {sum(len(v) for v in routed.values())} user link(s) routed; their lanes start in the first waves and apply them before any search")
    if misses:
        notes.append(f"{len(misses)} queue link(s) cannot run this run (platform signed out or turned off, a board that is not saved, a saved platform with no site link, or not a link): never claim them; leave them pending, merge waitReason, result and lastRunId, and report them")
    waves = [lanes[k:k + i.max_parallel] for k in range(0, len(lanes), i.max_parallel)]
    if explore:
        notes.append("exploring is on: sources are read-only until the user approves a new platform or account")
    apply_m = explore_m = 0
    if i.budget_minutes:
        explore_m = round(i.budget_minutes * i.explore_percent / 100) if explore else 0
        apply_m = i.budget_minutes - explore_m
        notes.append(f"time budget {i.budget_minutes} min: {apply_m} applying, {explore_m} exploring; stop starting new jobs when a share is used")
    return Plan(serial_browser_lane=browser, explore=explore, apply_minutes=apply_m, explore_minutes=explore_m, parallel_lane=other, skipped=skipped, notes=notes, lanes=lanes,
                max_parallel=i.max_parallel, waves=waves, company_site_lane=company_lane, company_site_discover=discover,
                queue_lanes={k: [q.id for q in v] for k, v in routed.items()}, queue_unrouted=misses)


class RunRecord(Strict):
    """One panel runs doc; other fields of the doc are ignored."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    id: str
    startedAt: datetime
    finishedAt: datetime | None = None
    status: str = "running"
    trigger: str | None = Field(None, description="scheduled, manual or catch_up")


class CatchUpInput(Strict):
    now: datetime
    interval_hours: float = Field(..., gt=0, le=168, description="schedule interval; 24 for once a day")
    runs: list[RunRecord] = Field(default_factory=list, description="recent runs docs, any order")
    next_run_at: datetime | None = Field(None, description="next scheduled start, if known")
    budget_minutes: int = Field(0, ge=0, le=720, description="profile runBudgetMinutes; 0 means no limit")
    enabled: bool = True
    active_hours: tuple[int, int] | None = Field(None, description="local start and end hour when runs may happen, e.g. (9, 21)")
    local_hour: int | None = Field(None, ge=0, le=23, description="the user's local hour now, needed with active_hours")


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
    if live:
        return CatchUp(catch_up=False, aborted=aborted, reasons=reasons + ["a run is in progress"])
    done = [r for r in runs if r.status == "done"]
    last = _utc(done[-1].startedAt) if done else None
    missed = last is None or now - last > timedelta(hours=i.interval_hours * 1.5)
    if missed:
        reasons.append("no finished run in the last " + (f"{i.interval_hours * 1.5:g} hours" if last else "records"))
    if not (aborted or missed):
        return CatchUp(catch_up=False, reasons=["last scheduled run finished on time"])
    if i.next_run_at and _utc(i.next_run_at) - now <= timedelta(minutes=30):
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
            out.queue_updates.append({"id": q.id, "status": "blocked", "result": "submitted but not confirmed before the lane stopped; check the platform before trying again"})
        elif q.retries + 1 >= i.max_retries:
            out.queue_updates.append({"id": q.id, "status": "failed", "retries": q.retries + 1, "result": f"the run stopped on this link {q.retries + 1} times"})
        else:
            out.queue_updates.append({"id": q.id, "status": "pending", "retries": q.retries + 1, "result": "the run stopped before finishing; it will be tried again"})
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
            out.close_runs.append({"id": r.id, "status": "aborted", "finishedAt": now.isoformat(), "closedByRecover": True, **tot, "lanes": list(per.values()),
                                   "note": "stopped before its report; totals come from the applications its lanes saved"})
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
    seen = {_norm_url(q.url) for q in i.queue if q.status in ("pending", "in_progress", "applied")}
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
            "url": j.url, "status": "pending", "addedAt": i.now.isoformat(), "origin": "board_handover",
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
