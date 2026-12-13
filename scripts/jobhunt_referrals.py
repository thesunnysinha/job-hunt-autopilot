#!/usr/bin/env python3
"""Referrals with a deadline: python3 jobhunt_referrals.py route|plan < input.json

The panel database is the source of truth. Each job that waits on a referral has a `referrals/{id}` record;
`contacts/{id}` holds people the user can ask (written by the user). The Google Sheet only mirrors this.

route  decides, for one job the triager kept, whether to ask for a referral first or apply now.
  Input: {now, settings, job: {id, company, role, url, listing_id, posted_at, origin, note}, contacts: [...], referrals: [...]}
  Output: {route: "ask_referral"|"apply_now"|"already_waiting"|"already_done", reason, contact?, record?, after_apply?}
  `record` is the new `referrals/{id}` document to write when the route is ask_referral.

plan   walks every open referral record and says what this run does with it.
  Input: {now, settings, referrals: [...], inbox: [...], live: {url: open|closed|unclear}}
  Output: {actions: [...], counts: {...}}. Each action has referral_id, company, role, url, action, reason and,
  where it applies, state_to, kind, to, days_left, check_first.
  Actions: draft_ask, send_ask, draft_nudge, send_nudge, send_after_apply, mark_asked, mark_nudged, mark_replied, wait,
  apply_with_referral, apply_direct, done, close.

settings (profile): referralMode ("contacts" asks when a contact at the company is saved, "off" never; default
"contacts"), referralWaitDays (5), referralNudgeDays (3, one gentle follow-up to the contact),
referralMaxPostingAgeDays (21: a posting this old is applied to now, since openings often close in two to four weeks).

Every message is a draft for the user to approve in the panel. Only email drafts are sent, by gmail-handler, after
the `referral_send` gate. LinkedIn, WhatsApp and other channels are sent by the user, who marks them sent.
Before any direct apply the posting is checked with jobhunt_live.py: closed drops the job, open or unclear applies.
Stdlib only. This script sends and writes nothing.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone

from jobhunt_followups import _address, _same_company, _when

TERMINAL = {"done", "closed", "skipped"}
DEFAULTS = {"mode": "contacts", "wait_days": 5, "nudge_days": 3, "max_posting_age_days": 21}
MAX_DRAFTS = 5
REPLIED_GRACE_DAYS = 2  # a contact who answered gets two more days to submit before the direct apply


def settings_of(d: dict) -> dict:
    s = dict(DEFAULTS)
    raw = d.get("settings") or {}
    keys = {"mode": "referralMode", "wait_days": "referralWaitDays", "nudge_days": "referralNudgeDays",
            "max_posting_age_days": "referralMaxPostingAgeDays"}
    for k, panel in keys.items():
        v = raw.get(k, raw.get(panel))
        if v is None or v == "":
            continue
        if k == "mode":
            s[k] = "off" if str(v).lower() in ("off", "false", "0", "no") else "contacts"
        else:
            try:
                s[k] = max(0, int(v))
            except (TypeError, ValueError):
                pass
    s["nudge_days"] = max(2, s["nudge_days"])
    s["wait_days"] = max(1, s["wait_days"])
    if s["nudge_days"] >= s["wait_days"]:
        s["nudge_days"] = 0  # no room for a follow-up before the deadline: none is drafted
    return s


def _key(company, role) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"{company} {role}".lower()).strip("-")[:80]


def _usable(c: dict) -> bool:
    return isinstance(c, dict) and bool(str(c.get("name", "")).strip()) and bool(c.get("channel")) and not c.get("disabled")


def contacts_at(company, contacts: list) -> list[dict]:
    hits = [c for c in contacts or [] if _usable(c) and _same_company(c.get("company"), company)]
    return sorted(hits, key=lambda c: (c.get("priority") is None, c.get("priority") or 0, str(c.get("name"))))


def _same_job(r: dict, job: dict) -> bool:
    if job.get("listing_id") and r.get("listingId"):
        return str(job["listing_id"]).lower() == str(r["listingId"]).lower()
    return _same_company(r.get("company"), job.get("company")) and str(r.get("role", "")).strip().lower() == str(job.get("role", "")).strip().lower()


def route(d: dict) -> dict:
    s = settings_of(d)
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    job = d.get("job") or {}
    for r in d.get("referrals") or []:
        if isinstance(r, dict) and _same_job(r, job):
            if r.get("state") in TERMINAL:
                return {"route": "already_done", "reason": f"referral record is {r.get('state')}", "referral_id": r.get("id")}
            return {"route": "already_waiting", "reason": f"waiting on a referral ({r.get('state')})", "referral_id": r.get("id")}
    if s["mode"] == "off":
        return {"route": "apply_now", "reason": "referrals are off"}
    people = contacts_at(job.get("company"), d.get("contacts") or [])
    if not people:
        return {"route": "apply_now", "reason": "no saved contact at this company"}
    c = people[0]
    contact = {k: c.get(k) for k in ("id", "name", "relation", "channel", "address") if c.get(k) is not None}
    posted = _when(job.get("posted_at"))
    if posted:
        age = (now - posted).days
        if age + s["wait_days"] > s["max_posting_age_days"]:
            return {"route": "apply_now", "contact": contact, "after_apply": True,
                    "reason": f"posted {age} days ago: waiting {s['wait_days']} more days risks the opening closing, so apply now and ask {c.get('name')} to flag it"}
    rid = job.get("id") or _key(job.get("company"), job.get("role"))
    record = {
        "id": rid, "company": job.get("company"), "role": job.get("role"), "url": job.get("url"),
        "listingId": job.get("listing_id"), "postedAt": job.get("posted_at"), "origin": job.get("origin"),
        "contact": contact, "others": [p.get("name") for p in people[1:4]],
        "state": "wanted", "createdAt": now.isoformat(), "draftStatus": "none",
        "deadline": (now + timedelta(days=s["wait_days"])).isoformat(), "sent": [],
    }
    return {"route": "ask_referral", "contact": contact, "record": record,
            "reason": f"{c.get('name')} at {job.get('company')} can refer; asking first, applying directly after {s['wait_days']} days without a referral"}


def _deadline(r: dict, s: dict, now: datetime) -> tuple[datetime, bool]:
    base = _when(r.get("askedAt")) or _when(r.get("createdAt")) or now
    end = base + timedelta(days=s["wait_days"])
    if r.get("state") == "replied":
        end += timedelta(days=REPLIED_GRACE_DAYS)
    posted = _when(r.get("postedAt"))
    risk = False
    if posted:
        cap = posted + timedelta(days=s["max_posting_age_days"])
        if cap < end:
            end = cap
        risk = now >= cap
    return end, risk


def _user_action(r: dict) -> str | None:
    ua = r.get("userAction")
    if not ua:
        return None
    asked = _when(r.get("userReplyAt"))
    handled = _when(r.get("handledAt"))
    if handled and asked and handled >= asked:
        return None
    return str(ua)


def _contact_replied(r: dict, inbox: list) -> dict | None:
    addr = _address((r.get("contact") or {}).get("address"))
    since = _when(r.get("askedAt"))
    if not addr or not since:
        return None
    for m in inbox or []:
        if isinstance(m, dict) and _address(m.get("from")) == addr and (_when(m.get("receivedAt")) or since) >= since:
            return m
    return None


def _direct(base: dict, live: dict, reason: str, state_to: str | None = None) -> dict:
    verdict = (live or {}).get(base.get("url") or "")
    if verdict == "closed":
        return {**base, "action": "close", "state_to": "closed", "reason": "the posting closed while waiting on the referral"}
    out = {**base, "action": "apply_direct", "reason": reason, "check_first": verdict not in ("open", "unclear")}
    if state_to:
        out["state_to"] = state_to
    if verdict:
        out["live"] = verdict
    return out


def plan(d: dict) -> dict:
    s = settings_of(d)
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    live = d.get("live") or {}
    inbox = [m for m in d.get("inbox") or [] if isinstance(m, dict)]
    actions: list[dict] = []
    drafts = 0
    for r in d.get("referrals") or []:
        if not isinstance(r, dict):
            continue
        if r.get("state") in TERMINAL:
            c = r.get("contact") or {}
            if (r.get("state") == "done" and r.get("draftKind") == "after_apply" and r.get("draftStatus") == "approved"
                    and c.get("channel") == "email" and "after_apply" not in (r.get("sent") or [])):
                actions.append({"referral_id": r.get("id"), "company": r.get("company"), "role": r.get("role"),
                                "url": r.get("url"), "contact": c.get("name"), "channel": "email",
                                "action": "send_after_apply", "kind": "after_apply", "to": _address(c.get("address")),
                                "reason": "you approved the note telling them you applied"})
            continue
        c = r.get("contact") or {}
        state = r.get("state") or "wanted"
        end, risk = _deadline(r, s, now)
        days_left = max(0, (end - now).days)
        base = {"referral_id": r.get("id"), "company": r.get("company"), "role": r.get("role"), "url": r.get("url"),
                "contact": c.get("name"), "channel": c.get("channel")}
        overdue = now >= end
        ua = _user_action(r)
        if ua == "skip":
            actions.append({**base, "action": "close", "state_to": "skipped", "reason": "you dropped this job"})
            continue
        if ua == "submitted":
            actions.append({**base, "action": "done", "state_to": "done", "outcome": "submitted_by_contact",
                            "reason": f"{c.get('name')} submitted the application"})
            continue
        if ua == "apply_now" or ua == "declined":
            why = "you said apply now" if ua == "apply_now" else f"{c.get('name')} could not refer"
            actions.append(_direct(base, live, why, "declined" if ua == "declined" else None))
            continue
        if ua == "given" or state == "given":
            actions.append({**base, "action": "apply_with_referral", "state_to": "given" if state != "given" else None,
                            "referral_link": r.get("referralLink"), "reason": f"{c.get('name')} gave the referral"})
            continue
        if state in ("declined", "no_reply"):
            actions.append(_direct(base, live, f"referral {state.replace('_', ' ')}"))
            continue
        if ua == "sent_myself":
            kind = r.get("draftKind") or "ask"
            if state == "wanted" or kind == "ask":
                actions.append({**base, "action": "mark_asked", "state_to": "asked", "sent_by": "user", "reason": "you sent the ask yourself"})
            else:
                actions.append({**base, "action": "mark_nudged", "state_to": "nudged", "sent_by": "user", "reason": "you sent the follow-up yourself"})
            continue
        if state in ("asked", "nudged"):
            m = _contact_replied(r, inbox)
            if m and not r.get("replyThreadId"):
                actions.append({**base, "action": "mark_replied", "state_to": "replied", "thread_id": m.get("threadId"),
                                "reason": f"{c.get('name')} replied: tell me in the panel whether they referred you"})
                continue
        if overdue:
            reason = (f"no referral within {s['wait_days']} days" if state != "wanted"
                      else f"the ask was not sent within {s['wait_days']} days")
            if risk:
                reason = "the posting is old enough that it may close soon"
            to = "no_reply" if state in ("asked", "nudged") else None
            actions.append({**_direct(base, live, reason, to), "days_left": 0})
            continue
        if state == "wanted":
            st = r.get("draftStatus") or "none"
            if st == "approved" and c.get("channel") == "email":
                actions.append({**base, "action": "send_ask", "kind": "ask", "to": _address(c.get("address")),
                                "reason": "you approved the ask"})
            elif st in ("none",) and drafts < MAX_DRAFTS:
                drafts += 1
                actions.append({**base, "action": "draft_ask", "kind": "ask", "days_left": days_left,
                                "reason": f"ask {c.get('name')} for a referral; applying directly in {days_left} days without one"})
            else:
                actions.append({**base, "action": "wait", "days_left": days_left,
                                "reason": "the ask is waiting for you to approve or send it" if st in ("proposed", "approved") else "you rejected the ask draft"})
            continue
        if state == "asked":
            asked = _when(r.get("askedAt")) or now
            since = (now - asked).days
            nudge_at = asked + timedelta(days=s["nudge_days"]) if s["nudge_days"] else None
            st, kind = r.get("draftStatus") or "none", r.get("draftKind")
            if nudge_at and now >= nudge_at and now < end:
                if kind == "nudge" and st == "approved" and c.get("channel") == "email":
                    actions.append({**base, "action": "send_nudge", "kind": "nudge", "to": _address(c.get("address")),
                                    "days_since_ask": since, "reason": "you approved the follow-up"})
                    continue
                if kind != "nudge" and drafts < MAX_DRAFTS:
                    drafts += 1
                    actions.append({**base, "action": "draft_nudge", "kind": "nudge", "days_since_ask": since, "days_left": days_left,
                                    "reason": f"{since} days since the ask: one gentle follow-up"})
                    continue
            actions.append({**base, "action": "wait", "days_left": days_left, "reason": f"asked {since} days ago"})
            continue
        actions.append({**base, "action": "wait", "days_left": days_left, "reason": f"{state}: waiting"})
    counts: dict[str, int] = {}
    for a in actions:
        counts[a["action"]] = counts.get(a["action"], 0) + 1
    order = {"close": 0, "done": 1, "apply_with_referral": 2, "apply_direct": 3, "send_ask": 4, "send_nudge": 5, "send_after_apply": 5,
             "mark_asked": 6, "mark_nudged": 7, "mark_replied": 8, "draft_ask": 9, "draft_nudge": 10, "wait": 11}
    actions.sort(key=lambda a: (order.get(a["action"], 99), a.get("days_left", 99)))
    return {"actions": actions, "counts": counts, "settings": s}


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
