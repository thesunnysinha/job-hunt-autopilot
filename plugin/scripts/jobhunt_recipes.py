#!/usr/bin/env python3
"""Record and replay application forms: python3 jobhunt_recipes.py key|record|plan|result < input.json

A recipe is the path one verified application took through a site's form: which field, in which order, filled
from which source, and which button moved to the next page. It never holds a value. On the next application to
the same form, `plan` resolves every step again from today's profile and answers through the answer gate, so the
applicator can follow the list without working out each field, and falls back to its normal flow at the first
step that does not match.

key     {url}  ->  {key}: the form's site key (job boards by host, hosted ATS boards by host and company path)
record  {url, verified, applicationId, now, steps: [...]}  ->  {ok, recipe, dropped, reasons}
        steps, in order: {page, kind, label, type, selector, source, text}
          kind   fill | select | check | upload | click | submit
          source answer (fill, select, check), resume or cover (upload)
          text   the button text, for click and submit
        Only a verified application records. Password, code, CAPTCHA, terms, consent and declaration fields are
        dropped, and so is any value the steps carry.
plan    {recipe, page, fields | html, buttons, profile, answers}  ->  {use, actions, fallback, unrecorded, users_steps}
        fields   the page's fields from apply-job-boards references/extract-fields.js; or html for a saved page
        actions  the ready steps for this page, in order, each with the value to use; stops before a submit
        fallback {step, reason} for the first step that cannot be replayed, or null
        users_steps  terms, consent, password or code fields on the page: still the user's, as in the normal flow
result  {recipe, ok, failed_step, now}  ->  {recipe}: counts updated; two failures in a row turn the recipe off

Stdlib plus the plugin's own gates. This script opens no page and submits nothing.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jobhunt_formscan as formscan  # noqa: E402

KINDS = {"fill", "select", "check", "upload", "click", "submit"}
FIELD_KINDS = {"fill", "select", "check"}
BOARD_HOSTS = ("naukri.com", "foundit.in", "hirist.tech", "instahyre.com", "linkedin.com", "cutshort.io", "wellfound.com", "indeed.com")
ATS_HOSTS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com", "recruitee.com", "bamboohr.com")
NEVER = re.compile(r"password|passcode|\botp\b|one[- ]time|verification code|captcha|security code|\bcvv\b|"
                   r"i agree|agree to|accept the|terms|privacy policy|consent|declare|certify|attest|signature|sign here", re.I)
SUBMIT = re.compile(r"\b(submit|send application|apply now|finish|complete application)\b", re.I)
MAX_STEPS = 120


def _norm(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", str(s or "").lower().replace("*", ""))).strip()


def key(url: str) -> str:
    u = urlparse(str(url or ""))
    host = (u.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return ""
    for b in BOARD_HOSTS:
        if host == b or host.endswith("." + b):
            return b
    if any(host == a or host.endswith("." + a) for a in ATS_HOSTS):
        seg = next((p for p in u.path.split("/") if p), "")
        return f"{host}/{seg.lower()}" if seg else host
    return host


def record(d: dict) -> dict:
    reasons, dropped = [], []
    if d.get("verified") is not True:
        return {"ok": False, "recipe": None, "dropped": [], "reasons": ["only a verified application is recorded"]}
    k = key(d.get("url"))
    if not k:
        return {"ok": False, "recipe": None, "dropped": [], "reasons": ["no https page to key the recipe on"]}
    steps = []
    for i, st in enumerate(d.get("steps") or []):
        kind = str(st.get("kind") or "")
        label = str(st.get("label") or "").strip()[:200]
        text = str(st.get("text") or "").strip()[:40]
        if kind not in KINDS:
            dropped.append({"index": i, "reason": f"unknown kind {kind!r}"})
            continue
        if NEVER.search(label) or NEVER.search(text) or str(st.get("type") or "") == "password":
            dropped.append({"index": i, "reason": "a password, code, CAPTCHA, terms or declaration step is always the user's"})
            continue
        clean = {"page": int(st.get("page") or 1), "kind": kind}
        if kind in FIELD_KINDS:
            if not label:
                dropped.append({"index": i, "reason": "field without a label"})
                continue
            clean.update(label=label, type=str(st.get("type") or "text")[:20], source="answer")
        elif kind == "upload":
            src = st.get("source") if st.get("source") in {"resume", "cover"} else "resume"
            clean.update(label=label, type="file", source=src)
        else:
            if not text:
                dropped.append({"index": i, "reason": "button without text"})
                continue
            clean.update(text=text, kind="submit" if kind == "submit" or SUBMIT.search(text) else "click")
        sel = str(st.get("selector") or "")
        if sel and len(sel) <= 200 and not re.search(r"[\"'`<>]|javascript:", sel, re.I):
            clean["selector"] = sel
        steps.append(clean)
    if len(steps) > MAX_STEPS:
        reasons.append(f"kept the first {MAX_STEPS} steps")
        steps = steps[:MAX_STEPS]
    if not any(s["kind"] == "submit" for s in steps):
        return {"ok": False, "recipe": None, "dropped": dropped, "reasons": ["no submit step: the path is incomplete"]}
    recipe = {"id": k.replace("/", "--"), "key": k, "steps": steps, "pages": max(s["page"] for s in steps),
              "recordedAt": d.get("now") or "", "fromApplicationId": d.get("applicationId") or "",
              "uses": 0, "successes": 0, "failures": 0, "consecutiveFailures": 0, "disabled": False, "disabledReason": ""}
    return {"ok": True, "recipe": recipe, "dropped": dropped, "reasons": reasons}


def _questions(d: dict) -> list[dict]:
    if d.get("fields") is not None:
        out = []
        for f in d.get("fields") or []:
            out.append({"label": str(f.get("label") or ""), "type": str(f.get("type") or "text"), "options": f.get("options") or [],
                        "required": bool(f.get("required")), "never_fill": bool(f.get("never_fill")), "selector": f.get("selector")})
        return out
    return formscan.scan(d.get("html") or "")["questions"]


def _buttons(d: dict) -> list[str]:
    if d.get("buttons") is not None:
        return [_norm(b) for b in d.get("buttons") or []]
    html = d.get("html") or ""
    found = re.findall(r"<button\b[^>]*>(.*?)</button>", html, re.I | re.S)
    found += re.findall(r"<input\b[^>]*type=[\"'](?:submit|button)[\"'][^>]*value=[\"']([^\"']*)", html, re.I)
    return [_norm(re.sub(r"<[^>]+>", " ", b)) for b in found]


def plan(d: dict) -> dict:
    r = d.get("recipe") or {}
    if not r or r.get("disabled") or r.get("userDisabled"):
        return {"use": False, "actions": [], "fallback": {"step": None, "reason": "no recipe in use for this form"}, "unrecorded": []}
    page = int(d.get("page") or 1)
    steps = [s for s in r.get("steps") or [] if int(s.get("page") or 1) == page]
    qs = _questions(d)
    rows = formscan.replay_questions([{k: q[k] for k in ("label", "type", "options", "required")} for q in qs],
                                     d.get("profile") or {}, d.get("answers") or [])["questions"]
    by_label = {}
    for q, row in zip(qs, rows, strict=False):
        by_label.setdefault(_norm(q["label"]), (q, row))
    buttons = _buttons(d)
    actions, fallback = [], None
    for i, s in enumerate(steps):
        kind = s.get("kind")
        if kind == "submit":
            actions.append({"step": i, "kind": "submit", "text": s.get("text"),
                            "note": "stop here: run the safety gate for submit_application, then submit once"})
            break
        if kind == "click":
            if _norm(s.get("text")) not in buttons:
                fallback = {"step": i, "reason": f"button {s.get('text')!r} is not on this page"}
                break
            actions.append({"step": i, "kind": "click", "text": s.get("text"), "selector": s.get("selector")})
            continue
        hit = by_label.get(_norm(s.get("label")))
        if not hit:
            fallback = {"step": i, "reason": f"field {s.get('label')!r} is not on this page"}
            break
        q, row = hit
        if q.get("never_fill") or NEVER.search(q["label"]):
            fallback = {"step": i, "reason": "this field is the user's step"}
            break
        if kind == "upload":
            actions.append({"step": i, "kind": "upload", "label": q["label"], "source": s.get("source"), "selector": q.get("selector") or s.get("selector"),
                            "note": "run the safety gate for upload_file first"})
            continue
        if row["gate"] != "allow":
            fallback = {"step": i, "reason": row["reason"] or (f"needs {row['needs']}" if row.get("needs") else "no allowed answer")}
            break
        actions.append({"step": i, "kind": kind, "label": q["label"], "value": row["value"], "selector": q.get("selector") or s.get("selector")})
    recorded = {_norm(s.get("label")) for s in steps if s.get("label")}
    users = [q["label"] for q in qs if q.get("never_fill") or NEVER.search(q["label"])]
    unrecorded = [q["label"] for q in qs if q["required"] and _norm(q["label"]) not in recorded and q["type"] != "file"
                  and q["label"] not in users]
    if unrecorded and not fallback:
        fallback = {"step": None, "reason": "the form has required questions the recipe never saw: " + ", ".join(unrecorded[:5])}
    return {"use": True, "actions": actions, "fallback": fallback, "unrecorded": unrecorded, "users_steps": users}


def result(d: dict) -> dict:
    r = dict(d.get("recipe") or {})
    r["uses"] = int(r.get("uses") or 0) + 1
    r["lastUsedAt"] = d.get("now") or ""
    if d.get("ok") is True:
        r["successes"] = int(r.get("successes") or 0) + 1
        r["consecutiveFailures"] = 0
    else:
        r["failures"] = int(r.get("failures") or 0) + 1
        r["consecutiveFailures"] = int(r.get("consecutiveFailures") or 0) + 1
        r["lastFailure"] = {"step": d.get("failed_step"), "at": d.get("now") or ""}
        if r["consecutiveFailures"] >= 2:
            r["disabled"] = True
            r["disabledReason"] = "failed twice in a row; the next verified application records a fresh path"
    return {"recipe": r}


def main(argv: list[str]) -> int:
    cmds = {"key": lambda d: {"key": key(d.get("url"))}, "record": record, "plan": plan, "result": result}
    if len(argv) != 2 or argv[1] not in cmds:
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_recipes.py key|record|plan|result"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
        if not isinstance(d, dict):
            raise ValueError("input must be an object")
    except ValueError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(cmds[argv[1]](d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
