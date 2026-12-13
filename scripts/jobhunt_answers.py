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
  needs: "answer" (ask the user, record-answers), "draft" (a written answer: draft it from the resume, LinkedIn and
  profile with `drafts` for the user to approve; never type it before then), "user" (the user's own step: passwords, codes, consent,
  attestations, ID numbers), or "skip" (optional and nothing backs it).

Where the profile and saved answers say nothing, it looks in `profile.source_facts`: what the user's own resume
and then their LinkedIn profile state (`{resume: {degrees, employers: [{name, title, current}], skill_years}, linkedin: {...}}`,
filled by setup-job-profile and sync-platforms). Those answers come back with match.via "resume" or "linkedin" and in
`found`, to be saved to the answer bank with their source. Nothing is worked out from dates or guessed.

Other commands: `gaps` turns what is still missing into one pending answer per fact for the panel, and `ready` lists
blocked applications whose answers have since been given, and `drafts`
saves written-answer drafts for approval (see the functions below).

Layered like JobApplyAgent's resolver (Levon Zhao, MIT, see THIRD_PARTY_NOTICES.md): contact fields,
self-identification, experience, notice and pay, then saved answers by token overlap (Jaccard or
containment, whichever is higher). JobApplyAgent's built-in defaults (sponsorship, relocation, referral)
are deliberately not ported: only the user's own facts answer.
"""
from __future__ import annotations

import json
import re
import sys

from jobhunt.questions import is_total_experience_question, skill_from_years_question, strip_noise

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
# Facts read from the user's own resume and LinkedIn profile (profile.source_facts), used only as written there.
BACHELOR_Q = re.compile(r"\bbachelor|\bundergrad|\bb\.?\s?tech\b|\bb\.?\s?e\b\.?|engineering degree|\bgraduate\b(?!\s+school)", re.I)
MASTER_Q = re.compile(r"\bmaster'?s?\b|\bm\.?\s?tech\b|post ?graduat|\bmba\b|\bm\.?\s?sc\b", re.I)
PHD_Q = re.compile(r"\bph\.?\s?d\b|\bdoctorate\b", re.I)
BACHELOR_DEG = re.compile(r"bachelor|\bb\.?\s?tech\b|\bb\.?\s?e\b|\bb\.?\s?sc\b|\bbca\b|\bb\.?\s?s\b|undergrad", re.I)
MASTER_DEG = re.compile(r"master|\bm\.?\s?tech\b|\bm\.?\s?e\b|\bm\.?\s?sc\b|\bmca\b|\bmba\b|\bm\.?\s?s\b", re.I)
PHD_DEG = re.compile(r"ph\.?\s?d|doctor", re.I)
DEGREE_ASK = re.compile(r"\b(do you have|have you (?:completed|earned|got|obtained)|do you hold|did you complete|are you a)\b", re.I)
WORKED_AT = re.compile(r"\b(?:have you|did you|are you)\s+(?:ever\s+)?(?:previously\s+|currently\s+|formerly\s+)?(?:worked|been employed|been an? (?:employee|intern|contractor)|employed|an? (?:current or )?(?:former|ex-?|past) employee)\s+(?:at|with|for|by|of)\s+(.{2,60}?)\s*(?:\?|\(|,|$|\s+before|\s+previously|\s+in the past)", re.I)
FORMER_OF = re.compile(r"\b(?:former|ex-?|past) employee (?:of|at)\s+(.{2,60}?)\s*(?:\?|\(|,|$)", re.I)
CUR_COMPANY = re.compile(r"\b(current|present|latest|most recent)\s+(company|employer|organi[sz]ation|firm)\b|\bcompany name\b|\bwhere do you (?:currently )?work\b", re.I)
CUR_TITLE = re.compile(r"\b(current|present|latest|most recent)\s+(job\s+)?(title|designation|role|position)\b", re.I)
SKILL_ALIASES = {
    "python programming": "python", "python development": "python", "core python": "python",
    "generative ai": "genai", "gen ai": "genai", "gen-ai": "genai", "llms": "llm", "large language models": "llm",
    "large language model": "llm", "machine learning": "ml", "artificial intelligence": "ai", "amazon web services": "aws",
    "react.js": "react", "reactjs": "react", "node.js": "node", "nodejs": "node", "k8s": "kubernetes", "postgres": "postgresql",
    "retrieval augmented generation": "rag", "retrieval-augmented generation": "rag", "fast api": "fastapi",
    "agentic ai": "ai agents", "agents": "ai agents", "ai agent": "ai agents", "llm agents": "ai agents",
}
SOURCES = ("resume", "linkedin")
# A question that wants a written answer in the user's own words, not a fact: drafted for the user's approval, never typed unapproved.
OPEN_ENDED = re.compile(r"\b(describe|tell (?:us|me)|explain|walk (?:us|me) through|share (?:an?|one|some)|give (?:an?|us an?) example|"
                        r"why (?:do|are|would|should) you|what (?:is|was|were) (?:the|your) (?:hardest|biggest|most|toughest|proudest)|"
                        r"how (?:did|do|would) you(?! (?:hear|find|come|learn|know))|about yourself|cover letter|motivat|in (?:a few|\d+) (?:words|sentences|lines))\b", re.I)
DRAFT_FROM = ("resume", "linkedin", "profile", "answers")


def canon_skill(s: str) -> str:
    s = re.sub(r"\s+", " ", str(s or "").strip().lower().strip(".:*?"))
    s = re.sub(r"^(the|a|an)\s+", "", s)
    s = re.sub(r"\s+(technologies|technology|framework|language|stack)$", "", s)
    return SKILL_ALIASES.get(s, s)


def years_skill(label: str) -> str | None:
    """The skill a years question is about, or None. A skill named before "experience" ("years of Python
    experience in production") wins over a phrase after it; a phrase after it that only says total, IT or
    industry names no skill."""
    named = skill_from_years_question(label)
    if not named:
        sm = SKILL_IN.search(strip_noise(label))
        named = sm.group(1) if sm and canon_skill(sm.group(1)) not in ("total", "overall", "industry", "software", "it", "the industry",
                                                                          "the software industry", "the it industry") else None
    return canon_skill(named) if named else None


def _years_num(v) -> float | None:
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:years?|yrs?)?\.?\s*", str(v), re.I)
    return float(m.group(1)) if m else None


def exact_years_answer(label: str, answers: list[dict], include_pending: bool = False) -> dict | None:
    """The saved answer to this very years question (same words, or one of its aliases), never a skill's entry:
    "Years of relevant experience?" must not take the user's Kubernetes years because the two share words."""
    want = _norm(label)
    for a in answers:
        if not isinstance(a, dict) or a.get("skill") or (a.get("pending") and not include_pending):
            continue
        if not include_pending and not str(a.get("answer", "")).strip():
            continue
        if want in {_norm(x) for x in [a.get("question", ""), *(a.get("aliases") or [])]}:
            return a
    return None


def _co(s: str) -> str:
    s = re.sub(r"[^a-z0-9 ]", " ", str(s or "").lower())
    s = re.sub(r"\b(private|pvt|limited|ltd|inc|llc|llp|corp|corporation|co|company|technologies|technology|solutions|labs|india|the)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _source_facts(profile: dict):
    """Yield (source, facts) for the resume first, then LinkedIn, skipping empty ones."""
    sf = profile.get("source_facts") or {}
    for src in SOURCES:
        f = sf.get(src)
        if isinstance(f, dict) and f:
            yield src, f


def skill_years_known(profile: dict, answers: list[dict]) -> dict:
    """Per-skill years the user stated: profile first, then answered bank entries, then years written in the
    resume or LinkedIn as a number for that skill. Nothing is worked out from job dates."""
    out = {}
    for src, f in reversed(list(_source_facts(profile))):
        for k, v in (f.get("skill_years") or {}).items():
            try:
                out[canon_skill(k)] = (float(v), src)
            except (TypeError, ValueError):
                pass
    for a in answers:
        if a.get("skill") and a.get("pending") is not True and str(a.get("answer", "")).strip():
            try:
                out[canon_skill(a["skill"])] = (float(str(a["answer"]).strip()), "answer:" + str(a.get("id", "")))
            except ValueError:
                pass
    for k, v in (profile.get("skill_years") or {}).items():
        out[canon_skill(k)] = (float(v), "profile")
    return out


def _yes_no(opts: list[str], yes: bool) -> str | None:
    word = "Yes" if yes else "No"
    return pick_option(word, opts) if opts else word


def _source_answer(label: str, opts: list[str], profile: dict):
    """(value, fact_key, source) from the resume, then LinkedIn, or None. Only what those pages state."""
    for src, f in _source_facts(profile):
        degrees = [str(d) for d in (f.get("degrees") or []) if d]
        employers = [e for e in (f.get("employers") or []) if isinstance(e, dict) and e.get("name")]
        yn = not opts or (pick_option("Yes", opts) is not None and pick_option("No", opts) is not None)
        if degrees and yn and (DEGREE_ASK.search(label) or opts):
            for q, deg, key in ((PHD_Q, PHD_DEG, "has_phd"), (MASTER_Q, MASTER_DEG, "has_masters"), (BACHELOR_Q, BACHELOR_DEG, "has_bachelors")):
                if q.search(label):
                    has = any(deg.search(d) for d in degrees)
                    v = _yes_no(opts, has)
                    if v is not None:
                        return v, key, src
                    break
        m = WORKED_AT.search(label) or FORMER_OF.search(label)
        if m and employers:
            want = _co(m.group(1))
            if want and want not in ("this company", "us", "our company", "our organization", "this organization"):
                hit = any(want == _co(e["name"]) or (len(want) > 3 and (want in _co(e["name"]) or _co(e["name"]) in want)) for e in employers)
                v = _yes_no(opts, hit)
                if v is not None:
                    return v, "worked_at_" + re.sub(r"[^a-z0-9]+", "_", want).strip("_"), src
        cur = next((e for e in employers if e.get("current")), None)
        if CUR_COMPANY.search(label) and not opts and cur:
            return str(cur["name"]), "current_company", src
        if CUR_TITLE.search(label) and not opts and cur and cur.get("title"):
            return str(cur["title"]), "current_title", src
    return None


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


def saved_answer(label: str, answers: list[dict], include_pending: bool = False) -> tuple[dict, float] | None:
    best = None
    want = _norm(label)
    for a in answers:
        if not isinstance(a, dict) or (not include_pending and (a.get("pending") or not str(a.get("answer", "")).strip())):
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
    found = _source_answer(label, opts, profile)
    if found:
        value, key, src = found
        out.update(category="source_fact",
                   proposal={"question": label, "kind": "choice" if opts else "text", "topic": "other", "value": value,
                             "source": "stated", "fact_key": key, **({"options": opts} if opts else {})},
                   match={"via": src, "field": key, "fact_value": value})
        return out
    if YEARS.search(label):
        skill = years_skill(label)
        if skill:
            out.update(category="skill_years", skill=skill)
            known = skill_years_known(profile, answers).get(skill)
            if known is None:
                out["needs"] = "answer"
                return out
            years, via = known
            value = _pick_numeric(opts, years) if opts else years
            out.update(proposal={"question": label, "kind": "years", "topic": "skill", "skill": skill,
                                 "value": value if value is not None else years, "source": "stated", **({"options": opts} if opts else {})},
                       match={"via": via.split(":")[0] if via.startswith("answer") else via, "field": f"skill_years.{skill}",
                              **({"id": via.split(":", 1)[1]} if via.startswith("answer") else {})})
            return out
        if not is_total_experience_question(label):
            # Years of something the wording does not pin down ("years of relevant experience"): the total
            # would be a false answer, so use the user's saved answer to it, or ask once and save it.
            out.update(category="years", kind="years")
            a = exact_years_answer(label, answers)
            if a:
                val = str(a["answer"]).strip()
                num = _years_num(val)
                value = (_pick_numeric(opts, num) if opts else val) if num is not None else None
                if value is not None:
                    out.update(proposal={"question": label, "kind": "years", "topic": "other", "value": value, "source": "stated",
                                         "fact_key": a.get("id"), **({"options": opts} if opts else {})},
                               match={"via": "saved_answer", "id": a.get("id"), "fact_value": f"{num:g}", "saved": val})
                    return out
                out["match"] = {"via": "saved_answer", "id": a.get("id"), "note": "saved answer is not a number of years or not one of the options"}
            out["needs"] = "answer"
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
    if not opts and _kind_of(q) == "text" and (t == "textarea" or OPEN_ENDED.search(label)):
        out["category"] = "open_ended"
        out["needs"] = "draft" if required else "skip"
        return out
    out["needs"] = "answer" if required else "skip"
    return out


def match(d: dict) -> dict:
    answers = [a for a in d.get("answers", []) if isinstance(a, dict)]
    profile = d.get("profile") or {}
    results = [resolve(q, answers, profile) for q in d.get("questions", []) if isinstance(q, dict)]
    return {
        "results": results,
        # Per-skill years for the answer gate's profile.skill_years on this run, with where each came from.
        "skill_years": {k: v[0] for k, v in skill_years_known(profile, answers).items()},
        "skill_years_from": {k: v[1].split(":")[0] for k, v in skill_years_known(profile, answers).items()},
        # Answers taken from the resume or LinkedIn: save each to the panel answer bank (record-answers) so the
        # next run reads it without looking again. The user can edit or remove it there.
        "found": [{"id": "src-" + _slug(r["match"]["field"]), "question": r["label"], "answer": str(r["proposal"]["value"]),
                   "source": "stated", "foundIn": r["match"]["via"], "factKey": r["match"]["field"], "pending": False,
                   **({"skill": r["skill"], "kind": "years"} if r.get("skill") else {})}
                  for r in results if r["proposal"] and r["match"] and r["match"].get("via") in SOURCES],
        "answered": sum(1 for r in results if r["proposal"]),
        "needs_answer": [r["label"] for r in results if r["needs"] == "answer"],
        "users_step": [r["label"] for r in results if r["needs"] == "user"],
        # Facts that back the proposals above, keyed by fact_key, for the answer gate's profile.facts on this run only.
        # A saved choice is given as the offered option it matched, so the gate compares like with like.
        "facts": {r["proposal"]["fact_key"]: r["match"]["fact_value"] for r in results
                  if r["proposal"] and r["proposal"].get("fact_key") and r["match"] and "fact_value" in r["match"]},
    }


def _slug(s: str, n: int = 60) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower()).strip("-")[:n].strip("-") or "question"


def gaps(d: dict) -> dict:
    """One pending answer per missing fact across all jobs of a run, merged into what the panel already holds.

    Input: answers (panel docs), now (ISO time), jobs: [{key, needs: [{label, kind?, skill?, options?}], denied: [{question,
    reason, skill?}]}] where `needs` are match results with needs "answer" (after resume and LinkedIn were tried) and
    `denied` are answer-gate denials. Output: writes [{id, doc}] to merge into `answers`, waiting {jobKey: [answer ids]}
    for the application's `waitingOn`, and reuse [{jobKey, id}] where an answer already exists (retry now)."""
    answers = {a["id"]: a for a in d.get("answers", []) if isinstance(a, dict) and a.get("id")}
    now = d.get("now", "")
    writes: dict[str, dict] = {}
    waiting: dict[str, list[str]] = {}
    reuse = []

    def want(job: str, aid: str, base: dict, label: str, force: bool = False):
        cur = answers.get(aid)
        if not force and cur and cur.get("pending") is not True and str(cur.get("answer", "")).strip():
            reuse.append({"jobKey": job, "id": aid})
            return
        doc = writes.get(aid) or {**base, **{k: v for k, v in (cur or {}).items() if k != "id"}}
        doc.setdefault("answer", "")
        doc.update(pending=True, source=doc.get("source") or "stated", askedAt=doc.get("askedAt") or now)
        jobs = list(dict.fromkeys([*(doc.get("jobs") or []), job]))
        doc["jobs"] = jobs[-200:]
        if label and label != doc.get("question"):
            al = [x for x in (doc.get("aliases") or []) if x != label]
            doc["aliases"] = (al + [label])[-20:]
        writes[aid] = doc
        waiting.setdefault(job, [])
        if aid not in waiting[job]:
            waiting[job].append(aid)

    bank = list(answers.values())
    for j in d.get("jobs", []):
        key = str(j.get("key", ""))
        for n in j.get("needs", []) or []:
            label = str(n.get("label", "")).strip()
            if not label:
                continue
            skill = n.get("skill")
            if skill:
                sk = canon_skill(skill)
                want(key, "years-" + _slug(sk, 40), {"question": f"Years of experience with {sk}", "kind": "years", "skill": sk}, label)
                continue
            force = False
            if n.get("kind") == "years":
                hit_doc = exact_years_answer(label, bank, include_pending=True)
                aid = hit_doc["id"] if hit_doc else _slug(label)
                if hit_doc and not hit_doc.get("pending"):
                    # The saved answer did not fit this form (not a number, or none of its options): ask again
                    # rather than handing back the same answer to fail the same way on every run.
                    num = _years_num(hit_doc.get("answer", ""))
                    opts = [o for o in n.get("options") or [] if isinstance(o, str)]
                    force = num is None or bool(opts and _pick_numeric(opts, num) is None)
            else:
                hit = saved_answer(label, bank, include_pending=True)
                aid = hit[0]["id"] if hit else _slug(label)
            base = {"question": label, "kind": n.get("kind") or ("choice" if n.get("options") else "text")}
            if n.get("needs") == "draft":
                base["kind"] = "essay"
            if n.get("options"):
                base["options"] = [o for o in n["options"] if isinstance(o, str)][:30]
            want(key, aid, base, label, force)
        for g in j.get("denied", []) or []:
            reason = str(g.get("reason", ""))
            if "rounding rule" in reason:
                want(key, "year-rounding", {"question": "A form takes whole years only and your experience has decimals: round nearest, up or down?",
                                            "kind": "choice", "options": ["nearest", "up", "down"], "profileField": "yearRounding"}, "")
            elif "not total experience" in reason:
                q = str(g.get("question", ""))
                sk = canon_skill(g["skill"]) if g.get("skill") else years_skill(q)
                if sk:
                    want(key, "years-" + _slug(sk, 40), {"question": f"Years of experience with {sk}", "kind": "years", "skill": sk}, q)
                elif q:
                    hit_doc = exact_years_answer(q, bank, include_pending=True)
                    want(key, hit_doc["id"] if hit_doc else _slug(q), {"question": q, "kind": "years"}, q)
            elif "no stated years" in reason and g.get("skill"):
                sk = canon_skill(g["skill"])
                want(key, "years-" + _slug(sk, 40), {"question": f"Years of experience with {sk}", "kind": "years", "skill": sk}, str(g.get("question", "")))
    return {"writes": [{"id": k, "doc": v} for k, v in writes.items()], "waiting": waiting, "reuse": reuse}


def ready(d: dict) -> dict:
    """Blocked applications whose waitingOn answers are now all answered, and profile fields those answers set."""
    answers = {a["id"]: a for a in d.get("answers", []) if isinstance(a, dict) and a.get("id")}
    done = {k for k, a in answers.items() if a.get("pending") is not True and str(a.get("answer", "")).strip()}
    retry = [a.get("id") for a in d.get("applications", []) if isinstance(a, dict) and a.get("status") == "blocked"
             and a.get("waitingOn") and all(w in done for w in a["waitingOn"])]
    patch = {}
    r = answers.get("year-rounding")
    if r and "year-rounding" in done and str(r["answer"]).strip().lower() in ("nearest", "up", "down"):
        patch["yearRounding"] = str(r["answer"]).strip().lower()
    return {"retry": retry, "profile_patch": patch}


def drafts(d: dict) -> dict:
    """Save written-answer drafts for the user's approval.

    Input: answers (panel docs), now, drafts: [{question, text, from: [resume|linkedin|profile|answers], id?, replace?}].
    A draft is written only from what those sources state and goes on the pending answer as `draft`; the answer itself
    stays empty until the user approves it on the panel, so nothing types it before then. An answer the user already
    gave is never replaced, and a draft already waiting is kept unless `replace` is true.
    Output: writes [{id, doc}], skipped [{question, why}]."""
    answers = {a["id"]: a for a in d.get("answers", []) if isinstance(a, dict) and a.get("id")}
    bank = list(answers.values())
    now = d.get("now", "")
    writes, skipped = [], []
    for x in d.get("drafts", []) or []:
        q = str(x.get("question", "")).strip()
        text = str(x.get("text", "")).strip()
        src = [s for s in (x.get("from") or []) if isinstance(s, str)]
        if not q:
            continue
        if not src or any(s not in DRAFT_FROM for s in src):
            skipped.append({"question": q, "why": "a draft must say which of resume, linkedin, profile or answers it was written from"})
            continue
        if not 20 <= len(text) <= 2000:
            skipped.append({"question": q, "why": "draft must be 20 to 2000 characters"})
            continue
        hit = saved_answer(q, bank, include_pending=True)
        aid = str(x.get("id") or (hit[0]["id"] if hit else _slug(q)))
        cur = answers.get(aid) or {}
        if cur.get("pending") is not True and str(cur.get("answer", "")).strip():
            skipped.append({"question": q, "why": "already answered by the user"})
            continue
        if cur.get("draft") and not x.get("replace"):
            skipped.append({"question": q, "why": "a draft is already waiting for the user"})
            continue
        doc = {"question": q, **{k: v for k, v in cur.items() if k != "id"}}
        doc.update(kind="essay", pending=True, answer="", draft=text, draftFrom=list(dict.fromkeys(src)), draftedAt=now,
                   source=doc.get("source") or "stated", askedAt=doc.get("askedAt") or now)
        writes.append({"id": aid, "doc": doc})
    return {"writes": writes, "skipped": skipped}


def main(argv: list[str]) -> int:
    cmds = {"match": match, "gaps": gaps, "ready": ready, "drafts": drafts}
    if len(argv) != 2 or argv[1] not in cmds:
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_answers.py match|gaps|ready|drafts"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(cmds[argv[1]](d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
