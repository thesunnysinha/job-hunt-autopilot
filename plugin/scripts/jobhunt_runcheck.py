#!/usr/bin/env python3
"""End-of-run check: python3 jobhunt_runcheck.py check < snapshot.json

Pure standard library, no network. The run-checker agent reads the panel, the scheduled task and (read only)
Drive link sharing, builds one snapshot, and this script decides pass, warn or fail per check. Exit 0 for
pass or warn, 3 for fail, 2 for invalid input.

Snapshot: {now, run, platforms[], inbox[], applications[], queue[], profile, contactsSaved, schedule, crawl, min_seconds, final, unfinished, stopped}
final: true only when the check is the run's own last step (a run still marked running then fails).
unfinished: a reason the runner knows the run did not finish (for example no report), which fails run_complete.
close: in the result when a run still marked running is checked with final or unfinished: set the run's status,
stopReason and savedNothing from it (on a recheck of an aborted run it holds savedNothing alone), and leave finishedAt unset so the next run's recovery rebuilds its totals.
stopped: the reason a runner stopped the run on purpose; a run its runner already marked skipped is then checked as skipped.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone

DONE = {"done", "failed", "skipped", "needs_attention"}
TAILOR_DECISIONS = ("tailored", "not_needed", "not_possible")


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
    prof = s.get("profile") if isinstance(s.get("profile"), dict) else {}
    now = _t(s.get("now")) or datetime.now(timezone.utc)
    started, finished = _t(run.get("startedAt")), _t(run.get("finishedAt"))
    status = run.get("status")
    out: list[dict] = []

    if not run.get("id") or not started:
        return {"status": "fail", "run_id": run.get("id"), "findings": [_f("run_recorded", "fail", "No run record with a start time. The run left no log.")], "user_actions": []}

    # A stop the runner made on purpose is checked as skipped, but only once the runner has marked its doc skipped:
    # a doc still running may be another run's, so it is checked as it is and never closed from here.
    stopped = s.get("stopped")
    if isinstance(stopped, str) and stopped.strip() and status == "skipped":
        return _wrap(run, [_f("skipped", "info", f"Run was stopped on purpose: {stopped.strip().rstrip('.')}.")])

    # final and unfinished are kept on the run's own check, so a later recheck of a run that did not finish still
    # fails. Only the runner's own last check passes final: true, so a relaunch that finished starts clean.
    prev = run.get("check") if s.get("final") is not True and isinstance(run.get("check"), dict) else {}
    final = s.get("final") is True or prev.get("final") is True
    unfinished = s.get("unfinished") if isinstance(s.get("unfinished"), str) and s["unfinished"].strip() else prev.get("unfinished")

    # run_complete. A run the runner knows did not finish is closed as aborted (close below), so the catch-up
    # check does not treat it as live (it is not made up on its own; the panel asks the user to run it again). finishedAt stays unset, so the next run's recovery still rebuilds its totals.
    saved = _saved(s, run)
    close = None
    if status == "running":
        if final or _text(unfinished):
            reason = _text(unfinished).rstrip(".").strip()
            why = f" ({reason})" if reason else ""
            out.append(_f("run_complete", "fail", _stopped_msg(saved, why), fix="Run it again with Run now." if not saved else "Run it again with Run now; what it saved is kept."))
            close = {"status": "aborted", "savedNothing": not saved,
                     "stopReason": (reason or "it stopped before writing its end") + "."}
        elif (now - started).total_seconds() > 3 * 3600:
            out.append(_f("run_complete", "fail", "Run is still marked running after 3 hours. It stalled or died before writing its end.", fix="Mark it failed and rerun."))
    elif status == "aborted":
        out.append(_f("run_complete", "fail", _stopped_msg(saved, ""), fix="Run it again with Run now." if not saved else "Run it again with Run now; what it saved is kept."))
        close = {"savedNothing": not saved}  # a recheck refreshes it, so the panel follows what the run saved
    elif status not in DONE:
        out.append(_f("run_complete", "fail", f"Run has status {status!r}, not done, needs_attention, failed or skipped."))
    elif not finished:
        out.append(_f("run_complete", "fail", "Run has no finish time."))
    elif status in ("done", "needs_attention") and (finished - started).total_seconds() < int(s.get("min_seconds", 120)):
        out.append(_f("run_complete", "fail", f"Run took {int((finished - started).total_seconds())} seconds. Too short to have synced, read mail and run lanes."))

    # A run its doc calls ended but whose runner knows it did not finish (recording wrote done, then the report
    # stopped) is closed as aborted too, but only on the runner's own check: a recheck keeps the doc as it is.
    fresh = _text(s.get("unfinished")).rstrip(".").strip()
    if status in ("done", "needs_attention") and fresh:
        out = [f for f in out if f["id"] != "run_complete"]
        out.append(_f("run_complete", "fail", _stopped_msg(saved, f" ({fresh})"), fix="Run it again with Run now." if not saved else "Run it again with Run now; what it saved is kept."))
        close = {"status": "aborted", "savedNothing": not saved, "stopReason": fresh + "."}
    if status != "skipped" and isinstance(unfinished, str) and unfinished.strip() and not any(f["id"] == "run_complete" for f in out):
        out.append(_f("run_complete", "fail", f"The run did not finish: {unfinished.strip().rstrip('.')}.", fix="Run it again with Run now; what it saved is kept."))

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
            if status not in ("done", "needs_attention"):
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
        if m.get("resumeLink") or m.get("attachResume"):
            out.append(_f("reply_sent", "fail" if stale else "warn", f"Approved reply to {who} not sent.", "claude",
                          "Attach the resume PDF and send the approved text (check-inbox section 3); a private Drive link is not a reason to hold it."))
        else:
            out.append(_f("reply_sent", "fail" if stale else "warn", f"Approved reply to {who} not sent and no reason is recorded.", "claude", "Send it or write why it is held."))

    # applications
    mine = [a for a in s.get("applications") or [] if a.get("runId") == run.get("id") and a.get("status") == "applied"]
    unver = [a for a in mine if not a.get("verified")]
    if unver:
        out.append(_f("applied_verified", "warn", f"{len(unver)} of {len(mine)} applied jobs have no verifier evidence."))
    if prof.get("trackerEnabled") and any(not a.get("loggedAt") for a in mine):
        out.append(_f("tracker_logged", "warn", "Some applied jobs are not logged in the tracker sheet."))
    tailoring = prof.get("tailorResume") in ("needed", "always")
    # Only records carrying this run id can be judged, so fewer of them than the run says it applied is a finding.
    claimed = int(max(_num(run.get("applied")), sum(_num(x.get("applied")) for x in lanes)))
    recorded = sum(1 for a in s.get("applications") or [] if a.get("runId") == run.get("id") and a.get("status") in ("applied", "rejected"))
    if claimed > recorded:
        out.append(_f("applied_recorded", "fail" if tailoring else "warn", f"The run counts {claimed} applied, but only {recorded} application record(s) carry its run id, so the rest cannot be checked.", "claude",
                      "Set runId and tailor on each application this run made, or correct the run and lane totals."))
    if not prof:
        out.append(_f("tailoring_recorded", "fail" if claimed or mine else "warn", "The check was given no profile, so it cannot tell whether tailoring was required.", "claude",
                      "Pass profile/main as profile in the snapshot and run the check again."))
    elif tailoring:
        silent, unsaved, skipped = [], [], []
        for a in mine:
            t = a.get("tailor") if isinstance(a.get("tailor"), dict) else {}
            who = str(a.get("company") or a.get("id"))
            if t.get("decision") not in TAILOR_DECISIONS or not _text(t.get("why")):
                silent.append(who)
            elif t["decision"] == "tailored" and not _text(a.get("resumeFile")):
                unsaved.append(who)
            elif t["decision"] == "not_needed" and prof["tailorResume"] == "always":
                skipped.append(who)
        if silent or unsaved or skipped:
            parts = [f"{len(names)} applied job(s) {what}, for example {names[0]}"
                     for names, what in ((silent, "do not say what was done about tailoring"), (unsaved, "say tailored but have no saved file"),
                                         (skipped, "say tailoring was not needed while it is set to always"))
                     if names]
            out.append(_f("tailoring_recorded", "fail", "; ".join(parts) + ".", "claude",
                          "Set tailor {decision, why} on each application from what was really sent; for a tailored one, save the file with drive-organizer and set resumeFile."))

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

    # jobs blocked on a form question must be tied to a pending answer, and be retried once it is answered
    ans = {a.get("id"): a for a in s.get("answers") or [] if isinstance(a, dict)}
    from jobhunt_answers import answered
    done = {k for k, a in ans.items() if answered({**a, "id": k})}
    asked = re.compile(r"\b(answer|question|years of|skill years|rounding|screening)\b", re.I)
    unlinked, stuck = [], []
    for a in s.get("applications") or []:
        if a.get("status") != "blocked":
            continue
        if a.get("waitingOn"):
            if a.get("runId") != run.get("id") and all(w in done for w in a["waitingOn"]):
                stuck.append(a.get("company") or a.get("id"))
        elif a.get("runId") == run.get("id") and (a.get("blockedKind") in ("answer", "needs_answer", "answers") or asked.search(str(a.get("reason") or ""))):
            unlinked.append(a.get("company") or a.get("id"))
    if unlinked:
        out.append(_f("answers_recorded", "fail", f"{len(unlinked)} job(s) blocked on a form question with no pending answer for you, for example {unlinked[0]}.", "claude",
                      "Look in the resume and LinkedIn first, then write the rest with jobhunt_answers.py gaps and set waitingOn (record-answers)."))
    if stuck:
        out.append(_f("answers_retried", "warn", f"{len(stuck)} job(s) have every answer they waited on but were not retried, for example {stuck[0]}.", "claude",
                      "Run jobhunt_answers.py ready at the start of the run and queue its retry list."))

    # board jobs that went to an employer site must be handed to the Company site lane, not left blocked
    ext = re.compile(r"\b(company site|company's site|external (?:site|link|apply)|apply on (?:the )?company|redirect(?:s|ed)? to)\b", re.I)
    dropped = [a.get("company") or a.get("id") for a in s.get("applications") or []
               if a.get("runId") == run.get("id") and a.get("status") in ("blocked", "failed") and a.get("platform") not in ("Company site", "company_site")
               and (a.get("blockedKind") in ("external", "upload") or (a.get("blockedKind") in (None, "", "other") and ext.search(str(a.get("reason") or ""))))]
    if dropped:
        out.append(_f("handover_used", "warn", f"{len(dropped)} board job(s) stopped at an employer site or an upload instead of going to the Company site lane, for example {dropped[0]}.", "claude",
                      "Return them in the lane's handover list (platform-runner) so the Company site lane applies in the same run."))
    # Queue first: a link the user added before this run is taken by it, or carries this run's reason for waiting.
    if status in ("done", "needs_attention", "failed"):
        left, stuck_q, yours = [], [], []
        # A link routed to a platform that is on and signed in waits for that platform's next lane, not for the user.
        live = {str(p.get(k) or "").strip().lower() for p in s.get("platforms") or [] if p.get("enabled", True) and p.get("loginStatus") == "ok"
                for k in ("id", "name")} - {""}
        for q in s.get("queue") or []:
            if not isinstance(q, dict):
                continue
            route = str(q.get("routeTo") or "").strip()
            if q.get("status") == "in_progress":
                stuck_q.append(q)
            elif (q.get("status") == "pending" or (q.get("status") == "blocked" and route)) and (added := _t(q.get("addedAt"))) is not None and added < started:
                # Pending links and links sent back with routeTo were all given to this run's plan.
                if not (q.get("lastRunId") == run.get("id") and str(q.get("result") or "").strip()):
                    left.append(q)
                elif q.get("status") == "pending" or route.lower() not in live:
                    yours.append(q)
        if left:
            out.append(_f("queue_first", "warn" if status == "failed" else "fail",
                          f"{len(left)} queued link(s) added before this run were left pending with no reason, for example {left[0].get('url') or left[0].get('id')}.", "claude",
                          "Every queue link a run does not take gets this run's lastRunId and a one-line result: the plan's queue_unrouted items, and links a lane never reached, as run-pipeline Queue first says."))
        if stuck_q:
            out.append(_f("queue_closed", "warn", f"{len(stuck_q)} queued link(s) are still in progress after the run ended, for example {stuck_q[0].get('url') or stuck_q[0].get('id')}.", "claude",
                          "Run jobhunt_workflow.py recover at the start of the next run; it sends them back to their lane (blocked with routeTo), so the next plan takes them."))
        if yours:
            actions.append(f"{len(yours)} queued link(s) are waiting: " + "; ".join(str(q.get("result")).strip()[:90] for q in yours[:4]))
    subs = [a for a in s.get("applications") or [] if a.get("status") == "to_submit"]
    if subs:
        actions.append(f"Submit {len(subs)} LinkedIn application(s) that are filled and saved: open each from Your turn and press Submit.")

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
    # Referrals need people to ask: with none saved every job is applied to directly, which the user may not expect.
    if prof and s.get("contactsSaved") == 0:
        from jobhunt_referrals import settings_of
        if settings_of({"settings": {"referralMode": prof.get("referralMode")}})["mode"] != "off":
            fix = "Add the people who can refer you in the panel (Referrals), or set referrals to off."
            out.append(_f("referral_contacts", "info", "Referrals are on but no contacts are saved, so every job is applied to directly.", "user", fix))
            actions.append(fix)
    # screening questions waiting for the user (one pending answer each, shared by every job that asked it)
    pend = [a for a in s.get("answers") or [] if isinstance(a, dict) and a.get("pending") and not str(a.get("answer") or "").strip()]
    if pend:
        n = sum(len(a.get("jobs") or []) for a in pend)
        out.append(_f("questions_open", "warn", f"{len(pend)} form question(s) wait for your answer and hold {n} job(s).", "user",
                      "Answer them once in the panel (Answers, Waiting for your answer). Those jobs retry by themselves on the next run."))
        actions.append(f"Answer {len(pend)} waiting question(s) in the panel: " + "; ".join(str(a.get("question") or a.get("id"))[:60] for a in pend[:6]))
    res = _wrap(run, out, actions)
    if close:
        res["close"] = close
    return res


def _text(v):
    return v.strip() if isinstance(v, str) else ""


def _saved(s, run):
    """True when the run applied, blocked or filled anything: such an application with its run id, or a total on its doc."""
    if any(a.get("runId") == run.get("id") and a.get("status") in ("applied", "blocked", "to_submit")
           for a in s.get("applications") or [] if isinstance(a, dict)):
        return True
    return any(_num(run.get(k)) > 0 for k in ("applied", "blocked", "toSubmit"))


def _num(v):
    if isinstance(v, bool):
        return 0
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0


def _stopped_msg(saved, why):
    if saved:
        return f"The run stopped before finishing{why}. It was closed as aborted, and what it saved is kept."
    return f"The run stopped before finishing{why} and saved nothing: it applied to nothing, blocked nothing and filled nothing for you to submit."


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
