#!/usr/bin/env python3
"""Answer bank: python3 jobhunt_answers.py match < input.json

Maps a form's questions to answers the user has already given, so a question asked once in any wording
is answered the same way on every later form. It never invents an answer: anything it cannot back with
the profile or a saved answer comes back as `needs: "answer"`, and every proposal it makes still goes
through the `answer` gate before it is typed.

Input:
  questions: [{label, type?, options?, required?}]   type: text|textarea|select|radio|checkbox|number|file|...
  answers:   the panel `answers` docs [{id, question, answer, pending?, aliases?, kind?}]
  profile:   the gate's profile shape (total_exp, skill_years, ctc_current, ctc_expected, notice_days, facts)
             plus `contact` {first_name, last_name, full_name, email, phone, city, linkedin, github, portfolio}
Output, per question:
  {label, category, proposal|null, match|null, needs|null}
  proposal is ready for the `answer` gate: {question, kind, topic, skill?, value, source, fact_key?, options?}.
  match says where it came from: {via: profile|saved_answer, id?, score?, fact_value?}.
  Top-level `facts` maps each proposal's fact_key to the value it stands for; merge it into the profile's facts
  for this gate run only. A self-identification question is answered only when profile.facts.self_identification
  says the user declines and the form offers a decline option.
  needs: "answer" (ask the user, record-answers), "user" (the user's own step: passwords, codes, consent,
  attestations, ID numbers), or "skip" (optional and nothing backs it).

Layered like JobApplyAgent's resolver (Levon Zhao, MIT, see THIRD_PARTY_NOTICES.md): contact fields,
self-identification, experience, notice and pay, then saved answers by token overlap (Jaccard or
containment, whichever is higher). JobApplyAgent's built-in defaults (sponsorship, relocation, referral)
are deliberately not ported: only the user's own facts answer.
"""
from __future__ import annotations

import json
import re
import sys

THRESHOLD = 0.6
SWAP_FLOOR = 0.75  # when each wording has a word the other lacks, they must share this much to count as one question
STOPWORDS = set("""a an the is are was were be been being am do does did have has had having i me my mine we our you your
yours he she it its they them their this that these those of in on at to for from by with about as into through during before
after above below up down out over under again further then once here there when where why how all any both each few more
most other some such no nor not only own same so than too very can will just should would could may might must shall
and or but if because until while what which who whom whose please kindly input tell describe list provide enter fill
currently today now many much long short old role roles position positions company relevant specifically generally
typically""".split())

NEVER = re.compile(r"\b(password|passcode|otp|one[- ]time|verification code|captcha|security (?:code|question)|cvv|card number|"
                   r"aadhaar|aadhar|\bpan\b|pan card|passport (?:no|number)|ssn|social security|national id|bank account|ifsc|routing)\b", re.I)
ATTEST = re.compile(r"\b(i (?:agree|accept|consent|certify|confirm|declare|acknowledge|attest)|terms (?:and|&) conditions|privacy (?:policy|notice)|"
                    r"gdpr|consent to|data processing|signature|sign here|e-?sign|true and (?:correct|complete)|i have read)\b", re.I)
EEO = re.compile(r"\b(gender|sex\b|race|racial|ethnicity|ethnic|hispanic|latino|veteran|disabilit|pronoun|sexual orientation|transgender|caste|religion)\b", re.I)
CONTACT = [
    ("first_name", re.compile(r"^\s*(legal\s+)?(first|given)\s+name|^\s*forename", re.I)),
    ("last_name", re.compile(r"^\s*(legal\s+)?(last|family)\s+name|^\s*surname", re.I)),
    ("full_name", re.compile(r"^\s*(full\s+|legal\s+)?name\s*\*?\s*$|^\s*your\s+name", re.I)),
    ("email", re.compile(r"\be-?mail\b", re.I)),
    ("phone", re.compile(r"\b(phone|mobile|contact number|cell)\b", re.I)),
    ("linkedin", re.compile(r"\blinked\s?in\b", re.I)),
    ("github", re.compile(r"\bgithub\b", re.I)),
    ("portfolio", re.compile(r"\b(portfolio|personal website|website|blog)\b", re.I)),
    ("city", re.compile(r"^\s*(current\s+)?(city|location)\b|where are you (?:currently )?(?:based|located)", re.I)),
]
NOTICE = re.compile(r"\b(notice period|notice|how soon can you join|earliest (?:start|joining)|join(?:ing)? date|available to start|start date)\b", re.I)
CTC_CUR = re.compile(r"\b(current|present|last drawn)\b.{0,30}\b(ctc|salary|compensation|package|pay)\b|\bcurrent ctc\b", re.I)
CTC_EXP = re.compile(r"\b(expected|desired|expectation|asking)\b.{0,30}\b(ctc|salary|compensation|package|pay)\b|\bexpected ctc\b|\bsalary expectation", re.I)
YEARS = re.compile(r"\b(how many|number of|no\.? of|total)?\s*years?\b.{0,40}\b(experience|exp)\b|\b(experience|exp)\b.{0,20}\b(in )?years?\b", re.I)
SKILL_IN = re.compile(r"\b(?:experience|exp|worked)\b(?:\s+\w+){0,3}?\s+(?:in|with|using|on)\s+([A-Za-z0-9+#./ -]{1,40}?)\s*(?:\?|\*|$|\(|,)", re.I)
DECLINE = re.compile(r"decline|prefer not|do not wish|don't wish|not to (?:say|answer|disclose)|rather not|choose not", re.I)


