#!/usr/bin/env python3
"""Hunt insights: python3 jobhunt_insights.py scorecard|funnel|all < input.json

Input: {now, days, applications: [...], runs: [...], inbox: [...]}
  days  look-back window in days (default 30; 0 = everything)

scorecard  per job site: attempts (applied, blocked, failed, resolved), applied, success rate, median minutes per
           application and the most common block reason. Minutes come from each application's startedAt and
           finishedAt; without those, from the lanes' run time divided by what they applied (marked estimated).
funnel     applied -> replied -> interview -> offer, grouped by site, by origin (queue, mail lead, platform search, company invite,
           crawler, feed, explorer, when recorded) and by fit score. A reply is mail from that company after the
           application date that a person wrote or that carries an outcome (interview, assessment, recruiter
           message, follow-up request, offer, rejection), or a rejection recorded on the application.
all        both, plus `as_of`, ready to save as the panel's insights/main document.

Groups with fewer than 5 applications are marked `small` so nobody drops a source on two data points. Stdlib only.
"""
from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobhunt_followups import _same_company, _when  # noqa: E402

ATTEMPT = {"applied", "blocked", "failed", "resolved"}
REPLY = {"interview_invite", "assessment", "recruiter_message", "followup_needed", "offer", "rejection"}
SMALL = 5


def _window(d: dict):
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    try:
        days = int(d.get("days", 30))
    except (TypeError, ValueError):
        days = 30
    return now, (now - timedelta(days=days) if days > 0 else None)


def _apps(d: dict) -> list[dict]:
    _, since = _window(d)
    out = []
    for a in d.get("applications") or []:
        if not isinstance(a, dict):
            continue
        when = _when(a.get("appliedAt") or a.get("date") or a.get("startedAt"))
        if since and (not when or when < since):
            continue
        out.append({**a, "_when": when})
    return out


def _reason(a: dict) -> str:
    kind = str(a.get("blockedKind") or "").strip()
    if kind:
        return kind.lower()
    r = str(a.get("reason") or "").strip().rstrip(".").lower()
    return r[:60] if r else "no reason recorded"


def scorecard(d: dict) -> dict:
    _, since = _window(d)
    apps = _apps(d)
    seconds = defaultdict(float)
    lane_applied = Counter()
    for r in d.get("runs") or []:
        if not isinstance(r, dict):
            continue
        started = _when(r.get("startedAt"))
        if since and (not started or started < since):
            continue
        for lane in r.get("lanes") or []:
            if isinstance(lane, dict) and lane.get("platform"):
                seconds[lane["platform"]] += float(lane.get("seconds") or 0)
                n = lane.get("applied")
                lane_applied[lane["platform"]] += len(n) if isinstance(n, list) else int(n or 0)
    rows = []
    for site in sorted({a.get("platform") or "Unknown" for a in apps} | set(seconds)):
        mine = [a for a in apps if (a.get("platform") or "Unknown") == site]
        tried = [a for a in mine if a.get("status") in ATTEMPT]
        applied = [a for a in mine if a.get("status") == "applied"]
        stuck = Counter(_reason(a) for a in mine if a.get("status") in ("blocked", "failed"))
        spans = []
        for a in applied:
            s, f = _when(a.get("startedAt")), _when(a.get("finishedAt"))
            if s and f and f > s:
                spans.append((f - s).total_seconds() / 60)
        minutes, estimated = None, False
        if spans:
            minutes = round(median(spans), 1)
        elif seconds[site] and lane_applied[site]:
            minutes, estimated = round(seconds[site] / 60 / lane_applied[site], 1), True
        top = stuck.most_common(1)
        rows.append({"platform": site, "attempts": len(tried), "applied": len(applied),
                     "blocked": sum(1 for a in mine if a.get("status") in ("blocked", "resolved")),
                     "failed": sum(1 for a in mine if a.get("status") == "failed"),
                     "skipped": sum(1 for a in mine if a.get("status") == "skipped"),
                     "success_rate": round(len(applied) / len(tried), 2) if tried else None,
                     "minutes_per_application": minutes, "minutes_estimated": estimated,
                     "top_block_reason": top[0][0] if top else None, "top_block_count": top[0][1] if top else 0,
                     "small": len(tried) < SMALL})
    rows.sort(key=lambda r: (-(r["attempts"]), r["platform"]))
    return {"sites": rows}


def _outcomes(a: dict, inbox: list[dict]) -> dict:
    after = a["_when"]
    mail = [m for m in inbox if _same_company(m.get("company"), a.get("company"))
            and (not after or (_when(m.get("receivedAt")) or after) >= after)]
    cats = {m.get("category") for m in mail}
    rejected = bool(a.get("rejected")) or a.get("status") == "rejected" or "rejection" in cats
    return {"replied": bool(cats & REPLY) or rejected, "interview": bool(cats & {"interview_invite"}), "offer": "offer" in cats}


def _group(apps: list[dict], key) -> list[dict]:
    buckets: dict[str, list[dict]] = defaultdict(list)
    for a in apps:
        buckets[key(a)].append(a)
    rows = []
    for name, items in buckets.items():
        n = len(items)
        rep = sum(1 for a in items if a["_o"]["replied"])
        rows.append({"group": name, "applied": n, "replied": rep,
                     "interview": sum(1 for a in items if a["_o"]["interview"]),
                     "offer": sum(1 for a in items if a["_o"]["offer"]),
                     "reply_rate": round(rep / n, 2) if n else None, "small": n < SMALL})
    rows.sort(key=lambda r: (-r["applied"], r["group"]))
    return rows


def funnel(d: dict) -> dict:
    inbox = [m for m in d.get("inbox") or [] if isinstance(m, dict)]
    apps = [a for a in _apps(d) if a.get("status") in ("applied", "rejected")]
    for a in apps:
        a["_o"] = _outcomes(a, inbox)
    fit = lambda a: f"fit {a['fitScore']}" if str(a.get("fitScore") or "") in {"1", "2", "3", "4", "5"} else "not scored"
    return {"by_site": _group(apps, lambda a: a.get("platform") or "Unknown"),
            "by_origin": _group([a for a in apps if a.get("origin")], lambda a: a["origin"]),
            "by_fit": sorted(_group(apps, fit), key=lambda r: r["group"], reverse=True),
            "totals": {"applied": len(apps), "replied": sum(1 for a in apps if a["_o"]["replied"]),
                       "interview": sum(1 for a in apps if a["_o"]["interview"]),
                       "offer": sum(1 for a in apps if a["_o"]["offer"])}}


def everything(d: dict) -> dict:
    now, _ = _window(d)
    return {"as_of": now.isoformat(), "days": d.get("days", 30), **scorecard(d), "funnel": funnel(d)}


COMMANDS = {"scorecard": scorecard, "funnel": funnel, "all": everything}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in COMMANDS:
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_insights.py scorecard|funnel|all"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(COMMANDS[argv[1]](d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
