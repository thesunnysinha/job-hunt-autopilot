#!/usr/bin/env python3
"""Job matching: python3 jobhunt_match.py score|identity|dedupe < input.json

score    {profile, jobs:[...], min_score?}  -> each job gets fit_score (1 to 5), fit_confidence (high|medium|low),
         fit_line (one sentence for the report) and fit_reasons. The score ranks jobs and never overrides the fit gate.
         With min_score set (profile minFitScore), a job below it whose confidence is not low is returned under `below`.
identity {urls:[...]}                       -> listing ids like greenhouse:acme:4012345, or null when the link has none.
dedupe   {jobs:[...], known:[...]}          -> each job is new, same_listing, repost (the same opening posted again),
         separate_opening (same company and title but another listing) or duplicate_in_batch.

Profile fields used: roles, keywords, skill_years, total_exp, max_exp_gap, locations, ctc_min, ctc_expected.
Job fields used: role, description or text, location, remote, exp_min or min_exp, exp_max, salary_max_lpa, link.
Unknown fields lower the confidence instead of the score. Stdlib only.
"""
from __future__ import annotations

import json
import re
import sys
from urllib.parse import parse_qs, urlparse

WEIGHTS = {"role": 0.35, "skills": 0.25, "experience": 0.2, "location": 0.1, "pay": 0.1}
SYN = {"developer": "engineer", "dev": "engineer", "engg": "engineer", "engr": "engineer", "sr": "senior", "jr": "junior",
       "ml": "machine learning", "genai": "generative ai", "gen ai": "generative ai", "swe": "software engineer"}
STOP = {"the", "a", "an", "and", "or", "of", "for", "to", "in", "at", "with", "on", "i", "ii", "iii", "iv", "l1", "l2", "l3"}
LOC_ALIAS = {"bangalore": "bengaluru", "bombay": "mumbai", "gurgaon": "gurugram", "madras": "chennai", "calcutta": "kolkata"}


def _norm(s) -> str:
    s = re.sub(r"[^a-z0-9+#. ]", " ", str(s or "").lower())
    for k, v in SYN.items():
        s = re.sub(rf"\b{re.escape(k)}\b", v, s)
    return re.sub(r"\s+", " ", s).strip()


def _words(s) -> set[str]:
    return {w for w in _norm(s).split() if w not in STOP}


def _list(v) -> list[str]:
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[,\n;]", v) if x.strip()]
    return [str(x).strip() for x in v or [] if str(x).strip()]


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def role_fit(title: str, roles: list[str]):
    if not roles or not title:
        return None, None
    t = _words(title)
    best, which = 0.0, None
    for r in roles:
        rw = _words(r)
        if not rw:
            continue
        if rw <= t:
            score = 1.0
        else:
            score = len(rw & t) / len(rw)
        if score > best:
            best, which = score, r
    return best, which


def skills_fit(text: str, skills: list[str]):
    blob = " " + _norm(text) + " "
    if len(blob) < 200 or not skills:
        return None, []
    hit = [s for s in skills if f" {_norm(s)} " in blob]
    return min(1.0, len(hit) / min(4, len(skills))), hit


def exp_fit(total, lo, hi, gap):
    if total is None or lo is None:
        return None, ""
    hi = hi if hi is not None else lo + 4
    if lo <= total <= hi:
        return 1.0, f"asks {lo:g}+ years, you have {total:g}"
    if total < lo:
        short = lo - total
        return (0.6 if short <= 1 else 0.3 if short <= gap else 0.0), f"asks {lo:g}+ years, you have {total:g}"
    return (0.7 if total - hi <= 3 else 0.4), f"asks up to {hi:g} years, you have {total:g}"


def _loc(s: str) -> str:
    s = _norm(s)
    for k, v in LOC_ALIAS.items():
        s = s.replace(k, v)
    return s


def loc_fit(job: dict, locations: list[str]):
    if job.get("remote"):
        return 1.0, "remote"
    where = _loc(job.get("location") or "")
    if not where or not locations:
        return None, ""
    ok = any(_loc(x) in where or where in _loc(x) for x in locations)
    return (1.0 if ok else 0.0), job.get("location")


def pay_fit(top, ctc_min, ctc_exp):
    if top is None or (ctc_min is None and ctc_exp is None):
        return None, ""
    if ctc_exp is not None and top >= ctc_exp:
        return 1.0, f"pays up to {top:g} LPA"
    if ctc_min is not None and top >= ctc_min:
        return 0.7, f"pays up to {top:g} LPA, under your expected"
    return 0.2, f"pays up to {top:g} LPA, under your minimum"


