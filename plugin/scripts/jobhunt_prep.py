#!/usr/bin/env python3
"""Interview prep packs: python3 jobhunt_prep.py plan|pack < input.json

plan  input {now, inbox: [...], applications: [...], preps: [...]}
      Lists interview invites from the panel inbox that need a prep pack: category interview_invite (or any item
      with a schedule) whose schedule.start is in the future, and no prep yet, or a prep made for another time.
      Each item names the matching application, by applicationId or else by company (and role when both have one).
      Output {due: [{threadId, company, role, start, applicationId, reason}], skipped: [{threadId, reason}]}.

pack  input {now, invite, application, profile, answers, posting_text, company_notes}
      invite         the inbox doc (threadId or id, company, role, schedule {start, tz, mode, link, location}, gmailLink)
      application    the matching application doc or null (id, company, role, url, resumeFile, coverFile, driveFolder,
                     description or postingText)
      profile        the gate profile shape: roles, keywords, skill_years {skill: years}, total_exp, notice_days,
                     ctc_expected, locations
      answers        panel answers [{question, answer, source}] (answers already given on forms)
      posting_text   the job description, already cleaned by jobhunt_posting.py (optional)
      company_notes  [{fact, source}] read from the company's own site; a note without an https source is dropped
      Output: the prep doc for preps/{threadId}, with a markdown version. Every line comes from the inputs. Likely
      questions are templates filled with the user's own facts; nothing is invented and nothing is sent.

Stdlib only.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from jobhunt.skillyears import skill_cap  # noqa: E402
from jobhunt_followups import _same_company, _when  # noqa: E402

INVITE = {"interview_invite", "assessment"}
# Common skills in AI and software roles; a posting that names one the profile lacks gets a "be ready to say so" line.
VOCAB = ["python", "java", "javascript", "typescript", "golang", "rust", "c++", "sql", "fastapi", "django", "flask", "react",
         "node.js", "pytorch", "tensorflow", "scikit-learn", "langchain", "langgraph", "llamaindex", "rag", "llm", "llms",
         "nlp", "computer vision", "machine learning", "deep learning", "generative ai", "prompt engineering", "fine-tuning",
         "vector database", "pinecone", "weaviate", "faiss", "elasticsearch", "kafka", "spark", "airflow", "docker",
         "kubernetes", "aws", "gcp", "azure", "terraform", "ci/cd", "mlops", "redis", "postgresql", "mongodb",
         "microservices", "system design", "graphql", "rest api"]
SENIOR = re.compile(r"\b(senior|sr\.?|lead|staff|principal|architect|manager|head)\b", re.I)
NUMERIC = [("total_exp", re.compile(r"total|overall|years of experience|experience in years", re.I)),
           ("notice", re.compile(r"notice", re.I)),
           ("ctc_expected", re.compile(r"expected (ctc|salary|compensation)|salary expectation", re.I)),
           ("ctc_current", re.compile(r"current (ctc|salary|compensation)", re.I))]


def _norm(s) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+#./ -]", " ", str(s or "").lower())).strip()


def _has(blob: str, term: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(_norm(term))}(?![a-z0-9])", blob) is not None


def _list(v) -> list[str]:
    if isinstance(v, str):
        return [x.strip() for x in re.split(r"[,\n;]", v) if x.strip()]
    return [str(x).strip() for x in v or [] if str(x).strip()]


def _tid(m: dict) -> str:
    return str(m.get("threadId") or m.get("id") or "")


def _start(m: dict):
    return _when((m.get("schedule") or {}).get("start"))


def match_application(invite: dict, apps: list[dict]) -> dict | None:
    aid = invite.get("applicationId")
    if aid:
        hit = next((a for a in apps if str(a.get("id")) == str(aid)), None)
        if hit:
            return hit
    same = [a for a in apps if _same_company(a.get("company"), invite.get("company"))]
    if invite.get("role") and len(same) > 1:
        role = _norm(invite["role"])
        exact = [a for a in same if _norm(a.get("role")) == role]
        same = exact or same
    same.sort(key=lambda a: str(a.get("appliedAt") or a.get("date") or ""), reverse=True)
    return same[0] if same else None


def plan(d: dict) -> dict:
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    apps = d.get("applications") or []
    preps = {str(p.get("id") or p.get("threadId")): p for p in d.get("preps") or []}
    out = {"due": [], "skipped": []}
    for m in d.get("inbox") or []:
        tid = _tid(m)
        start = _start(m)
        if not tid or (m.get("category") not in INVITE and not start):
            continue
        if not start:
            out["skipped"].append({"threadId": tid, "reason": "no interview time in the email"})
            continue
        if start <= now:
            continue
        old = preps.get(tid)
        old_start = _when((old or {}).get("interviewAt"))
        if old and old_start and abs((old_start - start).total_seconds()) < 60:
            continue
        app = match_application(m, apps)
        out["due"].append({"threadId": tid, "company": m.get("company") or "", "role": m.get("role") or (app or {}).get("role") or "",
                           "start": start.isoformat(), "applicationId": (app or {}).get("id"),
                           "reason": "time changed" if old else "new invite"})
    out["due"].sort(key=lambda x: x["start"])
    return out


def _fmt_years(v) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return str(v)
    return str(int(f)) if f.is_integer() else f"{f:g}"


def _given(answers: list[dict]) -> list[dict]:
    out, seen = [], set()
    for a in answers or []:
        q, ans = str(a.get("question") or ""), a.get("answer")
        if ans in (None, "") or str(a.get("source") or "") in {"pending", "rejected"}:
            continue
        for key, rx in NUMERIC:
            if key not in seen and rx.search(q):
                seen.add(key)
                out.append({"topic": key, "question": q, "answer": str(ans)})
    return out


def pack(d: dict) -> dict:
    now = _when(d.get("now")) or datetime.now(timezone.utc)
    inv = d.get("invite") or {}
    app = d.get("application") or {}
    p = d.get("profile") or {}
    sched = inv.get("schedule") or {}
    company = inv.get("company") or app.get("company") or ""
    role = inv.get("role") or app.get("role") or ""
    posting = str(d.get("posting_text") or app.get("description") or app.get("postingText") or "")
    blob = " " + _norm(posting) + " "
    # Same cap as screening answers: never more than total experience, AI skills never more than aiExp.
    years = {str(k): skill_cap(k, v, p.get("total_exp"), p.get("ai_exp")) for k, v in (p.get("skill_years") or {}).items()}
    mine = list(dict.fromkeys([*years.keys(), *_list(p.get("keywords"))]))
    matched = [s for s in mine if posting and _has(blob, s)]
    mine_n = {_norm(s) for s in mine}
    gaps = [t for t in VOCAB if posting and _has(blob, t) and _norm(t) not in mine_n][:5]
    notes = [{"fact": str(n.get("fact") or "").strip()[:300], "source": n.get("source")} for n in d.get("company_notes") or []
             if str(n.get("fact") or "").strip() and str(n.get("source") or "").startswith("https://")][:8]

    qs = [{"q": "Tell me about yourself.", "why": "Almost every first round opens with it.",
           "yourFacts": [f"{_fmt_years(p['total_exp'])} years total experience"] if p.get("total_exp") not in (None, "") else []}]
    if company:
        qs.append({"q": f"Why {company}?", "why": "Interviewers check that you know the company.",
                   "yourFacts": [n["fact"] for n in notes[:2]]})
    if role:
        qs.append({"q": f"Why this {role} role, and why now?", "why": "Checks the move makes sense for you.", "yourFacts": []})
    for s in matched[:5]:
        y = years.get(s)
        qs.append({"q": f"Walk me through a project where you used {s}.", "why": "The posting names it and so does your profile.",
                   "yourFacts": [f"{_fmt_years(y)} years of {s} in your profile"] if y not in (None, "") else []})
    for g in gaps:
        qs.append({"q": f"Have you worked with {g}?", "why": "The posting names it; your profile does not.",
                   "yourFacts": ["Not in your profile. Say so plainly and name the closest thing you have used."]})
    if SENIOR.search(role):
        qs.append({"q": "Tell me about a time you led a technical decision or mentored someone.",
                   "why": "Senior and lead roles test ownership.", "yourFacts": []})
    given = _given(d.get("answers") or [])
    if given:
        qs.append({"q": "Can you confirm your notice period and expected pay?",
                   "why": "Recruiters compare this with what the form said.",
                   "yourFacts": [f"Form answer to \"{g['question']}\": {g['answer']}" for g in given]})

    checklist = ["Re-read the job posting and the resume version you sent."]
    if app.get("resumeFile"):
        checklist.append("Open the tailored resume you applied with (linked above).")
    if sched.get("link"):
        checklist.append("Test the meeting link, camera and microphone 15 minutes early.")
    elif (sched.get("mode") or "").lower() in {"onsite", "in person", "in-person", "office"} or sched.get("location"):
        checklist.append("Plan the route and carry a printed resume and an ID.")
    checklist.append("Keep the numbers you gave on forms consistent.")
    ask = ["What would success look like in the first 90 days?", "How is the team split between building and maintaining?",
           "What are the next steps after this round?"]

    doc = {"id": _tid(inv), "threadId": _tid(inv), "company": company, "role": role,
           "interviewAt": sched.get("start") or "", "tz": sched.get("tz") or "", "mode": sched.get("mode") or "",
           "link": sched.get("link") or "", "location": sched.get("location") or "", "gmailLink": inv.get("gmailLink") or "",
           "applicationId": app.get("id"), "jobLink": app.get("url") or "", "resumeFile": app.get("resumeFile") or "",
           "coverFile": app.get("coverFile") or "", "driveFolder": app.get("driveFolder") or "",
           "matchedSkills": matched, "gapSkills": gaps, "companyNotes": notes, "givenOnForms": given,
           "likelyQuestions": qs, "checklist": checklist, "questionsToAsk": ask,
           "postingSeen": bool(posting), "generatedAt": now.isoformat().replace("+00:00", "Z")}
    doc["markdown"] = markdown(doc)
    return doc


def markdown(doc: dict) -> str:
    title = " - ".join(x for x in (doc["company"], doc["role"]) if x) or "Interview"
    when = " ".join(x for x in (doc["interviewAt"], f"({doc['tz']})" if doc["tz"] else "", doc["mode"]) if x)
    lines = [f"# Interview prep: {title}", "", f"When: {when}" if when else "When: not in the email"]
    for label, key in (("Where", "location"), ("Join link", "link"), ("Job posting", "jobLink"), ("Resume sent", "resumeFile"),
                       ("Cover letter sent", "coverFile"), ("Drive folder", "driveFolder"), ("Invite email", "gmailLink")):
        if doc.get(key):
            lines.append(f"{label}: {doc[key]}")
    if doc["companyNotes"]:
        lines += ["", "## About the company"] + [f"- {n['fact']} ({n['source']})" for n in doc["companyNotes"]]
    if doc["matchedSkills"]:
        lines += ["", "## Skills the posting and your profile share", "- " + ", ".join(doc["matchedSkills"])]
    if not doc["postingSeen"]:
        lines += ["", "The job posting was not available, so skill questions are missing."]
    lines += ["", "## Likely questions"]
    for q in doc["likelyQuestions"]:
        lines.append(f"- {q['q']} ({q['why']})")
        lines += [f"  - {f}" for f in q["yourFacts"]]
    lines += ["", "## Checklist"] + [f"- {c}" for c in doc["checklist"]]
    lines += ["", "## Questions to ask them"] + [f"- {a}" for a in doc["questionsToAsk"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[1] not in {"plan", "pack"}:
        print(json.dumps({"ok": False, "reasons": ["usage: jobhunt_prep.py plan|pack"]}))
        return 2
    try:
        d = json.loads(sys.stdin.read() or "{}")
    except json.JSONDecodeError as e:
        print(json.dumps({"ok": False, "reasons": [f"invalid JSON: {e}"]}))
        return 2
    print(json.dumps(plan(d) if argv[1] == "plan" else pack(d), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
