#!/usr/bin/env python3
"""Recruiter outreach from LinkedIn hiring posts: python3 jobhunt_outreach.py plan|pick|due < input.json

`plan` turns the user's roles, hiring phrases and locations into a rotating batch of LinkedIn post searches
(newest posts from the past week), skipping searches run in the last `cooldown_days`.

`pick` takes the posts the LinkedIn lane read and decides, per recruiter, what to draft:
- one record per person (`outreach/{id}`, keyed by their linkedin.com/in/ profile), so nobody is contacted
  twice, and anyone the user already wrote to (referral contacts, past mail) is skipped;
- email only when the post text or the recruiter's own profile gives an address, never a guessed one;
- otherwise LinkedIn: a connection request with a short note, or a message when already connected, and one
  message after a connection request is accepted (not when a referral ask already wrote to the person);
- `next` asks the lane to check pending requests: it records `connection` and `connectionCheckedAt`, and only a
  "none" seen after the request went counts as declined; a connection request whose profile turns out to show
  Message (`connection: "connected"`, nothing sent) comes back as a message to draft again (`redraft: true`);
- at most `outreachPerRun` new drafts per run and `outreachPerDay` per 24 hours;
- every outside link in the post is listed for link-validator.

`due` lists the drafts the user approved that may go now, oldest approval first, within the day's caps, with the
`outreach_send` gate's fields filled from the record (the lane adds `to` and `connection` from the profile it opens).
A draft whose approved text, kind or recipient no longer matches the record comes back under `reapprove`.

Every message is a draft the user approves, edits or skips in the panel; the `outreach_send` gate lets only
the approved text go. Stdlib only; this script sends and writes nothing.

plan  {now, roles, locations, phrases?, seen: {queryId: {lastRunAt, found}}, cooldown_days?, max_queries?}
      -> {queries: [{id, keywords, url}], total_combinations, cooling_down, remaining}
pick  {now, settings, posts: [{url, author_name, author_profile, author_headline, text, posted_at (ISO time, or the
      card's age such as "3d"), company, role, profile_email, connection}], outreach: [...], contacted: [...],
      referral_asks: [...]}
      -> {drafts: [...], next: [...], skipped: [{url, why}], left: {run, day, connects, messages, emails}}
due   {now, settings, outreach: [...], referral_asks: [...], contacted: [...]}
      -> {sends: [{id, kind, channel, to, gate}], reapprove: [{id, why}],
          held: [{id, why, mark_sent?, read_address_from?}], refused: [{id, why}]}
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote, urlsplit

DEFAULT_PHRASES = ["hiring", "we are hiring", "looking for"]
DEFAULTS = {"mode": "off", "per_run": 5, "per_day": 10, "max_post_age_days": 14, "connects_per_day": 15,
            "linkedin_messages_per_day": 30, "emails_per_day": 10}
PANEL_KEYS = {"mode": "outreachMode", "per_run": "outreachPerRun", "per_day": "outreachPerDay",
              "max_post_age_days": "outreachMaxPostAgeDays", "connects_per_day": "linkedinConnectsPerDay",
              "linkedin_messages_per_day": "linkedinMessagesPerDay", "emails_per_day": "outreachEmailsPerDay"}
LIMITS = {"per_run": (0, 15), "per_day": (0, 30), "max_post_age_days": (1, 60), "connects_per_day": (0, 25),
          "linkedin_messages_per_day": (0, 50), "emails_per_day": (0, 30)}
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
URL = re.compile(r"https?://[^\s<>\"')\]]+", re.I)
POST_PATH = re.compile(r"^/(posts/[^/]+|feed/update/urn:li:(activity|share|ugcPost):\d+)/?$", re.I)
LOOSE_PROFILE = re.compile(r"linkedin\.com/in/([^/?#\s\"'<>()\[\]{},;]+)", re.I)
AGE = re.compile(r"^(\d{1,4})\s*(mins|min|mo|m|hrs|hr|h|d|w|yr|y)s?\b", re.I)  # "3d", "1w • Edited"
CHECK_DAYS = 30  # a connection request unanswered this long is left alone
CHECKS_PER_RUN = 10
AGE_UNIT = {"m": 1 / 1440, "min": 1 / 1440, "mins": 1 / 1440, "h": 1 / 24, "hr": 1 / 24, "hrs": 1 / 24, "d": 1, "w": 7, "mo": 30, "y": 365, "yr": 365}
NO_REPLY = re.compile(r"(^|[-_.+])(no[-_.]?reply|do[-_.]?not[-_.]?reply)([-_.+@]|$)|^(mailer-daemon|notifications?)\b", re.I)


def _when(ts) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(ts or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _h(s: str) -> str:
    return hashlib.sha1(s.encode()).hexdigest()[:12]


def settings_of(d: dict) -> dict:
    raw = d.get("settings") if isinstance(d.get("settings"), dict) else {}
    s = dict(DEFAULTS)
    for k, panel in PANEL_KEYS.items():
        v = raw.get(panel, raw.get(k))
        if v is None or v == "":
            continue
        if k == "mode":
            s[k] = "on" if str(v).strip().lower() in ("on", "true", "1", "yes") or v is True else "off"
            continue
        try:
            n = int(float(v))
        except (TypeError, ValueError, OverflowError):
            continue
        lo, hi = LIMITS[k]
        s[k] = max(lo, min(n, hi))
    return s


def profile_slug(url) -> str:
    """The person's slug when `url` is an https linkedin.com/in/ profile page, else "" (same rule as the outreach_send gate)."""
    p = urlsplit(str(url or "").strip())
    host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or p.password or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
        return ""
    parts = [x for x in p.path.split("/") if x]
    if len(parts) < 2 or parts[0].lower() != "in":
        return ""
    return unquote(parts[1]).lower()


