#!/usr/bin/env python3
"""Follow-ups after silence: python3 jobhunt_followups.py due < input.json

Input: {now, days, max, max_age_days, applications: [...], inbox: [...]}
  now           ISO time of the run
  days          profile followUpDays: days with no reply before a follow-up is due (default 7; 0 turns follow-ups off)
  max           most follow-ups to draft in one run (default 5)
  max_age_days  applications older than this get none (default 30)
  applications  panel applications: id, company, role, status, appliedAt or date, followUp
  inbox         panel inbox docs: threadId, from, fromName, company, category, receivedAt, draftStatus

An application is due when it is `applied`, has no follow-up yet, is `days` or more old, and no real reply or outcome
(interview, assessment, offer, rejection, recruiter message, follow-up request) came from that company since. A
follow-up is a reply in an existing thread from a real person at that company, so the reply gate's rule (only the
original sender, same thread) still holds. Without such a thread the application is listed under `no_contact` and
nothing is drafted. A thread that already holds a draft waiting for the user is listed under `waiting`.

Output: {off, due: [...], no_contact: [...], waiting: [...]}. Stdlib only. This script drafts and sends nothing.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone

OUTCOME = {"interview_invite", "assessment", "offer", "rejection", "recruiter_message", "followup_needed", "opportunity"}
AUTOMATED = re.compile(r"(^|[._+-])(no-?reply|do-?not-?reply|notifications?|alerts?|mailer-daemon|jobs-noreply|talent-noreply|careers-noreply|bounce)([._+-]|@)", re.I)
# Hiring systems and job boards mail from their own domains; a follow-up there reaches no person.
SYSTEM_DOMAINS = ("greenhouse.io", "greenhouse-mail.io", "lever.co", "ashbyhq.com", "myworkday.com", "workablemail.com",
                  "smartrecruiters.com", "icims.com", "bamboohr.com", "recruitee.com", "keka.com", "darwinbox.in",
                  "zohorecruit.com", "linkedin.com", "naukri.com", "foundit.in", "instahyre.com", "hirist.tech", "cutshort.io",
                  "indeed.com", "wellfound.com")
SUFFIX = re.compile(r"\b(private|pvt|ltd|limited|inc|llc|llp|technologies|technology|tech|labs|software|solutions|services|india|global|corp|corporation|co)\b")


def _when(v) -> datetime | None:
    if not v:
        return None
    s = str(v).strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(s if "T" in s or " " in s else s + "T00:00:00+00:00")
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _company(s) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", str(s or "").lower())
    return re.sub(r"\s+", " ", SUFFIX.sub(" ", s)).strip()


def _same_company(a, b) -> bool:
    x, y = _company(a), _company(b)
    if not x or not y:
        return False
    return x == y or (min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x)))


def _address(s) -> str:
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", str(s or ""))
    return m.group(0).lower() if m else ""


def is_person(sender) -> bool:
    addr = _address(sender)
    if not addr or AUTOMATED.search(addr):
        return False
    domain = addr.rsplit("@", 1)[1]
    return not any(domain == d or domain.endswith("." + d) for d in SYSTEM_DOMAINS)


def due(d: dict) -> dict:
    days = d.get("days", 7)
    try:
        days = int(days)
    except (TypeError, ValueError):
        days = 7
    if days <= 0:
        return {"off": True, "due": [], "no_contact": [], "waiting": []}
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    limit = int(d.get("max") or 5)
    max_age = int(d.get("max_age_days") or 30)
    inbox = [m for m in d.get("inbox") or [] if isinstance(m, dict)]
    out = {"off": False, "due": [], "no_contact": [], "waiting": []}
    for a in d.get("applications") or []:
        if not isinstance(a, dict) or a.get("status") != "applied" or a.get("followUp"):
            continue
        applied = _when(a.get("appliedAt") or a.get("date"))
        if not applied:
            continue
        age = (now - applied).days
        if age < days or age > max_age:
            continue
        mail = [m for m in inbox if _same_company(m.get("company"), a.get("company"))]
        heard = [m for m in mail if m.get("category") in OUTCOME and (_when(m.get("receivedAt")) or applied) >= applied]
        if heard:
            continue
        people = sorted((m for m in mail if is_person(m.get("from")) and m.get("threadId")),
                        key=lambda m: _when(m.get("receivedAt")) or applied, reverse=True)
        item = {"application_id": a.get("id"), "company": a.get("company"), "role": a.get("role"),
                "applied_at": applied.date().isoformat(), "days_since": age}
        if not people:
            out["no_contact"].append({**item, "reason": "no mail from a person at this company to reply to"})
            continue
        t = people[0]
        if t.get("draftStatus") in ("proposed", "approved"):
            out["waiting"].append({**item, "thread_id": t["threadId"], "reason": "this thread already has a draft waiting for you"})
            continue
        out["due"].append({**item, "thread_id": t["threadId"], "to": _address(t.get("from")), "from_name": t.get("fromName") or ""})
    out["due"].sort(key=lambda x: -x["days_since"])
    out["due"] = out["due"][:limit]
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] != "due":
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_followups.py due"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(due(d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