def _stem(w: str) -> str:
    """Folds the common endings so "working" meets "work" and "days" meets "day"."""
    if len(w) > 5 and w.endswith("ing"):
        return w[:-3]
    if len(w) > 4 and w.endswith("ed"):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        return w[:-1]
    return w


def tokens(s: str) -> set[str]:
    s = re.sub(r"[^a-z0-9 ]", " ", str(s).lower())
    return {_stem(w) for w in s.split() if len(w) > 1 and w not in STOPWORDS}


def similarity(a: str, b: str) -> float:
    x, y = tokens(a), tokens(b)
    if not x or not y:
        return 0.0
    jac = len(x & y) / len(x | y)
    small, big = (x, y) if len(x) <= len(y) else (y, x)
    if len(small) >= 2 and small <= big:
        return 1.0  # one wording holds the other whole: "notice period" and "what is your notice period"
    if x - y and y - x and jac < SWAP_FLOOR:
        return 0.0  # a word was swapped (India for US, Python for Java): a different question, not a rewording
    return jac


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", str(s).lower())).strip()


def pick_option(value: str, options: list[str]) -> str | None:
    """The offered option that says the same as value: exact, then starts-with, then contains, then token overlap."""
    if not options:
        return None
    v = _norm(value)
    if not v:
        return None
    norm = [(o, _norm(o)) for o in options if isinstance(o, str)]
    for o, n in norm:
        if n == v:
            return o
    yes, no = v in ("yes", "y", "true"), v in ("no", "n", "false")
    if yes or no:
        want = "yes" if yes else "no"
        hits = [o for o, n in norm if n.split(" ")[:1] == [want]]
        return hits[0] if len(hits) == 1 else None
    starts = [o for o, n in norm if n.startswith(v) or v.startswith(n) and n]
    if len(starts) == 1:
        return starts[0]
    contains = [o for o, n in norm if v in n or (n and n in v)]
    if len(contains) == 1:
        return contains[0]
    scored = sorted(((similarity(value, o), o) for o, _ in norm), reverse=True)
    if scored and scored[0][0] >= THRESHOLD and (len(scored) == 1 or scored[0][0] > scored[1][0]):
        return scored[0][1]
    return None


def _pick_numeric(options, expected, rule=None, days=False):
    try:
        from jobhunt.gates.answer import _pick  # same choice the gate will check
    except Exception:  # noqa: BLE001  without pydantic the gate's own deny names the option
        return None
    best = _pick(options, float(expected), rule, days)
    return best[0] if best else None


def saved_answer(label: str, answers: list[dict]) -> tuple[dict, float] | None:
    best = None
    want = _norm(label)
    for a in answers:
        if not isinstance(a, dict) or a.get("pending") or not str(a.get("answer", "")).strip():
            continue
        texts = [a.get("question", "")] + [x for x in a.get("aliases", []) or [] if isinstance(x, str)]
        for t in texts:
            score = 1.0 if _norm(t) == want else similarity(label, t)
            if score >= THRESHOLD and (best is None or score > best[1]):
                best = (a, score)
    return best


def _kind_of(q: dict) -> str:
    t = str(q.get("type", "")).lower()
    if q.get("options") or t in ("select", "radio", "checkbox", "combobox"):
        return "choice"
    return "text"


