#!/usr/bin/env python3
"""Direct job board feeds: python3 jobhunt_feeds.py <boards|plan|fetch> < input.json

Pure standard library. Reads the public, no-sign-in job APIs that applicant tracking systems publish for
their customers' career pages, so a company's open jobs come straight from its own board instead of
through web searches.

- `boards`: turns links (crawler finds, the user's `targetCompanies`, applications) into board entries
  `{key, ats, slug, origin, company_id, board_url}`. No network.
- `plan`: the requests `fetch` would make for the given boards. No network.
- `fetch`: reads the boards (oldest-read first, up to `max_boards`), keeps jobs whose title matches the
  roles or keywords and whose location fits, drops known links, avoided ATSs and old postings, and returns
  jobs in the job-crawler's format with `source: "feed"`, plus per-board results to save in `crawl/main`.

Supported: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, and the India-heavy Keka,
Darwinbox and Zoho Recruit. Endpoints and response shapes are adapted from career-ops
(career-ops-hq/career-ops, MIT, see THIRD_PARTY_NOTICES.md). Only public JSON or the board's own public page
is read; nothing behind a sign-in. One request at a time, a short pause between requests, and an ATS that
answers 403 or 429 is left alone for the rest of the run.
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlsplit

import jobhunt_posting

USER_AGENT = "job-hunt-autopilot-feeds (+https://github.com/thesunnysinha/job-hunt-autopilot)"
TIMEOUT = 15.0
MAX_BYTES = 8_000_000
PAUSE = 0.5
DESC_CHARS = 4000
SLUG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$")
GH_HOSTS = ("boards.greenhouse.io", "job-boards.greenhouse.io")
KEKA_ID = re.compile(r"/ats/documents/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/careerportal/", re.I)
DARWIN_HOST = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.darwinbox\.(?:in|com)$")
DARWIN_PATH = re.compile(r"^/ms/candidatev2/([a-z0-9_-]+)/careers(?:/|$)", re.I)
ZOHO_HOST = re.compile(r"^([a-z0-9][a-z0-9-]*)\.zohorecruit\.(?:com|ca|eu|in|com\.au|jp|sa|com\.cn)$")
SUB_TENANT = re.compile(r"^([a-z0-9][a-z0-9-]*)\.(recruitee|keka)\.com$")
RESERVED = {"www", "app", "api", "help", "support", "blog", "careers", "jobs", "login", "auth"}
DARWIN_PAGE = 50
MAX_PAGES = 5


# ---------- board identity (no network) ----------

def _first_segment(path: str) -> str:
    seg = [s for s in path.split("/") if s]
    return seg[0] if seg else ""


def board_of(url: str) -> dict | None:
    """The board a link belongs to, or None when it is not a supported ATS board or job link."""
    try:
        p = urlsplit(url.strip())
    except ValueError:
        return None
    if p.scheme != "https" or not p.hostname:
        return None
    host = p.hostname.lower()
    seg = _first_segment(p.path)
    if host in GH_HOSTS:
        if seg == "embed":
            m = re.search(r"(?:^|&)for=([^&]+)", p.query)
            seg = m.group(1) if m else ""
        return _mk("greenhouse", slug=seg) if SLUG.match(seg or "") else None
    if host in ("jobs.lever.co", "jobs.eu.lever.co"):
        return _mk("lever", slug=seg, region="eu" if ".eu." in host else "") if SLUG.match(seg or "") else None
    if host == "jobs.ashbyhq.com":
        return _mk("ashby", slug=seg) if SLUG.match(seg or "") else None
    if host == "apply.workable.com":
        return _mk("workable", slug=seg) if SLUG.match(seg or "") and seg not in ("api", "oops") else None
    if host in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com"):
        return _mk("smartrecruiters", slug=seg) if SLUG.match(seg or "") else None
    m = SUB_TENANT.match(host)
    if m and m.group(1) not in RESERVED:
        return _mk(m.group(2), slug=m.group(1), origin=f"https://{host}")
    if DARWIN_HOST.match(host) and host.split(".")[0] not in RESERVED:
        dm = DARWIN_PATH.match(p.path)
        return _mk("darwinbox", slug=host.split(".")[0], origin=f"https://{host}", company_id=dm.group(1)) if dm else None
    zm = ZOHO_HOST.match(host)
    if zm and zm.group(1) not in RESERVED:
        return _mk("zohorecruit", slug=zm.group(1), origin=f"https://{host}")
    return None


def _mk(ats: str, slug: str, origin: str = "", company_id: str = "", region: str = "") -> dict:
    board_url = {
        "greenhouse": f"https://job-boards.greenhouse.io/{slug}",
        "lever": f"https://jobs{'.eu' if region else ''}.lever.co/{slug}",
        "ashby": f"https://jobs.ashbyhq.com/{slug}",
        "workable": f"https://apply.workable.com/{slug}",
        "smartrecruiters": f"https://jobs.smartrecruiters.com/{slug}",
        "recruitee": origin,
        "keka": f"{origin}/careers",
        "darwinbox": f"{origin}/ms/candidatev2/{company_id}/careers/allJobs",
        "zohorecruit": f"{origin}/jobs/Careers",
    }[ats]
    key = f"{ats}:{slug.lower()}" + (f":{company_id.lower()}" if company_id else "") + (":eu" if region else "")
    out = {"key": key, "ats": ats, "slug": slug, "board_url": board_url}
    if origin:
        out["origin"] = origin
    if company_id:
        out["company_id"] = company_id
    if region:
        out["region"] = region
    return out


def _split_links(v) -> list[str]:
    if isinstance(v, str):
        return [x for x in re.split(r"[\s,;]+", v) if x]
    return [x for x in (v or []) if isinstance(x, str)]


def boards(d: dict) -> dict:
    seen, out, unsupported = set(), [], []
    for u in _split_links(d.get("urls")) + _split_links(d.get("target_companies")):
        b = board_of(u)
        if not b:
            if u.startswith("https://"):
                unsupported.append(u)
            continue
        if b["key"] not in seen:
            seen.add(b["key"])
            out.append(b)
    return {"boards": out, "unsupported": unsupported[:50]}


# ---------- requests (no network) ----------

def requests_for(b: dict, page: int = 1) -> dict | None:
    ats, slug = b.get("ats"), quote(str(b.get("slug", "")), safe="")
    if ats == "greenhouse":
        return {"method": "GET", "url": f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"}
    if ats == "lever":
        host = "api.eu.lever.co" if b.get("region") == "eu" else "api.lever.co"
        return {"method": "GET", "url": f"https://{host}/v0/postings/{slug}?mode=json"}
    if ats == "ashby":
        return {"method": "GET", "url": f"https://api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true"}
    if ats == "workable":
        return {"method": "GET", "url": f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true"}
    if ats == "smartrecruiters":
        return {"method": "GET", "url": f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=100&offset={(page - 1) * 100}&status=PUBLIC"}
    origin = _safe_origin(b)
    if not origin:
        return None
    if ats == "recruitee":
        return {"method": "GET", "url": f"{origin}/api/offers/"}
    if ats == "keka":
        return {"method": "GET", "url": f"{origin}/careers"}
    if ats == "darwinbox":
        cid = str(b.get("company_id", ""))
        if not re.fullmatch(r"[A-Za-z0-9_-]+", cid):
            return None
        return {"method": "POST", "url": f"{origin}/ms/candidateapi/job/alljobs?companyId={cid}",
                "body": {"companyId": cid, "page": page, "sort_option": "new", "limit": DARWIN_PAGE}}
    if ats == "zohorecruit":
        return {"method": "GET", "url": f"{origin}/jobs/Careers"}
    return None


def _safe_origin(b: dict) -> str:
    """Rebuild the tenant origin from its host only, and only for the vendor's own domain."""
    host = (urlsplit(str(b.get("origin", ""))).hostname or "").lower()
    ok = {
        "recruitee": host.endswith(".recruitee.com"),
        "keka": host.endswith(".keka.com"),
        "darwinbox": bool(DARWIN_HOST.match(host)),
        "zohorecruit": bool(ZOHO_HOST.match(host)),
    }.get(b.get("ats"), False)
    return f"https://{host}" if ok and host.split(".")[0] not in RESERVED else ""


