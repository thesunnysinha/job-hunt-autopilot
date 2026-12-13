#!/usr/bin/env python3
"""End-of-run check: python3 jobhunt_runcheck.py check < snapshot.json

Pure standard library, no network. The run-checker agent reads the panel, the scheduled task and (read only)
Drive link sharing, builds one snapshot, and this script decides pass, warn or fail per check. Exit 0 for
pass or warn, 3 for fail, 2 for invalid input.

Snapshot: {now, run, platforms[], inbox[], applications[], profile, schedule, crawl, min_seconds}
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

DONE = {"done", "failed", "skipped"}


def _t(ts):
    try:
        d = datetime.fromisoformat(str(ts or "").replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _f(fid, sev, msg, who="claude", fix=""):
    return {"id": fid, "severity": sev, "message": msg, "for": who, "fix": fix}


def _overlap(lanes):
    spans = sorted((a, b) for a, b in ((_t(x.get("startedAt")), _t(x.get("finishedAt"))) for x in lanes) if a and b)
    return any(spans[i][1] > spans[i + 1][0] for i in range(len(spans) - 1))


def check(s: dict) -> dict:
    run = s.get("run") or {}
    prof = s.get("profile") or {}
    now = _t(s.get("now")) or datetime.now(timezone.utc)
    started, finished = _t(run.get("startedAt")), _t(run.get("finishedAt"))
    status = run.get("status")
    out: list[dict] = []

    if not run.get("id") or not started:
        return {"status": "fail", "run_id": run.get("id"), "findings": [_f("run_recorded", "fail", "No run record with a start time. The run left no log.")], "user_actions": []}

    # run_complete
    if status == "running":
        if (now - started).total_seconds() > 3 * 3600:
            out.append(_f("run_complete", "fail", "Run is still marked running after 3 hours. It stalled or died before writing its end.", fix="Mark it failed and rerun."))
    elif status not in DONE:
        out.append(_f("run_complete", "fail", f"Run has status {status!r}, not done, failed or skipped."))
    elif not finished:
        out.append(_f("run_complete", "fail", "Run has no finish time."))
    elif status == "done" and (finished - started).total_seconds() < int(s.get("min_seconds", 120)):
        out.append(_f("run_complete", "fail", f"Run took {int((finished - started).total_seconds())} seconds. Too short to have synced, read mail and run lanes."))

    if status == "skipped":
        return _wrap(run, out + [_f("skipped", "info", run.get("note") or "Run was skipped on purpose.")])

    # lanes
    lanes = run.get("lanes") or []
    by = {x.get("platform"): x for x in lanes}
    for p in s.get("platforms") or []:
        if not p.get("enabled", True) or p.get("loginStatus") != "ok":
            continue
        lane = by.get(p.get("id"))
        if not lane:
            if status != "done":
                continue
            out.append(_f("lane_ran", "fail", f"{p['id']} is enabled and logged in but has no lane in this run."))
        elif not (lane.get("startedAt") and lane.get("finishedAt")):
            out.append(_f("lane_times", "warn", f"{p['id']} lane has no start and finish times, so parallel or sequential cannot be proven."))
        if lane and lane.get("status") == "failed":
            out.append(_f("lane_failed", "warn", f"{p['id']} lane failed: {lane.get('note') or run.get('note') or 'no reason recorded'}.", "user" if p["id"] == "linkedin" else "claude"))
    if lanes and run.get("applied") is not None and sum(int(x.get("applied") or 0) for x in lanes) != int(run["applied"]):
        out.append(_f("lane_totals", "warn", "Lane applied counts do not add up to the run total."))
    mode = run.get("mode")
    if lanes and all(x.get("startedAt") and x.get("finishedAt") for x in lanes):
        real = "parallel" if _overlap(lanes) else "sequential"
        if mode and mode != real:
            out.append(_f("mode_matches", "warn", f"Run says {mode} but lane times show {real}."))
    if not mode and lanes:
        out.append(_f("mode_matches", "warn", "Run did not record parallel or sequential."))

    # sync
    if not run.get("syncRan"):
        out.append(_f("sync_ran", "fail", "Platform sync did not run this run."))
    else:
        for p in s.get("platforms") or []:
            if p.get("enabled", True) and p.get("loginStatus") == "ok":
                c = _t((p.get("sync") or {}).get("checkedAt"))
                if not c or c < started:
                    out.append(_f("sync_fresh", "fail", f"{p['id']} was not synced in this run."))

    # mail
    if run.get("emailsChecked") is None:
        out.append(_f("mail_checked", "warn", "Run did not record how many emails it checked."))
    actions: list[str] = []
    for m in s.get("inbox") or []:
        if m.get("draftStatus") != "approved" or m.get("sentAt"):
            continue
        ap = _t(m.get("approvedAt"))
        who = m.get("company") or m.get("fromName") or m.get("id")
        stale = bool(ap and ap < started)
        if str(m.get("heldReason") or "").strip():
            out.append(_f("reply_held", "info", f"Approved reply to {who} is held on purpose: {str(m['heldReason']).strip()}"))
            continue
        if m.get("resumeLink") and m.get("resumeShared") is False:
            msg = f"Approved reply to {who} not sent: the resume Drive link is private, so the recruiter cannot open it."
            fix = 'In Drive set the resume to "Anyone with the link: Viewer". The next run sends it.'
            out.append(_f("reply_sent", "fail" if stale else "warn", msg, "user", fix))
            actions.append(f"{who}: {fix}")
        elif m.get("resumeLink") and m.get("resumeShared") is None:
            out.append(_f("reply_sent", "fail" if stale else "warn", f"Approved reply to {who} not sent and link sharing was not checked.", "claude", "Check the link sharing read only, then send or hold with a reason."))
        else:
            out.append(_f("reply_sent", "fail" if stale else "warn", f"Approved reply to {who} not sent and no reason is recorded.", "claude", "Send it or write why it is held."))

    # applications
    mine = [a for a in s.get("applications") or [] if a.get("runId") == run.get("id") and a.get("status") == "applied"]
    unver = [a for a in mine if not a.get("verified")]
    if unver:
        out.append(_f("applied_verified", "warn", f"{len(unver)} of {len(mine)} applied jobs have no verifier evidence."))
    if prof.get("trackerEnabled") and any(not a.get("loggedAt") for a in mine):
        out.append(_f("tracker_logged", "warn", "Some applied jobs are not logged in the tracker sheet."))

    # blocked records must be actionable (company, role, page link, kind, next step, a real reason)
    vague = {"needs login", "login required", "blocked", "failed", "error", "needs sign up", "needs signup", "needs user", "company site needs login"}
    thin_now, thin_old = [], []
    for a in s.get("applications") or []:
        if a.get("status") not in ("blocked", "failed"):
            continue
        lacks = [k for k, ok in (
            ("role", a.get("role") and str(a["role"]).lower() not in ("role not recorded", "unknown")),
            ("page link", a.get("status") == "failed" or str(a.get("blockedUrl") or a.get("link") or "").startswith("https://")),
            ("kind", a.get("blockedKind")),
            ("next step", a.get("nextStep")),
            ("clear reason", len(str(a.get("reason") or "").split()) >= 5 and str(a.get("reason")).strip(" .").lower() not in vague),
        ) if not ok]
        if lacks:
            (thin_now if a.get("runId") == run.get("id") else thin_old).append(f"{a.get('company') or a.get('id')} (missing {', '.join(lacks)})")
    if thin_now:
        out.append(_f("blockers_actionable", "fail", "Blocked this run without enough detail to act on: " + "; ".join(thin_now[:5]) + ".", "claude", "Reopen the page, read the role and link, and rewrite the record through the transition gate."))
    if thin_old:
        out.append(_f("blockers_old", "warn", f"{len(thin_old)} older blocked records are too thin to act on, for example {thin_old[0]}.", "claude", "Rewrite from the saved link if there is one; otherwise ask the user for the link or to dismiss the row."))

    # exploring
    if prof.get("keepExploring") and prof.get("exploreWebCrawler"):
        c = _t((s.get("crawl") or {}).get("lastRunAt"))
        if not c or c < started:
            out.append(_f("explore_ran", "warn", "Web crawler is on but did not run this run."))

    # schedule
    sch = s.get("schedule") or {}
    if run.get("trigger") == "scheduled" and not sch:
        out.append(_f("schedule_alive", "warn", "The run is scheduled but the check was given no schedule data, so the task was not verified.", "claude", "Read the saved task from the scheduled-task list and pass found, enabled and nextRunAt."))
    elif run.get("trigger") == "scheduled" or sch:
        nxt = _t(sch.get("nextRunAt"))
        if not sch.get("found"):
            out.append(_f("schedule_alive", "fail", "The scheduled task no longer exists.", "claude", "Run setup-schedule."))
        elif not sch.get("enabled"):
            out.append(_f("schedule_alive", "fail", "The scheduled task is disabled.", "user", "Turn it on in Schedule."))
        elif not nxt or nxt <= now:
            out.append(_f("schedule_alive", "warn", "The scheduled task has no upcoming run time."))
    # screening questions waiting for the user (one pending answer each, shared by every job that asked it)
    pend = [a for a in s.get("answers") or [] if isinstance(a, dict) and a.get("pending") and not str(a.get("answer") or "").strip()]
    if pend:
        n = sum(len(a.get("jobs") or []) for a in pend)
        out.append(_f("questions_open", "warn", f"{len(pend)} form question(s) wait for your answer and hold {n} job(s).", "user",
                      "Answer them once in the panel (Answers, Waiting for your answer). Those jobs retry by themselves on the next run."))
        actions.append(f"Answer {len(pend)} waiting question(s) in the panel: " + "; ".join(str(a.get("question") or a.get("id"))[:60] for a in pend[:6]))
    return _wrap(run, out, actions)


def _wrap(run, findings, actions=None):
    sev = {f["severity"] for f in findings}
    st = "fail" if "fail" in sev else "warn" if "warn" in sev else "pass"
    return {"status": st, "run_id": run.get("id"), "findings": findings, "user_actions": actions or [], "checkedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[1] != "check":
        print(json.dumps({"error": "usage: jobhunt_runcheck.py check < snapshot.json"}))
        return 2
    try:
        res = check(json.loads(sys.stdin.read()))
    except (ValueError, TypeError, AttributeError, KeyError) as e:
        print(json.dumps({"error": f"invalid snapshot: {e}"}))
        return 2
    print(json.dumps(res))
    return 3 if res["status"] == "fail" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
