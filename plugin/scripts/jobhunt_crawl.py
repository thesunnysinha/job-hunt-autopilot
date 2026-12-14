#!/usr/bin/env python3
"""Job crawl planner: python3 jobhunt_crawl.py <plan|dedupe> < input.json

Pure standard library. `plan` turns roles, keywords and locations into a rotating batch of web search
queries across ATS career pages, company career pages and job boards, skipping queries run recently.
`dedupe` canonicalizes search results into candidate job links and drops what cannot or should not be used.
It makes no network calls: the job-crawler agent runs the searches.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

ATS_SITES = {
    "greenhouse": ["boards.greenhouse.io", "job-boards.greenhouse.io"],
    "lever": ["jobs.lever.co"],
    "ashby": ["jobs.ashbyhq.com"],
    "workable": ["apply.workable.com"],
    "workday": ["myworkdayjobs.com"],
    "smartrecruiters": ["jobs.smartrecruiters.com"],
    "icims": ["icims.com"],
    "pyjamahr": ["pyjamahr.com"],
}
BOARD_SITES = ["wellfound.com/jobs", "cutshort.io", "instahyre.com", "hirist.com", "foundit.in", "naukri.com"]
SHORTENERS = {"bit.ly", "t.co", "tinyurl.com", "goo.gl", "ow.ly", "is.gd", "buff.ly", "lnkd.in", "rb.gy", "cutt.ly"}
TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gclid", "fbclid", "ref", "src", "source", "trk", "trackingid"}
LISTING_TAIL = re.compile(r"/(jobs?|careers?|openings|positions|search|results)/?$", re.I)


def _h(s: str) -> str:
    return hashlib.sha1(s.lower().encode()).hexdigest()[:10]


def _parse(ts: str | None) -> datetime | None:
    try:
        d = datetime.fromisoformat((ts or "").replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def build_queries(d: dict) -> list[dict]:
    roles = [r for r in d.get("roles", []) if r] or d.get("keywords", [])[:3]
    kws = [k for k in d.get("keywords", []) if k]
    locs = [x for x in d.get("locations", []) if x] or ["India"]
    avoid = {a.lower() for a in d.get("avoid_ats", [])}
    out: list[dict] = []

    def add(kind: str, site: str, q: str) -> None:
        out.append({"id": _h(q), "kind": kind, "site": site, "q": q})

    for role in roles:
        for loc in locs:
            for ats, hosts in ATS_SITES.items():
                if ats in avoid:
                    continue
                for host in hosts[:1]:
                    add("ats", ats, f'"{role}" "{loc}" site:{host}')
            add("careers", "company", f'"{role}" {loc} careers "apply now" -site:linkedin.com -site:indeed.com')
            add("general", "web", f'"{role}" hiring {loc} "apply" this week')
            for b in BOARD_SITES:
                add("board", b.split("/")[0], f'"{role}" {loc} site:{b}')
    for kw in kws:
        for loc in locs[:2]:
            add("general", "web", f'{kw} jobs {loc} "apply"')
            add("careers", "company", f'{kw} {loc} careers openings -site:linkedin.com')
    seen_ids: set[str] = set()
    uniq = []
    for q in out:
        if q["id"] not in seen_ids:
            seen_ids.add(q["id"])
            uniq.append(q)
    return uniq


def plan(d: dict) -> dict:
    now = _parse(d.get("now")) or datetime.now(timezone.utc)
    cool = timedelta(days=int(d.get("cooldown_days", 2)))
    limit = max(1, min(int(d.get("max_queries", 12)), 60))
    seen = d.get("seen", {}) or {}
    qs = build_queries(d)
    ready, cooling = [], 0
    for q in qs:
        s = seen.get(q["id"]) or {}
        last = _parse(s.get("lastRunAt"))
        if last and now - last < cool:
            cooling += 1
            continue
        q = {**q, "lastRunAt": s.get("lastRunAt", ""), "found": int(s.get("found", 0))}
        ready.append(q)
    # never run first, then least recently run, then highest past yield, stable tie break
    ready.sort(key=lambda q: (bool(q["lastRunAt"]), q["lastRunAt"], -q["found"], q["id"]))
    return {"queries": ready[:limit], "total_combinations": len(qs), "cooling_down": cooling, "remaining": max(0, len(ready) - limit)}


def canonical(url: str) -> str:
    p = urlparse(url.strip())
    q = urlencode([(k, v) for k, v in parse_qsl(p.query) if k.lower() not in TRACKING])
    path = p.path.rstrip("/") or "/"
    return urlunparse((p.scheme.lower(), p.netloc.lower(), path, "", q, ""))


def ats_of(host: str) -> str | None:
    h = host.lower()
    for name, hosts in ATS_SITES.items():
        if any(h == x or h.endswith("." + x) or h.endswith(x) for x in hosts):
            return name
    return None


def dedupe(d: dict) -> dict:
    known = {canonical(u) for u in d.get("known_urls", []) if u}
    avoid = {a.lower() for a in d.get("avoid_ats", [])}
    keep, drop, seen = [], [], set()
    for r in d.get("results", []):
        u = (r.get("url") or "").strip()
        p = urlparse(u)
        if p.scheme != "https" or not p.netloc:
            drop.append({"url": u, "reason": "not an https link"})
            continue
        host = p.netloc.lower().split(":")[0]
        if host in SHORTENERS:
            drop.append({"url": u, "reason": "shortened link"})
            continue
        if re.fullmatch(r"[\d.]+|\[[0-9a-f:]+\]", host):
            drop.append({"url": u, "reason": "IP address host"})
            continue
        c = canonical(u)
        if c in known or c in seen:
            drop.append({"url": u, "reason": "already known"})
            continue
        ats = ats_of(host)
        if ats and ats in avoid:
            drop.append({"url": u, "reason": f"{ats} is on the avoid list"})
            continue
        depth = len([s for s in p.path.split("/") if s])
        if (LISTING_TAIL.search(p.path) and not p.query) or (ats and depth < 2):
            drop.append({"url": u, "reason": "a listing page, not one job"})
            continue
        seen.add(c)
        kind = "ats" if ats else ("board" if any(host.endswith(b.split("/")[0]) for b in BOARD_SITES) else "company_or_other")
        keep.append({"url": u, "canonical": c, "host": host, "ats": ats, "kind": kind, "title": r.get("title", ""), "snippet": r.get("snippet", "")})
    return {"jobs": keep, "dropped": drop}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("plan", "dedupe"):
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_crawl.py plan|dedupe"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(plan(d) if argv[1] == "plan" else dedupe(d)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
