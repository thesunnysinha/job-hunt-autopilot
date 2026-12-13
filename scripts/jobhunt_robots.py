#!/usr/bin/env python3
"""robots.txt check for the job crawler: python3 jobhunt_robots.py < input.json

The crawler reads each site's robots.txt once per run and skips pages it disallows. That keeps the crawler polite and
cuts the blocks and human checks a site shows to crawlers. robots.txt only says what a crawler may read; it never
allows getting past a check, a sign-in or a paywall.

Input:  {agent?: "*", robots: {"https://host": "<robots.txt text>" | null}, urls: ["https://host/path", ...]}
        A null text means the file was missing (404): everything is allowed, as the standard says.
Output: {allowed: [url], disallowed: [{url, origin}], need_robots: [origin], crawl_delay: {origin: seconds}}
        need_robots lists origins whose robots.txt was not passed in: fetch https://<host>/robots.txt and call again.
"""
from __future__ import annotations

import json
import sys
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser


def _origin(url: str) -> str:
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}".lower()


def check(d: dict) -> dict:
    agent = str(d.get("agent") or "*")
    robots = {str(k).rstrip("/").lower(): v for k, v in (d.get("robots") or {}).items()}
    parsers: dict[str, RobotFileParser | None] = {}
    out = {"allowed": [], "disallowed": [], "need_robots": [], "crawl_delay": {}}
    for url in d.get("urls") or []:
        if not isinstance(url, str) or not url.startswith(("https://", "http://")):
            continue
        o = _origin(url)
        if o not in robots:
            if o not in out["need_robots"]:
                out["need_robots"].append(o)
            continue
        if o not in parsers:
            text = robots[o]
            if text is None:
                parsers[o] = None
            else:
                rp = RobotFileParser()
                rp.parse(str(text).splitlines())
                parsers[o] = rp
                delay = rp.crawl_delay(agent)
                if delay:
                    out["crawl_delay"][o] = float(delay)
        rp = parsers[o]
        if rp is None or rp.can_fetch(agent, url):
            out["allowed"].append(url)
        else:
            out["disallowed"].append({"url": url, "origin": o})
    return out


def main() -> int:
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(check(d)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