def _segment(url) -> str:
    """The profile's own path segment as written (LinkedIn may treat it case-sensitively)."""
    return [x for x in urlsplit(str(url or "").strip()).path.split("/") if x][1]


def posted_when(v, now: datetime) -> datetime | None:
    """An ISO time, or the age LinkedIn shows on a post card ("3d", "1w", "2mo", "5h")."""
    t = _when(v)
    if t:
        return t
    m = AGE.match(str(v or "").strip())
    if not m:
        return None
    days = int(m.group(1)) * AGE_UNIT[m.group(2).lower()]
    return now - timedelta(days=min(days, 36500))  # anything older is old; keeps a garbled age from overflowing


def person_id(slug: str) -> str:
    return "li-" + _h(slug)


def post_key(url) -> str:
    """Canonical https LinkedIn post link, or "" when it is not one."""
    p = urlsplit(str(url or "").strip())
    host = (p.hostname or "").lower()
    if p.scheme != "https" or p.username or p.password or not (host == "linkedin.com" or host.endswith(".linkedin.com")):
        return ""
    if not POST_PATH.match(p.path):
        return ""
    return "https://www.linkedin.com" + p.path.rstrip("/")


# ---------- plan ----------

def _words(v) -> list[str]:
    items = [v] if isinstance(v, str) else v if isinstance(v, list) else []
    return [str(x).strip() for x in items if str(x).strip()]


def build_queries(d: dict) -> list[dict]:
    roles = _words(d.get("roles"))
    locs = _words(d.get("locations")) or [""]
    phrases = _words(d.get("phrases")) or DEFAULT_PHRASES
    out, seen = [], set()
    for role in roles:
        for phrase in phrases:
            for loc in locs:
                kw = " ".join(x for x in (phrase, f'"{role}"', loc) if x)
                qid = _h(kw.lower())
                if qid in seen:
                    continue
                seen.add(qid)
                url = ("https://www.linkedin.com/search/results/content/?keywords=" + quote(kw, safe="")
                       + "&datePosted=%22past-week%22&sortBy=%22date_posted%22")
                out.append({"id": qid, "keywords": kw, "url": url})
    return out