def plan(d: dict) -> dict:
    out = []
    for b in d.get("boards", []):
        r = requests_for(b)
        out.append({"key": b.get("key"), "request": r})
    return {"plans": out}


# ---------- parsers (pure) ----------

def _text(v) -> str:
    if not isinstance(v, str):
        return ""
    s = html.unescape(v)
    s = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    return re.sub(r"\n\s*\n+", "\n", s).strip()


def _iso(v) -> str | None:
    if v is None or v == "":
        return None
    try:
        if isinstance(v, (int, float)):
            n = float(v)
            n = n / 1000 if n > 1e11 else n
            return datetime.fromtimestamp(n, tz=timezone.utc).strftime("%Y-%m-%d")
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d.strftime("%Y-%m-%d")
    except (ValueError, OSError, OverflowError):
        m = re.match(r"(\d{4}-\d{2}-\d{2})", str(v))
        return m.group(1) if m else None


def _desc(v) -> tuple[str, dict | None]:
    """The posting text with hidden HTML and invisible characters removed, and the guard's verdict."""
    if not isinstance(v, str) or not v.strip():
        return "", None
    raw = html.unescape(v) if "&lt;" in v else v
    g = jobhunt_posting.clean({"html": raw} if re.search(r"<[a-zA-Z/!]", raw) else {"text": raw})
    return g["text"], {"verdict": g["verdict"], "labels": g["labels"]}


