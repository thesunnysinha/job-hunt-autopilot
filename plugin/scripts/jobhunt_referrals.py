#!/usr/bin/env python3
"""Referrals in waves: python3 jobhunt_referrals.py route|plan < input.json

The panel database is the source of truth; the Google Sheet only mirrors it.
- `referrals/{jobId}`: one record per job that waits on a referral (job state, deadline, who referred).
- `referral_asks/{jobId}--{contactId}`: one record per person asked for that job (their state, every message
  sent to them with its time in `sent`, the current draft).
- `contacts/{id}`: people the user can ask, written only by the user.

How a job moves:
1. The first wave (up to `wave_size`, default 10) of the user's contacts at the company gets an ask drafted.
   A LinkedIn contact who is not a connection gets a connection request with a short note first.
2. Every `followup_hours` (default 24) with no referral, each person asked gets a gentle follow-up, at most
   `max_followups` (default 3), and the next wave of contacts gets an ask at the same time.
3. When someone refers the user, every pending ask and follow-up for the job is cancelled, the referrer gets
   a thank-you and everyone else asked gets a short "it's sorted, thank you" note.
4. With no referral once the first wave's follow-ups are over (`followup_hours` x (`max_followups` + 1) after
   the first ask, 4 days by default), when everyone asked has said no, or when the posting is old enough to
   close, the posting is checked and, if still open, applied to directly. People asked then get a short note.

Every message is a draft the user approves in the panel (a whole wave at once if they like). Email is sent
by gmail-handler and LinkedIn by the LinkedIn lane, each through the `referral_send` gate, within the daily
LinkedIn caps. WhatsApp, phone and other channels are sent by the user, who marks them sent.
Nobody is asked twice for the same job. Stdlib only; this script sends and writes nothing.

route  {now, settings, job: {company, role, url, listing_id, posted_at, origin}, contacts, referrals}
       -> {route: ask_referral|apply_now|already_waiting|already_done, reason, record?, asks?}
plan   {now, settings, referrals, asks, contacts, inbox, live: {url: open|closed|unclear}, outreach?}
       -> {actions: [...], counts, settings, linkedin: {connects_left, messages_left}}
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

from jobhunt_followups import SUFFIX, _address, _same_company, _when
from jobhunt_outreach import declined as _outreach_declined

TERMINAL = {"done", "closed", "skipped"}
DEFAULTS = {"mode": "contacts", "wave_size": 10, "followup_hours": 24, "max_followups": 3,
            "max_posting_age_days": 21, "connects_per_day": 15, "linkedin_messages_per_day": 30}
PANEL_KEYS = {"mode": "referralMode", "wave_size": "referralWaveSize", "followup_hours": "referralFollowUpHours",
              "max_followups": "referralMaxFollowUps", "max_posting_age_days": "referralMaxPostingAgeDays",
              "connects_per_day": "linkedinConnectsPerDay", "linkedin_messages_per_day": "linkedinMessagesPerDay"}
LIMITS = {"wave_size": (1, 25), "followup_hours": (8, 168), "max_followups": (0, 5), "max_posting_age_days": (1, 90),
          "connects_per_day": (0, 25), "linkedin_messages_per_day": (0, 50)}
REPLIED_GRACE_HOURS = 48  # someone who answered gets two more days to submit before the direct apply
MAX_DRAFTS_PER_RUN = 40
COPY_WINDOW_DAYS = 30  # a finished job seen on another site within this is the same opening
OPEN_DRAFT = {"proposed", "approved"}
OUTREACH = {"connect", "ask", "followup"}
SENDABLE = {"email", "linkedin"}
ORDER = ["close", "done", "mark_given", "cancel_draft", "apply_with_referral", "apply_direct", "mark_declined", "mark_sent",
         "mark_replied", "check_connection", "send_thanks", "send_sorted", "send_after_apply", "send_connect", "send_ask",
         "send_followup", "new_wave", "draft_thanks", "draft_sorted", "draft_after_apply", "draft_connect", "draft_ask",
         "draft_followup", "reapprove", "wait"]


def settings_of(d: dict) -> dict:
    s = dict(DEFAULTS)
    raw = d.get("settings") or {}
    for k, panel in PANEL_KEYS.items():
        v = raw.get(k, raw.get(panel))
        if v is None or v == "":
            continue
        if k == "mode":
            s[k] = "off" if str(v).lower() in ("off", "false", "0", "no") else "contacts"
            continue
        try:
            lo, hi = LIMITS[k]
            s[k] = min(hi, max(lo, int(float(v))))
        except (TypeError, ValueError):
            pass
    s["wait_hours"] = s["followup_hours"] * (s["max_followups"] + 1)
    return s


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _key(*parts) -> str:
    return re.sub(r"[^a-z0-9]+", "-", " ".join(str(p or "") for p in parts).lower()).strip("-")[:80]


def _norm(s) -> str:
    """Case, punctuation and spacing dropped; `+` and `#` kept (C++ and C# are different roles)."""
    # letters, their vowel signs and numbers of any alphabet; everything else separates words
    kept = (c if c in "+#" or unicodedata.category(c)[0] in "LMN" else " " for c in str(s or "").lower())
    return " ".join("".join(kept).split())


def _identity(company, role) -> tuple[str, str]:
    """What makes two jobs the same company and role, for matching records and for naming them."""
    return " ".join(SUFFIX.sub(" ", _norm(company)).split()), _norm(role)


def _usable(c) -> bool:
    return isinstance(c, dict) and bool(str(c.get("name", "")).strip()) and bool(c.get("channel")) and not c.get("disabled")


def contacts_at(company, contacts) -> list[dict]:
    hits = [c for c in contacts or [] if _usable(c) and _same_company(c.get("company"), company)]
    return sorted(hits, key=lambda c: (c.get("priority") is None, c.get("priority") or 0, str(c.get("name")).lower()))


def _cid(c: dict) -> str:
    return str(c.get("id") or _key(c.get("name"), c.get("company")))


def _same_listing(r: dict, job: dict) -> bool | None:
    """None when either side has no listing id, so the listings cannot be compared."""
    if job.get("listing_id") and r.get("listingId"):
        return str(job["listing_id"]).lower() == str(r["listingId"]).lower()
    return None


def _site(listing_id) -> str:
    """The platform or ATS of a `platform:id` listing id; empty when it names none."""
    site, sep, _ = str(listing_id or "").lower().partition(":")
    return site if sep else ""


def _finished_at(r: dict, now: datetime) -> datetime:
    """Records keep no finish time, so the latest past timestamp stands for it; with none it counts as now."""
    stamps = (_when(r.get(k)) for k in ("createdAt", "deadline", "handledAt", "userReplyAt"))
    return max((t for t in stamps if t and t <= now), default=now)


def _covering(records: list[dict], job: dict, now: datetime) -> tuple[str, dict] | None:
    """The route and record when an earlier record already covers this job, else None (it is a new opening).

    Its own listing, then a live record for the same company and role (copies on other sites are one opening),
    then a finished one that no listing id tells apart. Otherwise the listing id differs from every finished
    one: on the same site as the last of them it is a repost; on another site, within the window, a copy."""
    identity = _identity(job.get("company"), job.get("role"))
    same_role = [r for r in records if identity[0] and _identity(r.get("company"), r.get("role")) == identity]
    held = next((r for r in records if _same_listing(r, job)), None) \
        or next((r for r in same_role if r.get("state") not in TERMINAL), None) \
        or next((r for r in same_role if _same_listing(r, job) is None), None)
    if held:
        return ("already_done" if held.get("state") in TERMINAL else "already_waiting"), held
    if not same_role:
        return None
    last = max(same_role, key=lambda r: _finished_at(r, now))
    if _site(job.get("listing_id")) == _site(last.get("listingId")):
        return None
    recent = [r for r in same_role if now - _finished_at(r, now) <= timedelta(days=COPY_WINDOW_DAYS)]
    done = next((r for r in recent if r.get("state") != "closed"), None)
    if done:
        return "already_done", done
    return ("apply_now", recent[0]) if recent else None


def _new_record_id(records: list[dict], job: dict) -> str:
    """From company and role only, so every lane names one opening the same; numbered past earlier records.

    Ids are ASCII: symbols and other alphabets are spelled out, and a long name ends in a hash, so that two
    different jobs never share one. A number follows `_`, which no name contains."""
    name = " ".join(_identity(job.get("company"), job.get("role"))).replace("+", " plus ").replace("#", " sharp ")
    base = _key(re.sub(r"[^\x00-\x7f]", lambda m: f"{ord(m[0]):x}", name))
    if len(base) == 80:
        base = f"{base[:71]}-{hashlib.sha1(name.encode()).hexdigest()[:8]}"
    taken = {str(r.get("id")) for r in records}
    jid, n = base, 1
    while jid in taken:
        n += 1
        jid = f"{base}_{n}"
    return jid


def new_ask(job_id: str, c: dict, wave: int, now: datetime) -> dict:
    cid = _cid(c)
    li = c.get("linkedinUrl") or (c.get("address") if c.get("channel") == "linkedin" else None)
    return {"id": f"{job_id}--{cid}", "referralId": job_id, "contactId": cid, "name": c.get("name"),
            "relation": c.get("relation"), "channel": c.get("channel"), "address": c.get("address"), "linkedinUrl": li,
            "wave": wave, "state": "queued", "connection": "connected" if c.get("connected") else "unknown",
            "sent": [], "followUps": 0, "draft": "", "draftKind": None, "draftStatus": "none", "createdAt": _iso(now)}


def route(d: dict) -> dict:
    s = settings_of(d)
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    job = d.get("job") or {}
    records = [r for r in d.get("referrals") or [] if isinstance(r, dict)]
    covered = _covering(records, job, now)
    if covered:
        verdict, r = covered
        reason = {"already_done": f"referral record is {r.get('state')}",
                  "already_waiting": f"waiting on a referral ({r.get('state')})",
                  "apply_now": "a copy of a posting that closed while waiting on a referral: apply directly, ask no one again"}[verdict]
        return {"route": verdict, "reason": reason, "referral_id": r.get("id")}
    if s["mode"] == "off":
        return {"route": "apply_now", "reason": "referrals are off"}
    people = contacts_at(job.get("company"), d.get("contacts"))
    if not people:
        return {"route": "apply_now", "reason": "no saved contact at this company"}
    wait_days = s["wait_hours"] / 24
    posted = _when(job.get("posted_at"))
    if posted:
        age = (now - posted).days
        if age + wait_days > s["max_posting_age_days"]:
            return {"route": "apply_now",
                    "reason": f"posted {age} days ago: waiting {wait_days:g} more days for a referral risks the opening closing"}
    jid = _new_record_id(records, job)
    record = {"id": jid, "company": job.get("company"), "role": job.get("role"), "url": job.get("url"),
              "listingId": job.get("listing_id"), "postedAt": job.get("posted_at"), "origin": job.get("origin"),
              "state": "wanted", "createdAt": _iso(now), "waves": 1, "contactsAtCompany": len(people),
              "deadline": _iso(now + timedelta(hours=s["wait_hours"]))}
    asks = [new_ask(jid, c, 1, now) for c in people[: s["wave_size"]]]
    return {"route": "ask_referral", "record": record, "asks": asks,
            "reason": f"{len(people)} contact(s) at {job.get('company')}: asking {len(asks)} first, "
                      f"applying directly after {wait_days:g} days without a referral"}


def _sent(a: dict) -> list[dict]:
    sent = a.get("sent")
    return [e for e in sent if isinstance(e, dict) and e.get("kind")] if isinstance(sent, list) else []


def _kinds(a: dict) -> list[str]:
    return [e["kind"] for e in _sent(a)]


def _times(a: dict, kinds) -> list[datetime]:
    return [t for t in (_when(e.get("at")) for e in _sent(a) if e["kind"] in kinds) if t]


def _user_action(r: dict) -> str | None:
    ua = r.get("userAction")
    if not ua:
        return None
    said, handled = _when(r.get("userReplyAt")), _when(r.get("handledAt"))
    if handled and (not said or handled >= said):
        return None
    return str(ua)


def linkedin_left(asks: list[dict], s: dict, now: datetime) -> dict:
    since = now - timedelta(hours=24)
    connects = messages = 0
    for a in asks:
        for e in _sent(a):
            t = _when(e.get("at"))
            if (e.get("channel") or a.get("channel")) != "linkedin" or (t and t < since):
                continue  # an undated send counts as today, so the caps fail closed
            if e["kind"] == "connect":
                connects += 1
            else:
                messages += 1
    return {"connects_left": max(0, s["connects_per_day"] - connects),
            "messages_left": max(0, s["linkedin_messages_per_day"] - messages)}


def deadline(r: dict, asks: list[dict], s: dict, now: datetime) -> tuple[datetime, bool]:
    firsts = [t for a in asks for t in _times(a, ("ask",))]
    base = min(firsts) if firsts else (_when(r.get("createdAt")) or now)
    end = base + timedelta(hours=s["wait_hours"])
    if any(a.get("state") == "replied" for a in asks):
        end += timedelta(hours=REPLIED_GRACE_HOURS)
    risk = False
    posted = _when(r.get("postedAt"))
    if posted:
        cap = posted + timedelta(days=s["max_posting_age_days"])
        risk = now >= cap
        end = min(end, cap)
    return end, risk


def _reply_from(a: dict, inbox: list[dict]) -> dict | None:
    addr = _address(a.get("address")) if a.get("channel") == "email" else ""
    asked = _times(a, ("ask",))
    if not addr or not asked or a.get("state") != "asked":
        return None
    for m in inbox:
        got = _when(m.get("receivedAt"))
        if _address(m.get("from")) == addr and (got is None or got >= min(asked)):
            return m
    return None


class Planner:
    def __init__(self, s: dict, left: dict, outreach: dict[str, set[str]] | None = None):
        self.s, self.left = s, dict(left)
        o = outreach or {}
        self.outreach_connects = o.get("connects", set())  # profiles recruiter outreach already sent a request to
        self.outreach_recent = o.get("recent", set())  # profiles and addresses recruiter outreach wrote to in the last 3 days
        self.outreach_declined = o.get("declined", set())  # profiles that turned down outreach's request (checked after it went)
        self.outreach_open = o.get("open", set())  # profiles and addresses with an outreach draft being written, waiting or approved
        self.outreach_wrote = o.get("wrote", set())  # profiles and addresses outreach ever sent a message or email to
        self.actions: list[dict] = []
        self.drafts = 0

    def add(self, base: dict, action: str, reason: str, a: dict | None = None, **kw):
        row = {**base, "action": action, "reason": reason}
        if a is not None:
            row.update(ask_id=a.get("id"), contact=a.get("name"), channel=a.get("channel"))
        row.update({k: v for k, v in kw.items() if v is not None})
        self.actions.append(row)

    def draft(self, base: dict, a: dict, kind: str, reason: str) -> None:
        if a.get("draftKind") == kind and a.get("draftStatus") in OPEN_DRAFT | {"rejected"}:
            why = "you rejected this draft" if a.get("draftStatus") == "rejected" else f"the {kind} draft waits for you"
            self.add(base, "wait", why, a, kind=kind)
            return
        if self.drafts >= MAX_DRAFTS_PER_RUN:
            self.add(base, "wait", "draft limit for this run reached: drafted next run", a, kind=kind)
            return
        self.drafts += 1
        self.add(base, f"draft_{kind}", reason, a, kind=kind)

    def send(self, base: dict, a: dict) -> bool:
        """An approved draft: send it (email, or LinkedIn within the caps), or leave it to the user (other channels)."""
        kind, ch = a.get("draftKind"), a.get("channel")
        if a.get("draftStatus") != "approved" or not kind:
            return False
        if ch not in SENDABLE:
            self.add(base, "wait", f"approved: you send this {ch} message yourself, then press I sent it", a, kind=kind)
            return True
        body, draft = a.get("approvedBody"), a.get("draft")
        if not isinstance(body, str) or not body.strip() or not isinstance(draft, str) or body.strip() != draft.strip():
            # only the panel writes approvedBody, on Approve. Missing, or left over from an earlier message to this
            # person, or the draft changed after approval: nothing goes, and the user approves the current text again
            self.add(base, "reapprove", "the approved text does not match this draft: approve it again", a, kind=kind)
            return True
        to = _address(a.get("address"))
        if ch == "linkedin":
            pool = "connects_left" if kind == "connect" else "messages_left"
            if self.left[pool] <= 0:
                self.add(base, "wait", "daily LinkedIn limit reached: sends next run", a, kind=kind)
                return True
            self.left[pool] -= 1
            to = a.get("linkedinUrl")
        self.add(base, f"send_{kind}", f"you approved the {kind}", a, kind=kind, to=to, body=body)
        return True

    def cancel_outreach(self, base: dict, asks: list[dict], why: str) -> None:
        for a in asks:
            if a.get("draftStatus") in OPEN_DRAFT and a.get("draftKind") in OUTREACH:
                self.add(base, "cancel_draft", why, a, kind=a.get("draftKind"))


def _direct(p: Planner, base: dict, asks: list[dict], live: dict, reason: str, **kw) -> None:
    p.cancel_outreach(base, asks, "the job is being applied to directly")
    verdict = live.get(base.get("url") or "")
    if verdict == "closed":
        p.add(base, "close", "the posting closed while waiting on a referral", state_to="closed", live_verdict="closed")
        return
    p.add(base, "apply_direct", reason, check_first=verdict not in ("open", "unclear"), live_verdict=verdict, **kw)


def _wrap_up(p: Planner, base: dict, referrer: str | None, asks: list[dict]) -> None:
    """After a referral: cancel pending outreach, thank the referrer, tell everyone else asked it's sorted."""
    p.cancel_outreach(base, asks, "someone already referred you")
    for a in asks:
        mine = bool(referrer) and a.get("contactId") == referrer
        kind = "thanks" if mine else ("sorted" if "ask" in _kinds(a) else None)
        if not kind or kind in _kinds(a):
            continue
        if a.get("draftKind") == kind and p.send(base, a):
            continue
        p.draft(base, a, kind, "thank them for the referral" if mine else "let them know it's sorted, and thank them")


def _after_apply(p: Planner, base: dict, asks: list[dict]) -> None:
    for a in asks:
        if "ask" not in _kinds(a) or "after_apply" in _kinds(a) or a.get("state") == "declined":
            continue
        if a.get("draftKind") == "after_apply" and p.send(base, a):
            continue
        p.draft(base, a, "after_apply", "let them know you applied directly, and thank them")


_PROFILE_IN = re.compile(r"linkedin\.com/in/([^/?#\s\"'<>()\[\]{},;]+)", re.I)
_MAIL_IN = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def _person_keys(doc: dict) -> set[str]:
    """li:<slug> and mail:<address> keys for a referral ask or an outreach record (same rule as jobhunt_outreach)."""
    text = " ".join(str(doc.get(f) or "") for f in ("linkedinUrl", "address", "recruiterProfile"))
    keys = {"li:" + unquote(m).rstrip(".:!?").lower() for m in _PROFILE_IN.findall(text)}
    return keys | {"mail:" + m.lower() for m in _MAIL_IN.findall(text)}


def _outreach(p: Planner, base: dict, a: dict, s: dict, now: datetime, hours_left: int) -> None:
    if a.get("state") in ("declined", "given", "closed", "thanked"):
        return
    kinds = _kinds(a)
    keys = _person_keys(a)
    # These come before sending an approved draft, so an approval made earlier never reaches the person twice.
    if keys & p.outreach_wrote:
        p.add(base, "wait", "recruiter outreach already wrote to this person: the referral ask does not write to them too", a,
              hours_left=hours_left)
        return
    if "ask" not in kinds and keys & p.outreach_open:
        p.add(base, "wait", "recruiter outreach has a message to this person waiting: the referral ask waits so they do not get two cold messages", a,
              hours_left=hours_left)
        return
    if not kinds and keys & p.outreach_recent:
        p.add(base, "wait", "recruiter outreach wrote to this person in the last 3 days: the referral ask waits so they do not get two cold messages", a,
              hours_left=hours_left)
        return
    if (a.get("channel") == "linkedin" and a.get("connection") != "connected" and "connect" not in kinds
            and keys & p.outreach_declined):
        p.add(base, "wait", "this person did not accept the connection request recruiter outreach sent: no second request", a,
              hours_left=hours_left)
        return
    if (a.get("draftKind") == "connect" and keys & p.outreach_connects and "connect" not in kinds
            and a.get("channel") == "linkedin" and a.get("connection") != "connected"):
        # outreach's request may still be pending: never a second one, even when this one was approved
        p.add(base, "check_connection", "recruiter outreach already sent this person a connection request: check whether they accepted", a,
              to=a.get("linkedinUrl"))
        return
    if a.get("draftKind") in OUTREACH and p.send(base, a):
        return
    if "ask" not in kinds:
        if a.get("channel") == "linkedin" and a.get("connection") != "connected":
            if "connect" in kinds or a.get("connection") == "pending" or keys & p.outreach_connects:
                p.add(base, "check_connection", "connection request sent: check on their profile whether they accepted", a,
                      to=a.get("linkedinUrl"))
            else:
                p.draft(base, a, "connect", "not a LinkedIn connection yet: a connection request with a short note first")
            return
        p.draft(base, a, "ask", f"ask for a referral; applying directly in {hours_left} hours without one")
        return
    n = kinds.count("followup")
    last = max(_times(a, ("ask", "followup")), default=None)
    if a.get("state") != "replied" and n < s["max_followups"] and last and now >= last + timedelta(hours=s["followup_hours"]):
        p.draft(base, a, "followup", f"follow-up {n + 1} of {s['max_followups']}, a gentle bump")
        return
    p.add(base, "wait", f"asked; {n} follow-up(s) sent", a, hours_left=hours_left)


def plan(d: dict) -> dict:
    s = settings_of(d)
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    live = d.get("live") or {}
    inbox = [m for m in d.get("inbox") or [] if isinstance(m, dict)]
    all_asks = [a for a in d.get("asks") or [] if isinstance(a, dict)]
    contacts = d.get("contacts") or []
    # recruiter outreach (jobhunt_outreach.py) shares the same LinkedIn caps; an undated send counts as today
    outreach_sent = [{"channel": "linkedin", "sent": [{**e, "at": e.get("at") if _when(e.get("at")) else _iso(now)}
                                                      for e in _sent(o) if e["kind"] in ("connect", "message")]}
                     for o in d.get("outreach") or [] if isinstance(o, dict)]
    outreach_docs = [o for o in d.get("outreach") or [] if isinstance(o, dict)]
    outreach = {
        "connects": {k for o in outreach_docs if "connect" in _kinds(o) for k in _person_keys(o) if k.startswith("li:")},
        "recent": {k for o in outreach_docs if any(not _when(e.get("at")) or now - _when(e.get("at")) <= timedelta(days=3) for e in _sent(o))
                   for k in _person_keys(o)},
        "declined": {k for o in outreach_docs if _outreach_declined(o) for k in _person_keys(o) if k.startswith("li:")},
        # a record pick just made (no draft yet, nothing sent) is open too, so a run that stopped mid-draft still blocks
        "open": {k for o in outreach_docs
                 if o.get("draftStatus") in OPEN_DRAFT
                 or (not _sent(o) and o.get("state") not in ("skipped", "closed") and o.get("draftStatus") not in ("rejected", "cancelled"))
                 for k in _person_keys(o)},
        "wrote": {k for o in outreach_docs if any(e["kind"] in ("message", "email") for e in _sent(o)) for k in _person_keys(o)},
    }
    p = Planner(s, linkedin_left(all_asks + outreach_sent, s, now), outreach)
    for r in d.get("referrals") or []:
        if not isinstance(r, dict) or r.get("state") in ("closed", "skipped"):
            continue
        jid = r.get("id")
        asks = [a for a in all_asks if a.get("referralId") == jid]
        base = {"referral_id": jid, "company": r.get("company"), "role": r.get("role"), "url": r.get("url")}
        state = r.get("state") or "wanted"
        if state == "done":
            if r.get("referrerId"):
                _wrap_up(p, base, r.get("referrerId"), asks)
            elif r.get("outcome") == "applied_direct":
                _after_apply(p, base, asks)
            continue
        if _user_action(r) == "skip":
            p.cancel_outreach(base, asks, "you dropped this job")
            p.add(base, "close", "you dropped this job", state_to="skipped", user_said="skip")
            continue
        given = None
        for a in asks:
            ua = _user_action(a)
            if ua in ("given", "submitted") and given is None:
                given = (a, ua)
            elif ua == "declined":
                p.add(base, "mark_declined", f"{a.get('name')} can't refer", a)
            elif ua == "sent_myself" and a.get("draftKind"):
                p.add(base, "mark_sent", f"you sent the {a.get('draftKind')} yourself", a, kind=a.get("draftKind"))
        if given and state != "given":
            a, ua = given
            if ua == "submitted":
                p.add(base, "done", f"{a.get('name')} submitted your application", a, state_to="done",
                      outcome="submitted_by_contact", referrer_id=a.get("contactId"), user_said="submitted")
            else:
                p.add(base, "mark_given", f"{a.get('name')} referred you", a, state_to="given",
                      referrer_id=a.get("contactId"), referral_link=a.get("referralLink"), user_said="given")
            _wrap_up(p, base, a.get("contactId"), asks)
            continue
        if state == "given":
            p.add(base, "apply_with_referral", "apply through the referral", referral_link=r.get("referralLink"))
            _wrap_up(p, base, r.get("referrerId"), asks)
            continue
        if _user_action(r) == "apply_now":
            _direct(p, base, asks, live, "you said apply now", user_said="apply_now")
            continue
        for a in asks:
            m = _reply_from(a, inbox)
            if m:
                p.add(base, "mark_replied", f"{a.get('name')} replied: say in the panel whether they referred you", a,
                      thread_id=m.get("threadId"))
        end, risk = deadline(r, asks, s, now)
        asked_ids = {a.get("contactId") for a in asks}
        remaining = [c for c in contacts_at(r.get("company"), contacts) if _cid(c) not in asked_ids]
        all_no = bool(asks) and all(a.get("state") == "declined" for a in asks) and not remaining
        if now >= end or all_no:
            asked_any = any("ask" in _kinds(a) for a in asks)
            why = ("the posting is old enough that it may close soon" if risk else
                   "everyone asked said no" if all_no else
                   f"no referral after {s['max_followups']} follow-ups" if asked_any else
                   "no ask went out in time")
            _direct(p, base, asks, live, why, followups_done=now >= end and not risk, all_declined=all_no, close_risk=risk)
            continue
        hours_left = max(0, int((end - now).total_seconds() // 3600))
        for a in asks:
            _outreach(p, base, a, s, now, hours_left)
        latest = max((int(a.get("wave") or 1) for a in asks), default=1)
        firsts = [t for a in asks if int(a.get("wave") or 1) == latest for t in _times(a, ("ask", "connect"))]
        if remaining and firsts and now >= min(firsts) + timedelta(hours=s["followup_hours"]):
            nxt = [new_ask(jid, c, latest + 1, now) for c in remaining[: s["wave_size"]]]
            p.add(base, "new_wave", f"no referral yet: asking {len(nxt)} more (wave {latest + 1})", wave=latest + 1, asks=nxt)
    rank = {k: i for i, k in enumerate(ORDER)}
    p.actions.sort(key=lambda x: rank.get(x["action"], len(ORDER)))
    counts: dict[str, int] = {}
    for x in p.actions:
        counts[x["action"]] = counts.get(x["action"], 0) + 1
    return {"actions": p.actions, "counts": counts, "settings": s, "linkedin": p.left}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("route", "plan"):
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_referrals.py route|plan"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(route(d) if argv[1] == "route" else plan(d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