def plan(d: dict) -> dict:
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    try:
        cool = timedelta(days=max(0, min(int(d.get("cooldown_days", 2)), 365)))
        limit = max(1, min(int(d.get("max_queries", 4)), 20))
    except (TypeError, ValueError, OverflowError):
        cool, limit = timedelta(days=2), 4
    seen = d.get("seen") if isinstance(d.get("seen"), dict) else {}
    qs = build_queries(d)
    ready, cooling = [], 0
    for q in qs:
        s = seen.get(q["id"]) if isinstance(seen.get(q["id"]), dict) else {}
        last = _when(s.get("lastRunAt"))
        if last and now - last < cool:
            cooling += 1
            continue
        try:
            found = int(s.get("found") or 0)
        except (TypeError, ValueError):
            found = 0
        ready.append({**q, "lastRunAt": _iso(last) if last else "", "found": found})
    ready.sort(key=lambda q: (bool(q["lastRunAt"]), q["lastRunAt"], -q["found"], q["id"]))
    return {"queries": ready[:limit], "total_combinations": len(qs), "cooling_down": cooling,
            "remaining": max(0, len(ready) - limit)}


# ---------- pick ----------

def _sent(doc: dict) -> list[dict]:
    sent = doc.get("sent")
    return [e for e in sent if isinstance(e, dict) and e.get("kind")] if isinstance(sent, list) else []


def declined(doc: dict) -> bool:
    """The connection request outreach sent was turned down or withdrawn: a check made after the request still
    shows Connect. A "none" read from the post card before the request went says nothing about the answer."""
    connects = [e for e in _sent(doc) if e["kind"] == "connect"]
    checked = _when(doc.get("connectionCheckedAt"))
    if not connects or doc.get("connection") != "none" or not checked:
        return False
    last = max((t for e in connects if (t := _when(e.get("at")))), default=None)
    return last is None or checked >= last


def _today(ts, since: datetime) -> bool:
    """A time in the last 24 hours; a missing or unreadable time counts as today, so the caps fail closed."""
    t = _when(ts)
    return t is None or t >= since


def _used_today(outreach: list[dict], referral_asks: list[dict], now: datetime) -> dict:
    since = now - timedelta(hours=24)
    used = {"connects": 0, "messages": 0, "emails": 0, "drafts": 0}
    for doc in outreach:
        if _today(doc.get("createdAt"), since):
            used["drafts"] += 1
        after_accept = any(e["kind"] == "connect" for e in _sent(doc))
        for e in _sent(doc):
            if not _today(e.get("at"), since):
                continue
            used["connects" if e["kind"] == "connect" else "emails" if e["kind"] == "email" else "messages"] += 1
            if after_accept and e["kind"] == "message":
                used["drafts"] += 1  # the message after an accepted request is outreach too
        if after_accept and not any(e["kind"] == "message" for e in _sent(doc)) and doc.get("draftStatus") in ("proposed", "approved"):
            used["drafts"] += 1  # and so is one drafted and waiting, whenever it was drafted (fails closed)
    for a in referral_asks:
        for e in _sent(a):
            if (e.get("channel") or a.get("channel")) != "linkedin" or not _today(e.get("at"), since):
                continue
            used["connects" if e["kind"] == "connect" else "messages"] += 1
    return used


def _keys_in(text) -> set[str]:
    """Every LinkedIn profile and email address written anywhere in a saved value, however it was written."""
    text = str(text or "")
    keys = {"li:" + unquote(m).rstrip(".:!?").lower() for m in LOOSE_PROFILE.findall(text)}
    return keys | {"mail:" + m.lower() for m in EMAIL.findall(text)}