def _job(b, company, title, link, location="", remote=None, posted=None, description=""):
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    if not title or not isinstance(link, str) or not link.startswith("https://"):
        return None
    text, check = _desc(description)
    job = {
        "company": company or _company_name(b), "role": title, "location": (location or "").strip() or None,
        "exp_min": None, "exp_max": None, "salary_max_lpa": None, "remote": remote, "ats": b["ats"],
        "apply_mode": "external", "link": link, "posted": posted, "source": "feed", "board": b["key"],
        "description": text[:DESC_CHARS],
    }
    if check:
        job["posting_check"] = check
    return job


def _company_name(b) -> str:
    if b.get("company"):
        return b["company"]
    return re.sub(r"[-_.]+", " ", str(b.get("slug", ""))).strip().title()


def parse_greenhouse(data, b):
    out = []
    for r in (data or {}).get("jobs", []) if isinstance(data, dict) else []:
        loc = (r.get("location") or {}).get("name", "") if isinstance(r.get("location"), dict) else ""
        out.append(_job(b, None, r.get("title"), r.get("absolute_url"), loc, "remote" in loc.lower() or None,
                        _iso(r.get("first_published") or r.get("updated_at")), r.get("content")))
    return [j for j in out if j]


def parse_lever(data, b):
    out = []
    for r in data if isinstance(data, list) else []:
        cat = r.get("categories") or {}
        locs = cat.get("allLocations") or ([cat.get("location")] if cat.get("location") else [])
        loc = "; ".join(x for x in locs if isinstance(x, str))
        wt = str(r.get("workplaceType") or "").lower()
        out.append(_job(b, None, r.get("text"), r.get("hostedUrl"), loc, True if wt == "remote" else None,
                        _iso(r.get("createdAt")), r.get("descriptionPlain") or r.get("description")))
    return [j for j in out if j]


def parse_ashby(data, b):
    out = []
    for r in (data or {}).get("jobs", []) if isinstance(data, dict) else []:
        if r.get("isListed") is False:
            continue
        locs = [r.get("location")] + [s.get("location") for s in r.get("secondaryLocations") or [] if isinstance(s, dict)]
        loc = "; ".join(x for x in locs if isinstance(x, str) and x)
        remote = True if (r.get("isRemote") or str(r.get("workplaceType") or "").lower() == "remote") else None
        out.append(_job(b, None, r.get("title"), r.get("jobUrl"), loc, remote, _iso(r.get("publishedAt")),
                        r.get("descriptionPlain") or r.get("descriptionHtml")))
    return [j for j in out if j]