def resolve(q: dict, answers: list[dict], profile: dict) -> dict:
    label = str(q.get("label") or "").strip()
    opts = [o for o in (q.get("options") or []) if isinstance(o, str)]
    required = bool(q.get("required"))
    out = {"label": label, "category": None, "proposal": None, "match": None, "needs": None}
    t = str(q.get("type", "")).lower()
    if t == "password" or NEVER.search(label):
        out.update(category="never", needs="user")
        return out
    if t == "file":
        out.update(category="file")
        return out
    if ATTEST.search(label):
        out.update(category="attestation", needs="user")
        return out
    contact = profile.get("contact") or {}
    facts = profile.get("facts") or {}
    if EEO.search(label):
        out["category"] = "self_identification"
        stated = str(facts.get("self_identification", "")).strip().lower()
        choice = next((o for o in opts if DECLINE.search(o)), None)
        if choice and stated.startswith("decline"):
            out.update(proposal={"question": label, "kind": "choice", "topic": "other", "value": choice, "source": "stated",
                                 "fact_key": "self_identification", "options": opts},
                       match={"via": "profile", "field": "facts.self_identification", "fact_value": choice})
        else:
            out["needs"] = "answer" if required else "skip"
        return out
    for key, pat in CONTACT:
        if pat.search(label):
            val = contact.get(key) or facts.get(key)
            if key == "full_name" and not val and contact.get("first_name"):
                val = " ".join(x for x in (contact.get("first_name"), contact.get("last_name")) if x)
            out["category"] = "contact"
            if val:
                value = pick_option(str(val), opts) if opts else str(val)
                if value is None:
                    out["needs"] = "answer"
                else:
                    out.update(proposal={"question": label, "kind": "choice" if opts else "text", "topic": "other", "value": value,
                                         "source": "stated", "fact_key": key, **({"options": opts} if opts else {})},
                               match={"via": "profile", "field": key, "fact_value": value})
            else:
                out["needs"] = "answer" if required else "skip"
            return out
    days = NOTICE.search(label)
    for topic, pat, field, kind in (("ctc_expected", CTC_EXP, "ctc_expected", "money"), ("ctc_current", CTC_CUR, "ctc_current", "money"),
                                    ("notice", NOTICE, "notice_days", "notice")):
        if pat.search(label):
            out["category"] = topic
            val = profile.get(field)
            if val is None:
                out["needs"] = "answer"
                return out
            value = _pick_numeric(opts, val, profile.get("notice_rule"), bool(days)) if opts else val
            out.update(proposal={"question": label, "kind": kind, "topic": topic, "value": value if value is not None else val,
                                 "source": "stated", **({"options": opts} if opts else {})},
                       match={"via": "profile", "field": field})
            return out
    if YEARS.search(label):
        sm = SKILL_IN.search(label)
        skill = sm.group(1).strip().lower() if sm else None
        years = profile.get("skill_years") or {}
        if skill and skill not in ("total", "overall", "the industry", "industry", "software", "it"):
            out["category"] = "skill_years"
            known = years.get(skill)
            if known is None:
                out["needs"] = "answer"
                return out
            out.update(proposal={"question": label, "kind": "years", "topic": "skill", "skill": skill, "value": known, "source": "stated"},
                       match={"via": "profile", "field": f"skill_years.{skill}"})
            return out
        if profile.get("total_exp") is not None:
            val = profile["total_exp"]
            value = _pick_numeric(opts, val) if opts else val
            out.update(category="total_exp",
                       proposal={"question": label, "kind": "years", "topic": "total_exp", "value": value if value is not None else val,
                                 "source": "stated", **({"options": opts} if opts else {})},
                       match={"via": "profile", "field": "total_exp"})
            return out
    out["category"] = "question"
    hit = saved_answer(label, answers)
    if hit:
        a, score = hit
        value = str(a["answer"]).strip()
        if opts:
            value = pick_option(value, opts)
            if value is None:
                out.update(needs="answer", match={"via": "saved_answer", "id": a.get("id"), "score": round(score, 2), "note": "saved answer is not one of the options"})
                return out
        out.update(proposal={"question": label, "kind": _kind_of(q), "topic": "other", "value": value, "source": "stated",
                             "fact_key": a.get("id"), **({"options": opts} if opts else {})},
                   match={"via": "saved_answer", "id": a.get("id"), "score": round(score, 2), "fact_value": value,
                          "saved": str(a["answer"]).strip()})
        return out
    out["needs"] = "answer" if required else "skip"
    return out


def match(d: dict) -> dict:
    answers = [a for a in d.get("answers", []) if isinstance(a, dict)]
    profile = d.get("profile") or {}
    results = [resolve(q, answers, profile) for q in d.get("questions", []) if isinstance(q, dict)]
    return {
        "results": results,
        "answered": sum(1 for r in results if r["proposal"]),
        "needs_answer": [r["label"] for r in results if r["needs"] == "answer"],
        "users_step": [r["label"] for r in results if r["needs"] == "user"],
        # Facts that back the proposals above, keyed by fact_key, for the answer gate's profile.facts on this run only.
        # A saved choice is given as the offered option it matched, so the gate compares like with like.
        "facts": {r["proposal"]["fact_key"]: r["match"]["fact_value"] for r in results
                  if r["proposal"] and r["proposal"].get("fact_key") and r["match"] and "fact_value" in r["match"]},
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] != "match":
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_answers.py match"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(match(d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