def score_job(job: dict, p: dict) -> dict:
    roles = _list(p.get("roles"))
    skills = list(dict.fromkeys([*(p.get("skill_years") or {}).keys(), *_list(p.get("keywords"))]))
    parts, reasons = {}, []
    r, which = role_fit(job.get("role", ""), roles)
    parts["role"] = r
    if r is not None:
        reasons.append(f"title matches {which}" if r >= 1 else f"title partly matches {which}" if r >= 0.5 else "title is not one of your target roles")
    s, hit = skills_fit(job.get("description") or job.get("text") or "", skills)
    parts["skills"] = s
    if s is not None:
        reasons.append(f"{len(hit)} of your skills named" + (f": {', '.join(hit[:5])}" if hit else ""))
    e, why = exp_fit(_num(p.get("total_exp")), _num(job.get("exp_min", job.get("min_exp"))), _num(job.get("exp_max")), _num(p.get("max_exp_gap")) or 2)
    parts["experience"] = e
    if why:
        reasons.append(why)
    lf, where = loc_fit(job, _list(p.get("locations")))
    parts["location"] = lf
    if lf is not None:
        reasons.append(f"location {where} fits" if lf else f"location {where} is not in your list")
    pf, why = pay_fit(_num(job.get("salary_max_lpa")), _num(p.get("ctc_min")), _num(p.get("ctc_expected")))
    parts["pay"] = pf
    if why:
        reasons.append(why)
    known = {k: v for k, v in parts.items() if v is not None}
    weight = sum(WEIGHTS[k] for k in known)
    raw = sum(WEIGHTS[k] * v for k, v in known.items()) / weight if weight else 0.5
    score = max(1, min(5, round(1 + 4 * raw)))
    conf = "high" if weight >= 0.8 else "medium" if weight >= 0.5 else "low"
    missing = [k for k in WEIGHTS if k not in known]
    line = f"Fit {score} of 5, {conf} confidence" + (f" ({', '.join(missing)} not shown)" if missing else "")
    return {"fit_score": score, "fit_confidence": conf, "fit_line": line, "fit_reasons": reasons}


def score(d: dict) -> dict:
    p = d.get("profile") or {}
    floor = _num(d.get("min_score"))
    out, below = [], []
    for job in d.get("jobs") or []:
        if not isinstance(job, dict):
            continue
        j = {**job, **score_job(job, p)}
        if floor and j["fit_score"] < floor and j["fit_confidence"] != "low" and not job.get("user_queued"):
            below.append({**j, "reason": f"fit {j['fit_score']} is under your minimum of {floor:g}"})
        else:
            out.append(j)
    out.sort(key=lambda j: (-j["fit_score"], {"high": 0, "medium": 1, "low": 2}[j["fit_confidence"]]))
    return {"jobs": out, "below": below}


# Listing identity -----------------------------------------------------------------------------

def _seg(path: str) -> list[str]:
    return [x for x in path.split("/") if x]


def identity_of(url: str) -> str | None:
    try:
        u = urlparse(str(url).strip())
    except ValueError:
        return None
    host, parts, q = (u.hostname or "").lower(), _seg(u.path), parse_qs(u.query)
    if not host:
        return None
    if host.endswith("greenhouse.io"):
        if "jobs" in parts:
            i = parts.index("jobs")
            if i + 1 < len(parts) and parts[i + 1].isdigit():
                board = parts[i - 1] if i >= 1 else "*"
                return f"greenhouse:{board.lower()}:{parts[i + 1]}"
        if q.get("token"):
            return f"greenhouse:{(q.get('for') or ['*'])[0].lower()}:{q['token'][0]}"
    if q.get("gh_jid") and q["gh_jid"][0].isdigit():
        return f"greenhouse:*:{q['gh_jid'][0]}"
    if host in ("jobs.lever.co", "jobs.eu.lever.co") and len(parts) >= 2:
        return f"lever:{parts[0].lower()}:{parts[1].lower()}"
    if host == "jobs.ashbyhq.com" and len(parts) >= 2:
        return f"ashby:{parts[0].lower()}:{parts[1].lower()}"
    if host == "apply.workable.com" and "j" in parts:
        i = parts.index("j")
        if i + 1 < len(parts):
            return f"workable:{parts[0].lower()}:{parts[i + 1].upper()}"
    if host in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com") and len(parts) >= 2:
        m = re.match(r"(\d{6,})", parts[1])
        if m:
            return f"smartrecruiters:{parts[0].lower()}:{m.group(1)}"
    if host.endswith(".recruitee.com") and len(parts) >= 2 and parts[0] == "o":
        return f"recruitee:{host.split('.')[0]}:{parts[1].lower()}"
    if host.endswith(".keka.com") and "jobdetails" in parts:
        i = parts.index("jobdetails")
        if i + 1 < len(parts):
            return f"keka:{host.split('.')[0]}:{parts[i + 1]}"
    if "myworkdayjobs.com" in host and parts:
        m = re.search(r"_([A-Za-z]*-?\d[\w-]*)$", parts[-1])
        if m:
            return f"workday:{host.split('.')[0]}:{m.group(1).upper()}"
    if host.endswith("linkedin.com"):
        if "view" in parts:
            i = parts.index("view")
            if i + 1 < len(parts):
                m = re.search(r"(\d{6,})$", parts[i + 1])
                if m:
                    return f"linkedin:{m.group(1)}"
        if q.get("currentJobId") and q["currentJobId"][0].isdigit():
            return f"linkedin:{q['currentJobId'][0]}"
    if host.endswith("naukri.com") and parts:
        m = re.search(r"-(\d{9,})$", parts[-1])
        if m:
            return f"naukri:{m.group(1)}"
    if host.endswith("foundit.in") and parts:
        m = re.search(r"-(\d{6,})$", parts[-1])
        if m:
            return f"foundit:{m.group(1)}"
    if host.endswith("hirist.tech") and parts:
        m = re.search(r"-(\d{5,})\.html$", parts[-1])
        if m:
            return f"hirist:{m.group(1)}"
    if host.endswith("instahyre.com") and parts:
        m = re.match(r"job-(\d{4,})", parts[-1]) or re.match(r"job-(\d{4,})", parts[0])
        if m:
            return f"instahyre:{m.group(1)}"
    return None