def _contacted(d: dict, outreach: list[dict]) -> set[str]:
    keys: set[str] = set()
    contacted = d.get("contacted")
    for c in [contacted] if isinstance(contacted, str) else contacted or []:
        keys |= _keys_in(c)
    for a in d.get("referral_asks") if isinstance(d.get("referral_asks"), list) else []:
        if isinstance(a, dict):
            for f in ("address", "linkedinUrl"):
                keys |= _keys_in(a.get(f))
    for o in outreach:
        keys |= {k for k in _keys_in(o.get("recruiterProfile")) if k.startswith("li:")}
    return keys


def _emails(text: str) -> list[str]:
    out = []
    for m in EMAIL.findall(text or ""):
        m = m.lower().rstrip(".")
        if NO_REPLY.search(m.split("@")[0]) or m in out:
            continue
        out.append(m)
    return out


def _links(text: str) -> list[str]:
    out = []
    for u in URL.findall(text or ""):
        u = u.rstrip(".,;:!?")
        host = (urlsplit(u).hostname or "").lower()
        if host == "linkedin.com" or host.endswith(".linkedin.com") or u in out:
            continue
        out.append(u)
    return out


def pick(d: dict) -> dict:
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    s = settings_of(d)
    outreach = [o for o in d.get("outreach") or [] if isinstance(o, dict)]
    used = _used_today(outreach, [a for a in d.get("referral_asks") or [] if isinstance(a, dict)], now)
    left = {"run": s["per_run"], "day": max(0, s["per_day"] - used["drafts"]),
            "connects": max(0, s["connects_per_day"] - used["connects"]),
            "messages": max(0, s["linkedin_messages_per_day"] - used["messages"]),
            "emails": max(0, s["emails_per_day"] - used["emails"])}
    drafts, nxt, skipped = [], [], []
    if s["mode"] != "on":
        return {"drafts": [], "next": [], "skipped": [], "left": left, "settings": s,
                "reasons": ["recruiter outreach is off (outreachMode)"]}

    # a connection request that was accepted gets one message, drafted for approval, within the message cap and the
    # outreach limits, unless a referral ask already wrote to the person (or has a message waiting): no two cold messages
    asked = _referral_wrote(d.get("referral_asks"))
    to_check: list[dict] = []
    for doc in outreach:
        kinds = [e["kind"] for e in _sent(doc)]
        if (not kinds and doc.get("kind") == "connect" and doc.get("connection") == "connected"
                and doc.get("draftStatus") not in ("rejected", "cancelled") and doc.get("state") not in ("skipped", "closed")
                and not (doc.get("draftKind") == "message" and doc.get("draftStatus") in ("proposed", "approved"))):
            # the card showed no state and the profile shows Message: the request can never go, so draft a message
            # instead (a new draft for the user to approve); the same limits as the message after an accepted request
            if (_keys_in(doc.get("recruiterProfile")) | _keys_in(doc.get("address"))) & asked:
                skipped.append({"url": doc.get("postUrl", ""), "why": "a referral ask already wrote to this person: no second message"})
            elif left["messages"] < 1:
                skipped.append({"url": doc.get("postUrl", ""), "why": "today's messages limit is reached: the message waits for a later run"})
            else:
                left["messages"] -= 1
                nxt.append({"id": doc.get("id"), "kind": "message", "recruiterProfile": doc.get("recruiterProfile", ""), "redraft": True})
            continue
        if ("connect" in kinds and "message" not in kinds and doc.get("connection") == "connected"
                and doc.get("draftStatus") not in ("proposed", "approved", "rejected", "cancelled")
                and doc.get("state") not in ("skipped", "closed")):
            if (_keys_in(doc.get("recruiterProfile")) | _keys_in(doc.get("address"))) & asked:
                skipped.append({"url": doc.get("postUrl", ""), "why": "a referral ask already wrote to this person: no second message"})
                continue
            if left["run"] < 1 or left["day"] < 1:
                skipped.append({"url": doc.get("postUrl", ""), "why": "today's outreach limit is reached: the message after the accepted request waits for a later run"})
                continue
            if left["messages"] < 1:
                skipped.append({"url": doc.get("postUrl", ""), "why": "today's messages limit is reached: the message after the accepted request waits for a later run"})
                continue
            left["messages"] -= 1
            left["run"] -= 1
            left["day"] -= 1
            nxt.append({"id": doc.get("id"), "kind": "message", "recruiterProfile": doc.get("recruiterProfile", "")})
        elif ("connect" in kinds and "message" not in kinds
                and (doc.get("connection") in ("pending", "unknown", None) or (doc.get("connection") == "none" and not declined(doc)))
                and doc.get("state") not in ("skipped", "closed")
                and any(_when(e.get("at")) and now - _when(e.get("at")) <= timedelta(days=CHECK_DAYS)
                        for e in _sent(doc) if e["kind"] == "connect")):
            # the lane opens the profile and records `connection` (Message: connected, Pending: pending, Connect: none)
            # and `connectionCheckedAt`; none seen after the request means declined or withdrawn, and the record is left alone
            to_check.append(doc)
    # never-checked first, then the oldest check, so every pending request is looked at within a few runs
    to_check.sort(key=lambda o: (_when(o.get("connectionCheckedAt")) is not None,
                                 _when(o.get("connectionCheckedAt")) or datetime.min.replace(tzinfo=timezone.utc)))
    nxt += [{"id": o.get("id"), "kind": "check_connection", "recruiterProfile": o.get("recruiterProfile", "")} for o in to_check[:CHECKS_PER_RUN]]

    known_ids = {str(o.get("id")) for o in outreach if o.get("id")}
    known_posts = {post_key(o.get("postUrl")) for o in outreach if post_key(o.get("postUrl"))}
    contacted = _contacted(d, outreach)  # people the user wrote to, and recruiters already on an outreach record
    mailed = {k for o in outreach for k in _keys_in(o.get("address")) if k.startswith("mail:")}  # mailboxes outreach already used
    max_age = timedelta(days=s["max_post_age_days"])
    seen_people: set[str] = set()
    for p in d.get("posts") or []:
        if not isinstance(p, dict):
            continue
        url = str(p.get("url") or "")
        key = post_key(url)
        if not key:
            skipped.append({"url": url, "why": "not an https LinkedIn post link"})
            continue
        slug = profile_slug(p.get("author_profile"))
        if not slug:
            skipped.append({"url": url, "why": "the post is not by a person with a linkedin.com/in/ profile"})
            continue
        if _segment(p.get("author_profile")).startswith("ACoA") and len(slug) >= 30:
            skipped.append({"url": url, "why": "the author link is a member id, not their public profile link: open the profile and pass that link"})
            continue
        pid = person_id(slug)
        if pid in known_ids or pid in seen_people or "li:" + slug in contacted:
            skipped.append({"url": url, "why": "this person was already contacted or drafted"})
            continue
        if key in known_posts:
            skipped.append({"url": url, "why": "this post was already handled"})
            continue
        posted = posted_when(p.get("posted_at"), now)
        if not posted:
            skipped.append({"url": url, "why": "the post date could not be read"})
            continue
        if now - posted > max_age:
            skipped.append({"url": url, "why": f"the post is older than {s['max_post_age_days']} days"})
            continue
        text = str(p.get("text") or "")
        post_mails = _emails(text)
        profile_mails = _emails(str(p.get("profile_email") or ""))
        if any("mail:" + m in contacted for m in post_mails + profile_mails):
            # it may be the author's own address, so they are not written to again on any channel
            skipped.append({"url": url, "why": "the user already wrote to an address in this post or on this profile"})
            continue
        # a mailbox outreach already used (shared by recruiters) is not emailed again; the person can still get LinkedIn
        post_mails = [m for m in post_mails if "mail:" + m not in mailed]
        profile_mails = [m for m in profile_mails if "mail:" + m not in mailed]
        connection = p.get("connection") if p.get("connection") in ("connected", "pending", "none") else "unknown"
        if connection == "pending":
            skipped.append({"url": url, "why": "a connection request to this person is already pending"})
            continue
        if post_mails or profile_mails:
            address, source = (post_mails[0], "post") if post_mails else (profile_mails[0], "profile")
            context = _around(text if source == "post" else str(p.get("profile_email") or ""), address)
            channel, kind, cap = "email", "email", "emails"
        else:
            address, source, channel, context = "", "", "linkedin", ""
            kind, cap = ("message", "messages") if connection == "connected" else ("connect", "connects")
        if left["run"] < 1 or left["day"] < 1:
            skipped.append({"url": url, "why": "today's outreach limit is reached: it waits for a later run"})
            continue
        if left[cap] < 1:
            skipped.append({"url": url, "why": f"today's {cap} limit is reached: it waits for a later run"})
            continue
        left["run"] -= 1
        left["day"] -= 1
        left[cap] -= 1
        seen_people.add(pid)
        contacted.add("li:" + slug)
        if address:
            mailed.add("mail:" + address)
        known_posts.add(key)
        drafts.append({
            "id": pid, "postUrl": key, "recruiterName": str(p.get("author_name") or "").strip(),
            "recruiterProfile": "https://www.linkedin.com/in/" + _segment(p.get("author_profile")), "recruiterHeadline": str(p.get("author_headline") or "").strip(),
            "company": str(p.get("company") or "").strip(), "role": str(p.get("role") or "").strip(),
            "postedAt": _iso(posted), "channel": channel, "kind": kind,
            "address": address, "addressSource": source, "addressContext": context, "connection": connection, "links": _links(text),
            "state": "drafting", "createdAt": _iso(now),
        })
    return {"drafts": drafts, "next": nxt, "skipped": skipped, "left": left, "settings": s, "reasons": []}