def parse_workable(data, b):
    out, seen = [], set()
    if not isinstance(data, dict):
        return out
    company = data.get("name") or None
    for r in data.get("jobs", []):
        link = r.get("shortlink") or r.get("url")
        if link in seen:
            continue
        seen.add(link)
        loc = ", ".join(x for x in (r.get("city"), r.get("state"), r.get("country")) if x)
        out.append(_job(b, company, r.get("title"), link, loc, True if r.get("telecommuting") else None,
                        _iso(r.get("published_on") or r.get("created_at")), r.get("description")))
    return [j for j in out if j]


def parse_smartrecruiters(data, b):
    out = []
    for r in (data or {}).get("content", []) if isinstance(data, dict) else []:
        loc = r.get("location") or {}
        pid = str(r.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", pid):
            continue
        company = (r.get("company") or {}).get("name") if isinstance(r.get("company"), dict) else None
        out.append(_job(b, company, r.get("name"), f"https://jobs.smartrecruiters.com/{quote(b['slug'], safe='')}/{pid}",
                        loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), loc.get("country")) if x),
                        True if loc.get("remote") else None, _iso(r.get("releasedDate"))))
    return [j for j in out if j]


def parse_recruitee(data, b):
    out = []
    for r in (data or {}).get("offers", []) if isinstance(data, dict) else []:
        title = str(r.get("title") or "")
        if "(sample)" in title.lower():
            continue
        loc = r.get("location") or ", ".join(x for x in (r.get("city"), r.get("country")) if x)
        out.append(_job(b, r.get("company_name"), title, r.get("careers_url") or r.get("url"), loc,
                        True if r.get("remote") else None, _iso(r.get("published_at") or r.get("created_at")),
                        r.get("description")))
    return [j for j in out if j]


def keka_identifier(page: str) -> str | None:
    m = KEKA_ID.search(page or "")
    return m.group(1).lower() if m else None


