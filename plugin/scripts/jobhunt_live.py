#!/usr/bin/env python3
"""Closed-job check: python3 jobhunt_live.py <plan|check> < input.json

Pure standard library. Asks, with one plain request per posting, whether a job on a known ATS is still open,
before a browser or WebFetch spends time on it. Input `{"urls": [...]}`.

- `plan` makes no network call: it says which address would be asked for each URL and by which check.
- `check` makes the requests and returns `{"results": [{url, verdict, check, reason}]}` with verdict
  `open`, `closed` or `unclear`.

Only a clear sign the site itself gives counts as closed. Any other vendor, a block page, a 429, a timeout or
any error is `unclear`, and the job goes on exactly as before. The check never blocks an application.

The per-vendor signals are adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT, see
THIRD_PARTY_NOTICES.md), which measured them on real open and closed postings:
- Lever: the posting answers 404.
- Ashby: it answers 404 with a page titled "Jobs".
- Greenhouse: it redirects to the board with `error=true`; otherwise the board's public API answers 404.
- Workable: it redirects to apply.workable.com/oops.
- BambooHR: the job's JSON `/careers/<id>/detail` answers 404 or redirects to the job list or bamboohr.com.
- Paylocity: it redirects to /Recruiting/Jobs/JobNotFound.
- Workday: the job's JSON answers 403 with error code S22.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urlsplit

OPEN, CLOSED, UNCLEAR = "open", "closed", "unclear"
TIMEOUT = 8.0
LOOKED_AT = 20000
MAX_URLS = 200
USER_AGENT = "job-hunt-autopilot-closed-job-check (+https://github.com/thesunnysinha/job-hunt-autopilot)"
GREENHOUSE_BOARDS = ("boards.greenhouse.io", "job-boards.greenhouse.io")
WORKDAY_PATH = re.compile(r"^/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/job/(.+)$")
WORKDAY_APPLY = re.compile(r"/(?:apply|applyManually)/?$")


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower()


def vendor_of(host: str) -> str | None:
    h = host.lower()
    if h in GREENHOUSE_BOARDS or h.endswith(".greenhouse.io"):
        return "greenhouse"
    for name, suffix in (("lever", "lever.co"), ("ashby", "ashbyhq.com"), ("workable", "workable.com"),
                         ("workday", "myworkdayjobs.com"), ("bamboohr", "bamboohr.com"), ("paylocity", "paylocity.com")):
        if h == suffix or h.endswith("." + suffix):
            return name
    return None


def title_of(text: str) -> str:
    found = re.search(r"<title[^>]*>(.*?)</title>", text, flags=re.DOTALL | re.IGNORECASE)
    return found.group(1).strip() if found else ""


def workday_api(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not host.endswith(".myworkdayjobs.com"):
        return ""
    found = WORKDAY_PATH.match(WORKDAY_APPLY.sub("", parts.path))
    if not found:
        return ""
    return f"https://{host}/wday/cxs/{host.split('.')[0]}/{found.group(1)}/job/{found.group(2)}"


def bamboohr_api(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    found = re.match(r"^/careers/(\d+)", parts.path)
    if not found or host == "www.bamboohr.com" or not host.endswith(".bamboohr.com"):
        return ""
    return f"https://{host}/careers/{found.group(1)}/detail"


def greenhouse_api(url: str) -> str:
    parts = urlsplit(url)
    found = re.match(r"^/([^/]+)/jobs/(\d+)", parts.path)
    if not found or (parts.hostname or "").lower() not in GREENHOUSE_BOARDS:
        return ""
    return f"https://boards-api.greenhouse.io/v1/boards/{found.group(1)}/jobs/{found.group(2)}"


def plan_one(url: str) -> tuple[str, str] | None:
    """Which check to run and which address to ask, or None when no sure sign exists for the site."""
    if urlsplit(url).scheme != "https" or not _host(url):
        return None
    vendor = vendor_of(_host(url))
    if vendor == "workday":
        api = workday_api(url)
        return ("workday", api) if api else None
    if vendor == "bamboohr":
        api = bamboohr_api(url)
        return ("bamboohr", api) if api else None
    if vendor in ("lever", "ashby", "greenhouse", "workable", "paylocity"):
        return vendor, url
    return None


def _workday_error(text: str) -> str:
    try:
        body = json.loads(text)
    except ValueError:
        return ""
    return str(body.get("errorCode", "")) if isinstance(body, dict) else ""


def classify(check: str, status: int, final_url: str, text: str = "") -> str:
    """open for a clear sign the job is there, closed for a clear sign it is gone, unclear for anything else."""
    final = final_url.split("#")[0]
    path = urlsplit(final).path.rstrip("/")
    if check == "lever":
        return CLOSED if status == 404 else OPEN if status == 200 else UNCLEAR
    if check == "ashby":
        if status == 404:
            return CLOSED if title_of(text) == "Jobs" else UNCLEAR
        return OPEN if status == 200 else UNCLEAR
    if check == "greenhouse":
        if "error=true" in final:
            return CLOSED
        return OPEN if status == 200 and "page_title" not in text else UNCLEAR
    if check == "greenhouse_api":
        return CLOSED if status == 404 else OPEN if status == 200 else UNCLEAR
    if check == "workable":
        if _host(final) == "apply.workable.com" and path == "/oops":
            return CLOSED
        return OPEN if status == 200 else UNCLEAR
    if check == "bamboohr":
        if status == 404 or _host(final) == "www.bamboohr.com" or path == "/careers":
            return CLOSED
        return OPEN if status == 200 and '"jobOpening"' in text else UNCLEAR
    if check == "paylocity":
        if "/recruiting/jobs/jobnotfound" in final.lower():
            return CLOSED
        return OPEN if status == 200 else UNCLEAR
    if check == "workday":
        if status == 200 and "jobPostingInfo" in text:
            return OPEN
        return CLOSED if status == 403 and _workday_error(text) == "S22" else UNCLEAR
    return UNCLEAR


def fetch(target: str) -> tuple[int, str, str]:
    """One GET with an honest user agent. Returns (status, final_url, start of body)."""
    req = urllib.request.Request(target, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/json;q=0.9,*/*;q=0.5"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.status, resp.geturl(), resp.read(LOOKED_AT).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read(LOOKED_AT).decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            pass
        return e.code, e.geturl() or target, body


def check_one(url: str, fetcher=fetch) -> dict:
    made = plan_one(url)
    if made is None:
        return {"url": url, "verdict": UNCLEAR, "check": None, "reason": "no sure sign for this site"}
    check, target = made
    try:
        status, final, text = fetcher(target)
        verdict = classify(check, status, final, text)
        if check == "greenhouse" and verdict == UNCLEAR and greenhouse_api(url):
            check = "greenhouse_api"
            status, final, text = fetcher(greenhouse_api(url))
            verdict = classify(check, status, final, text)
    except Exception as e:  # noqa: BLE001  a failed check is not an answer
        return {"url": url, "verdict": UNCLEAR, "check": check, "reason": f"request failed: {type(e).__name__}"}
    reason = {CLOSED: "the site says the posting is gone", OPEN: "the site still lists the posting"}.get(verdict, f"no clear sign (HTTP {status})")
    return {"url": url, "verdict": verdict, "check": check, "reason": reason}


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in ("plan", "check"):
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_live.py plan|check"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    urls = [u for u in d.get("urls", []) if isinstance(u, str)][:MAX_URLS]
    if argv[1] == "plan":
        out = []
        for u in urls:
            made = plan_one(u)
            out.append({"url": u, "check": made[0] if made else None, "target": made[1] if made else None})
        print(json.dumps({"plans": out}))
        return 0
    results = [check_one(u) for u in urls]
    print(json.dumps({"results": results, "closed": sum(r["verdict"] == CLOSED for r in results)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