def identity(d: dict) -> dict:
    urls = [u for u in d.get("urls") or [] if isinstance(u, str)][:500]
    return {"ids": {u: identity_of(u) for u in urls}}


# Reposts -------------------------------------------------------------------------------------

def _shingles(text: str) -> set[str]:
    w = _norm(text).split()
    return {" ".join(w[i:i + 3]) for i in range(max(0, len(w) - 2))}


def _similar(a: str, b: str) -> float | None:
    x, y = _shingles(a), _shingles(b)
    if len(x) < 20 or len(y) < 20:
        return None
    return len(x & y) / len(x | y)


def _key(j: dict) -> str:
    def clean(v) -> str:
        return " ".join(w.strip(".") for w in _norm(v).split() if w.strip("."))
    return f"{clean(j.get('company'))}|{clean(j.get('role'))}"


def _lid(j: dict) -> str | None:
    return j.get("listing_id") or j.get("listingId") or (identity_of(j["link"]) if j.get("link") else None)


def _same_id(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    if a == b:
        return True
    pa, pb = a.split(":"), b.split(":")
    return len(pa) == len(pb) == 3 and pa[0] == pb[0] and pa[2] == pb[2] and "*" in (pa[1], pb[1])


def dedupe(d: dict) -> dict:
    known = [k for k in d.get("known") or [] if isinstance(k, dict)]
    seen: list[dict] = []
    out = []
    for job in d.get("jobs") or []:
        if not isinstance(job, dict):
            continue
        lid, key, text = _lid(job), _key(job), job.get("description") or job.get("text") or ""
        verdict, ref, sim = "new", None, None
        for k in seen:
            if _same_id(lid, k["lid"]) or (k["key"] == key and (_similar(text, k["text"]) or 0) >= 0.85):
                verdict, ref = "duplicate_in_batch", k["link"]
                break
        if verdict == "new":
            for k in known:
                klid = _lid(k)
                if _same_id(lid, klid):
                    verdict, ref = "same_listing", k.get("id") or k.get("link")
                    break
                if _key(k) == key:
                    sim = _similar(text, k.get("description") or k.get("text") or "")
                    if lid and klid and not _same_id(lid, klid) and (sim is None or sim < 0.85):
                        verdict, ref = "separate_opening", k.get("id") or k.get("link")
                    else:
                        verdict, ref = "repost", k.get("id") or k.get("link")
                        break
        seen.append({"lid": lid, "key": key, "text": text, "link": job.get("link")})
        out.append({**job, "listing_id": lid, "dedupe": verdict, "dedupe_ref": ref,
                    **({"similarity": round(sim, 2)} if sim is not None else {})})
    return {"jobs": out, "counts": {v: sum(1 for j in out if j["dedupe"] == v) for v in
                                    ("new", "same_listing", "repost", "separate_opening", "duplicate_in_batch")}}


COMMANDS = {"score": score, "identity": identity, "dedupe": dedupe}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in COMMANDS:
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_match.py score|identity|dedupe"]}))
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