def parse_keka(data, b):
    out, origin = [], _safe_origin(b)
    for r in data if isinstance(data, list) else []:
        rid = str(r.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", rid):
            continue
        locs = []
        for l in r.get("jobLocations") or []:
            if isinstance(l, dict):
                lab = ", ".join(x for x in (l.get("city"), l.get("countryName")) if x) or l.get("name") or ""
                if lab and lab not in locs:
                    locs.append(lab)
        out.append(_job(b, None, r.get("title"), f"{origin}/careers/jobdetails/{rid}", "; ".join(locs), None,
                        _iso(r.get("publishedOn")), r.get("description")))
    return [j for j in out if j]


def parse_darwinbox(data, b):
    if not isinstance(data, dict) or data.get("status") != "success" or not isinstance(data.get("data"), list):
        raise ValueError("unexpected Darwinbox response")
    out, origin, cid = [], _safe_origin(b), b.get("company_id", "")
    for r in data["data"]:
        rid = str(r.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", rid):
            continue
        tips = r.get("tool_tip_locations") if isinstance(r.get("tool_tip_locations"), list) else [r.get("locations")]
        loc = "; ".join(_text(x) for x in tips if isinstance(x, str) and x)
        posted = _iso(r.get("posted_on")) if isinstance(r.get("posted_on"), (int, float)) and r.get("posted_on") > 0 else _iso(r.get("created_on"))
        out.append(_job(b, None, _text(r.get("title")), f"{origin}/ms/candidatev2/{cid}/careers/jobDetails/{rid}", loc, None,
                        posted, r.get("jd")))
    return [j for j in out if j]


def zoho_records(page: str) -> list:
    for tag in re.findall(r"<input\b(?:[^>\"']|\"[^\"]*\"|'[^']*')*>", page or "", flags=re.I):
        if re.search(r"\bid\s*=\s*[\"']jobs[\"']", tag, flags=re.I):
            m = re.search(r"\bvalue\s*=\s*\"([^\"]*)\"|\bvalue\s*=\s*'([^']*)'", tag, flags=re.I)
            if not m:
                return []
            data = json.loads(html.unescape(m.group(1) if m.group(1) is not None else m.group(2)))
            if not isinstance(data, list):
                raise ValueError("Zoho jobs value is not a list")
            return data
    raise ValueError("no jobs list on the Zoho Recruit page")


def parse_zohorecruit(page, b):
    out, origin = [], _safe_origin(b)
    for r in zoho_records(page):
        if not isinstance(r, dict) or r.get("Is_Locked") is True or r.get("Publish") is False:
            continue
        rid = str(r.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]+", rid):
            continue
        loc = ", ".join(x for x in (r.get("City"), r.get("State"), r.get("Country")) if isinstance(x, str) and x)
        out.append(_job(b, None, r.get("Posting_Title") or r.get("Job_Opening_Name"), f"{origin}/jobs/Careers/{rid}", loc,
                        True if r.get("Remote_Job") is True else None, _iso(r.get("Date_Opened")), r.get("Job_Description")))
    return [j for j in out if j]


PARSERS = {
    "greenhouse": parse_greenhouse, "lever": parse_lever, "ashby": parse_ashby, "workable": parse_workable,
    "smartrecruiters": parse_smartrecruiters, "recruitee": parse_recruitee, "keka": parse_keka,
    "darwinbox": parse_darwinbox, "zohorecruit": parse_zohorecruit,
}


# ---------- filtering (pure) ----------

def _words(s: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9+#.]+", s.lower()) if len(w) > 1 or w in ("c", "r")]


SAME = {"developer": "engineer", "dev": "engineer", "engg": "engineer", "sr": "senior", "jr": "junior"}


def _norm_words(s: str) -> set[str]:
    return {SAME.get(w, w) for w in _words(s)}


def title_matches(title: str, roles: list[str], keywords: list[str]) -> bool:
    """A role matches when every word of it is in the title (developer and engineer count as one word);
    a keyword matches when it appears anywhere in the title. No roles and no keywords keeps everything."""
    if not roles and not keywords:
        return True
    t = _norm_words(title)
    if any(_norm_words(r) and _norm_words(r) <= t for r in roles):
        return True
    tl = title.lower()
    return any(k.lower() in tl for k in keywords if k)


def location_fits(job: dict, locations: list[str]) -> bool:
    if not locations or not job.get("location") or job.get("remote"):
        return True
    loc = job["location"].lower()
    wants = [l.lower() for l in locations if l]
    if any(w in ("remote", "anywhere") for w in wants) and "remote" in loc:
        return True
    aliases = {"bengaluru": ["bangalore"], "bangalore": ["bengaluru"], "gurugram": ["gurgaon"], "gurgaon": ["gurugram"],
               "mumbai": ["bombay"], "chennai": ["madras"]}
    for w in wants:
        if w in loc or any(a in loc for a in aliases.get(w, [])):
            return True
    return False


def _canonical(url: str) -> str:
    p = urlsplit(url.strip())
    return f"{p.scheme.lower()}://{(p.netloc or '').lower()}{p.path.rstrip('/') or '/'}"


def filter_jobs(jobs: list[dict], d: dict, now: datetime) -> tuple[list[dict], dict]:
    roles = _split_list(d.get("roles"))
    keywords = _split_list(d.get("keywords"))
    locations = _split_list(d.get("locations"))
    known = {_canonical(u) for u in _split_links(d.get("known_urls"))}
    max_age = int(d.get("max_age_days", 45))
    keep, why, seen = [], {}, set()
    for j in jobs:
        c = _canonical(j["link"])
        reason = None
        if c in known or c in seen:
            reason = "already known"
        elif not title_matches(j["role"], roles, keywords):
            reason = "title does not match roles or keywords"
        elif not location_fits(j, locations):
            reason = "location does not fit"
        elif j.get("posted"):
            try:
                if now - datetime.fromisoformat(j["posted"]).replace(tzinfo=timezone.utc) > timedelta(days=max_age):
                    reason = f"older than {max_age} days"
            except ValueError:
                pass
        if reason:
            why[reason] = why.get(reason, 0) + 1
            continue
        seen.add(c)
        keep.append(j)
    return keep, why


def _split_list(v) -> list[str]:
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return [x for x in (v or []) if isinstance(x, str) and x.strip()]


# ---------- network ----------

def http(req: dict) -> tuple[int, str]:
    body = json.dumps(req["body"]).encode() if req.get("body") is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html;q=0.8"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    r = urllib.request.Request(req["url"], data=body, method=req.get("method", "GET"), headers=headers)
    try:
        with urllib.request.urlopen(r, timeout=TIMEOUT) as resp:
            return resp.status, resp.read(MAX_BYTES).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def fetch_board(b: dict, fetcher=http, sleep=time.sleep) -> list[dict]:
    """All jobs on one board. Raises on a failed request so the caller records the error."""
    ats = b.get("ats")
    if ats not in PARSERS:
        raise ValueError(f"unsupported ATS {ats}")
    req = requests_for(b)
    if not req:
        raise ValueError("cannot build a request for this board")

    def get(r):
        status, text = fetcher(r)
        if status != 200:
            raise urllib.error.HTTPError(r["url"], status, f"HTTP {status}", None, None)
        return text

    if ats == "keka":
        ident = keka_identifier(get(req))
        if not ident:
            raise ValueError("Keka page has no job list identifier")
        sleep(PAUSE)
        return parse_keka(json.loads(get({"method": "GET", "url": f"{_safe_origin(b)}/careers/api/embedjobs/default/active/{ident}"})), b)
    if ats == "zohorecruit":
        return parse_zohorecruit(get(req), b)
    if ats in ("smartrecruiters", "darwinbox"):
        jobs = []
        for page in range(1, MAX_PAGES + 1):
            if page > 1:
                sleep(PAUSE)
            data = json.loads(get(requests_for(b, page)))
            got = PARSERS[ats](data, b)
            jobs += got
            rows = data.get("content") if ats == "smartrecruiters" else data.get("data")
            if not isinstance(rows, list) or len(rows) < (100 if ats == "smartrecruiters" else DARWIN_PAGE):
                break
        return jobs
    return PARSERS[ats](json.loads(get(req)), b)


def fetch(d: dict, fetcher=http, sleep=time.sleep) -> dict:
    now = _parse_now(d.get("now"))
    avoid = {a.lower().replace(" ", "") for a in _split_list(d.get("avoid_ats"))}
    max_boards = max(1, min(int(d.get("max_boards", 20)), 100))
    max_jobs = max(1, min(int(d.get("max_jobs", 200)), 1000))
    bs = [b for b in d.get("boards", []) if isinstance(b, dict) and b.get("ats") in PARSERS]
    bs.sort(key=lambda b: (bool(b.get("lastFetchAt")), str(b.get("lastFetchAt") or ""), str(b.get("key"))))
    results, jobs, dropped, stopped = [], [], {}, set()
    for b in bs[:max_boards]:
        if b["ats"] in avoid:
            results.append({"key": b.get("key"), "status": "skipped", "reason": f"{b['ats']} is on the avoid list"})
            continue
        if b["ats"] in stopped:
            results.append({"key": b.get("key"), "status": "skipped", "reason": f"{b['ats']} refused earlier requests this run"})
            continue
        if results:
            sleep(PAUSE)
        try:
            found = fetch_board(b, fetcher, sleep)
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                stopped.add(b["ats"])
            results.append({"key": b.get("key"), "status": "error", "reason": f"HTTP {e.code}", "fetchedAt": now.isoformat()})
            continue
        except Exception as e:  # noqa: BLE001  one board failing never stops the others
            results.append({"key": b.get("key"), "status": "error", "reason": f"{type(e).__name__}: {str(e)[:120]}", "fetchedAt": now.isoformat()})
            continue
        kept, why = filter_jobs(found, {**d, "known_urls": _split_links(d.get("known_urls")) + [j["link"] for j in jobs]}, now)
        for k, v in why.items():
            dropped[k] = dropped.get(k, 0) + v
        jobs += kept
        results.append({"key": b.get("key"), "status": "ok", "found": len(found), "kept": len(kept), "fetchedAt": now.isoformat()})
    return {"jobs": jobs[:max_jobs], "boards": results, "dropped": dropped, "boards_left": max(0, len(bs) - max_boards)}


def _parse_now(ts) -> datetime:
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("boards", "plan", "fetch"):
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_feeds.py boards|plan|fetch"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps({"boards": boards, "plan": plan, "fetch": fetch}[argv[1]](d)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