def _referral_wrote(asks) -> set[str]:
    """People a referral ask already wrote to (anything but a bare connection request) or has a message waiting for."""
    out: set[str] = set()
    for a in asks if isinstance(asks, list) else []:
        if isinstance(a, dict) and (any(e["kind"] != "connect" for e in _sent(a))
                                    or (a.get("draftKind") in ("ask", "followup") and a.get("draftStatus") in ("proposed", "approved"))):
            out |= _keys_in(a.get("linkedinUrl")) | _keys_in(a.get("address"))
    return out


def _around(text: str, address: str, room: int = 300) -> str:
    """The part of `text` around `address` (at most `room` characters), so the send gate can see where it was read."""
    want = address.strip().lower()
    for m in EMAIL.finditer(text or ""):
        if m.group(0).lower().rstrip(".") == want:  # the whole address, never one that only contains it
            start = max(0, m.start() - max(0, (room - len(m.group(0))) // 2))
            return text[start:start + room]
    return ""


# ---------- due ----------

def due(d: dict) -> dict:
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    s = settings_of(d)
    outreach = [o for o in d.get("outreach") or [] if isinstance(o, dict)]
    asks = [a for a in d.get("referral_asks") or [] if isinstance(a, dict)]
    sends, reapprove, held, refused = [], [], [], []
    if s["mode"] != "on":
        return {"sends": [], "reapprove": [], "held": [], "refused": [], "reasons": ["recruiter outreach is off (outreachMode)"]}
    used = _used_today(outreach, asks, now)
    count = {"connect": used["connects"], "message": used["messages"], "email": used["emails"]}
    cap = {"connect": s["connects_per_day"], "message": s["linkedin_messages_per_day"], "email": s["emails_per_day"]}
    wrote = _referral_wrote(asks)  # the user wrote to these people outside outreach, the same people pick leaves alone
    contacted = d.get("contacted")
    for c in [contacted] if isinstance(contacted, str) else contacted or []:
        wrote |= _keys_in(c)
    mailed_now: set[str] = set()
    ready = [o for o in outreach if o.get("draftStatus") == "approved" and o.get("state") not in ("skipped", "closed")]
    ready.sort(key=lambda o: (_when(o.get("approvedAt")) or datetime.min.replace(tzinfo=timezone.utc), str(o.get("id"))))
    for doc in ready:
        kind = doc.get("draftKind") or doc.get("kind")
        if kind not in cap:
            reapprove.append({"id": doc.get("id"), "why": "the draft has no kind this run can send: draft it again"})
            continue
        kinds = [e["kind"] for e in _sent(doc)]
        to = str(doc.get("address") or "").strip().lower() if kind == "email" else str(doc.get("recruiterProfile") or "")
        body = doc.get("approvedBody") if isinstance(doc.get("approvedBody"), str) else ""
        approved_to = str(doc.get("approvedTo") or "")
        same_to = (approved_to.strip().lower() == to and bool(to)) if kind == "email" else (bool(profile_slug(to)) and profile_slug(approved_to) == profile_slug(to))
        why = ("nothing was saved as the approved text" if not body.strip()
               else "the draft changed after it was approved" if body.strip() != str(doc.get("draft") or "").strip()
               else "it was approved as a different kind of message" if doc.get("approvedKind") != kind
               else "it was approved for someone else" if not same_to else "")
        if why:
            reapprove.append({"id": doc.get("id"), "why": why + ": approve it again"})
            continue
        if kind in kinds:  # it went, but the record was not marked sent
            held.append({"id": doc.get("id"), "why": "it already went: mark it sent", "mark_sent": True})
            continue
        keys = _keys_in(doc.get("recruiterProfile")) | _keys_in(doc.get("address"))
        mailbox_used = kind == "email" and (to in mailed_now or any(
            o is not doc and "email" in [e["kind"] for e in _sent(o)] and str(o.get("address") or "").strip().lower() == to for o in outreach))
        if keys & wrote or mailbox_used:  # the gate would refuse it; it must not take a slot from a draft that can go
            refused.append({"id": doc.get("id"), "why": "you already wrote to this person outside outreach: skip this draft" if keys & wrote
                            else "outreach already emailed this address: skip this draft"})
            continue
        if kind == "email" and not str(doc.get("addressContext") or "").strip():
            held.append({"id": doc.get("id"), "why": "no saved text shows where the address came from: read it again before sending",
                         "read_address_from": doc.get("postUrl") if doc.get("addressSource") != "profile" else doc.get("recruiterProfile")})
            continue
        if count[kind] >= cap[kind]:
            held.append({"id": doc.get("id"), "why": f"today's {kind} limit ({cap[kind]}) is reached: it goes in a later run"})
            continue
        gate = {"kind": kind, "draft_status": "approved", "approved_body": body, "approved_kind": kind, "approved_to": approved_to,
                "send_body": body, "saved_profile": str(doc.get("recruiterProfile") or ""), "sent_kinds": kinds,
                "already_contacted": bool(keys & wrote), "sent_today": count[kind], "daily_cap": cap[kind]}
        if kind == "email":
            gate.update({"saved_address": to, "address_source": doc.get("addressSource") or "",
                         "source_text": str(doc.get("addressContext") or ""), "mailbox_used": mailbox_used})
        count[kind] += 1
        if kind == "email":
            mailed_now.add(to)
        sends.append({"id": doc.get("id"), "kind": kind, "channel": "email" if kind == "email" else "linkedin", "to": to, "gate": gate})
    return {"sends": sends, "reapprove": reapprove, "held": held, "refused": refused}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("plan", "pick", "due"):
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_outreach.py plan|pick|due"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    if not isinstance(d, dict):
        print(json.dumps({"ok": False, "reasons": ["input must be a JSON object"]}))
        return 2
    print(json.dumps({"plan": plan, "pick": pick, "due": due}[argv[1]](d)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
