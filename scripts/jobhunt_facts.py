#!/usr/bin/env python3
"""Missing-facts helper: python3 jobhunt_facts.py <key|retry> < input.json

Pure standard library. A form question the profile cannot answer is asked ONCE, not once per job:
`key` turns a question into a stable key so the same question from many jobs becomes one open question;
`retry` lists the blocked jobs whose every missing question has now been answered.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys

STOP = set("a an the of in on with for to your you are is do does did have has any how many much what which years year experience experiences work working worked hands total relevant overall yrs yr exp".split())
YEARS = re.compile(r"(?:years?|yrs?)\b.*?\b(?:of\s+)?(?:(?:work|hands[- ]on|professional|relevant)\s+)?(?:experience\s+)?\b(?:with|in|on|using|of)\b\s+(?P<skill>[a-z0-9+#./ -]{2,40})", re.I)
YEARS2 = re.compile(r"(?P<skill>[a-z0-9+#./-]{2,30}(?: [a-z0-9+#./-]{2,20})?)\s+(?:experience|exp)\b.*?(?:years|yrs)|(?:years|yrs).*?\b(?P<skill2>[a-z0-9+#./-]{2,30})\s+experience", re.I)
EXPIN = re.compile(r"\bexperience\s+\b(?:with|in|on|using|of)\b\s+(?P<skill>[a-z0-9+#./ -]{2,40})", re.I)
CUT = {"in", "for", "at", "on", "using", "with", "as", "within", "during", "across", "while", "when", "where", "of", "to"}
YESNO = re.compile(r"^(?:are|do|did|have|has|can|will|would|is|were|was|could)\b", re.I)


def _slug(words: list[str]) -> str:
    return "-".join(words)[:48] or "question"


def make_key(question: str, options: list[str] | None = None) -> dict:
    q = re.sub(r"\s+", " ", (question or "").strip().lower())
    q = re.sub(r"[?:()\"']", " ", q)
    m = YEARS.search(q)
    skill = None
    if m:
        skill = m.group("skill")
    else:
        m2 = YEARS2.search(q)
        if m2:
            skill = m2.group("skill") or m2.group("skill2")
        elif re.search(r"\b(?:years?|yrs?)\b", q) and EXPIN.search(q):
            skill = EXPIN.search(q).group("skill")
    if skill:
        words = []
        for w in re.split(r"[\s,/]+", skill):
            if not w:
                continue
            if w in CUT:
                if words:
                    break
                continue
            if w in STOP:
                continue
            words.append(w)
        words = words[:3]
        if words:
            return {"key": "years:" + _slug(words), "kind": "years", "skill": " ".join(words)}
    words = [w for w in re.findall(r"[a-z0-9+#]+", q) if w not in STOP][:6]
    opts = {o.strip().lower() for o in (options or [])}
    kind = "yesno" if opts >= {"yes", "no"} or (not options and YESNO.match(q)) else "text"
    key = ("fact:" if kind == "yesno" else "text:") + _slug(words)
    if not words:
        key += hashlib.sha1(q.encode()).hexdigest()[:8]
    return {"key": key, "kind": kind, "skill": None}


def retry(d: dict) -> dict:
    done = {x["key"] for x in d.get("questions", []) if x.get("status") == "answered" and str(x.get("answer", "")).strip()}
    ready, waiting = [], []
    for a in d.get("applications", []):
        need = a.get("missingFacts") or []
        if a.get("status") != "blocked" or not need:
            continue
        (ready if all(k in done for k in need) else waiting).append({"id": a.get("id"), "open": [k for k in need if k not in done]})
    return {"retry": [x["id"] for x in ready], "waiting": waiting}


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] not in ("key", "retry"):
        print(json.dumps({"error": "usage: jobhunt_facts.py <key|retry> < input.json"}))
        return 2
    try:
        d = json.loads(sys.stdin.read())
        out = make_key(d["question"], d.get("options")) if argv[1] == "key" else retry(d)
    except (ValueError, KeyError, TypeError, AttributeError) as e:
        print(json.dumps({"error": f"invalid input: {e}"}))
        return 2
    print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
