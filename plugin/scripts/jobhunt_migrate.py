#!/usr/bin/env python3
"""Upgrade planner. Stdlib only.

  jobhunt_migrate.py plan --from <version|none> [--have collection,collection,...]
  jobhunt_migrate.py notice            (SessionStart hook: tells Claude when the plugin changed)
  jobhunt_migrate.py mark              (record the current version as handled on this machine)

`plan` lists only what an existing user is missing since their version. Steps are idempotent, and only
steps with needs_user=true may produce a question; everything the user already answered is kept.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# (version introduced, id, description, collection that proves it exists, ask the user?, question)
MIGRATIONS = [
    ("0.10.0", "queue", "Job queue section and queue collection", "queue", False, ""),
    ("0.11.0", "inbox_memory_handoffs", "Inbox, memory, hand-offs and run history collections", "memory", False, ""),
    ("0.11.0", "schedule_doc", "Schedule document the panel timer reads", "schedule", True,
     "How often and for how long should the hunt run? (setup-schedule)"),
    ("0.12.0", "accounts_sync", "Accounts collection and Platform sync data", "accounts", False, ""),
    ("0.12.0", "dashboard", "Republish the newest panel design over the same link", "", False, ""),
    ("0.13.0", "blocked_replies", "Blocked jobs gain page link, screenshot and a reply box (panel republish)", "", False, ""),
    ("0.14.0", "link_check", "Link verdict shown in the application detail (panel republish)", "", False, ""),
    ("0.27.0", "recruiter_questions", "Each run answers pending recruiter questions on Cutshort, Naukri and other platforms from the profile; new answerRecruiterQuestions setting, on by default", "", False, ""),
    ("0.27.0", "reply_sorting", "Inbox splits real recruiter replies from automatic confirmations and job alerts, real ones first (panel republish)", "", False, ""),
    ("0.27.0", "chrome_when_signed_out", "A platform signed out in the run browser switches to the user's Chrome when it is connected; new useChromeWhenSignedOut setting, on by default", "", False, ""),
    ("0.27.0", "catch_up", "Hourly catch-up check makes up a scheduled run that stopped or was missed (setup-schedule creates it); new catchUpMissedRuns setting", "", False, ""),
    ("0.27.0", "answer_gaps", "Unanswered screening questions are saved for the user and their answers reused; new noticeOptionRule setting left unset for the user", "", False, ""),
    ("0.29.0", "fit_score", "Jobs get a 1 to 5 fit score with a confidence line and reposts are caught by listing id; new minFitScore setting, off by default", "", False, ""),
    ("0.37.0", "inbox_fixes", "Approved replies are sent on every run with your resume PDF attached instead of being held for a private Drive link; Inbox lists drafts waiting for you first; every sidebar section shows how many items wait (panel republish)", "dashboard", False, ""),
    ("0.38.0", "answers_from_resume_linkedin", "A missing form detail is looked for in your resume, then your LinkedIn profile, and saved to Answers with where it came from; only what neither states is asked once, years for one skill are one question however forms word it, and jobs waiting on an answer retry by themselves once you answer (panel republish)", "dashboard", False, ""),
    ("0.39.0", "your_turn_and_handover", "Board jobs that send you to the company site, or need a resume upload, go to the Company site lane in the same run (uploads from your Chrome); LinkedIn Easy Apply is filled and saved for you to submit by default (new setting: who presses Submit); Needs attention becomes Your turn, one list with questions, reply drafts and LinkedIn submits (panel republish)", "dashboard", False, ""),
    ("0.40.0", "run_hygiene", "Walk-ins and drives whose date has passed, closed apply-by dates and join-by dates your notice cannot meet are skipped at discovery, as are dead Foundit external links; a run that stops halfway keeps its totals; each application is confirmed right after submit; old blocked rows are put away after 7 days with their link kept (panel republish)", "dashboard", False, ""),
    ("0.41.0", "data_first_and_written_drafts", "Hirist, Foundit, Naukri and Wellfound are read through the site's own data first; every application is confirmed in the platform's applied list; open-ended questions get a draft from your resume and LinkedIn that waits for your approval on the Answers tab (panel republish)", "dashboard", False, ""),
    ("0.42.0", "fewer_human_checks", "Each site is paced with varied waits and rested after repeated human checks, the crawler follows robots.txt, a job at a check is parked with its answers kept or sent another way, and the checks left wait together on Your turn with an I cleared it button (panel republish)", "dashboard", False, ""),
    ("0.43.0", "company_invites", "Each run reads the jobs companies invited you to (Cutshort's invites and the like) before searching; they still pass the fit and answer checks; new applyToInvites setting, on by default (panel republish, scheduled prompt refresh)", "", False, ""),
    ("0.43.0", "always_allow", "Next to Allow, the panel now has Always allow for uploads of your base resume, profile updates and following companies; sends, new accounts and terms still ask each time (panel republish)", "dashboard", False, ""),
    ("0.43.0", "recruiter_outreach", "New Outreach section: when you turn recruiter outreach on (Settings), each run finds recruiters through LinkedIn hiring posts and drafts a short note for each; you approve, edit or skip each one, and only the text you approved goes, to the person you approved it for (panel republish, scheduled prompt refresh)", "dashboard", False, ""),
    ("0.43.0", "telegram_panel", "Telegram on the panel: Settings has a Telegram card with your bot's status, the setup steps and the exact command for your computer, with a Telegram on or off switch; the bot token is still typed only in Terminal (panel republish, scheduled prompt refresh)", "dashboard", False, ""),
    ("0.43.0", "run_lock", "Only one run works at a time: each run takes a run lock on the panel and keeps it alive, and the lock of a run that stopped frees itself 75 minutes after its last sign of life; a Codex panel is redeployed so it can keep the lock (scheduled and catch-up prompt refresh, panel republish)", "dashboard", False, ""),
    ("0.43.1", "settings_section", "Settings has its own page in the sidebar: how the hunt runs (applying, limits, exploring, referrals, outreach, Telegram, Always allow, Drive and tracker) is there, and Profile keeps only facts about you and your resume; every saved value stays as it was (panel republish)", "dashboard", False, ""),
    ("0.43.2", "sidebar_groups", "The sidebar groups related pages together: Today (Overview, Your turn), Jobs (Job queue, Applications, Documents, Insights), Messages (Inbox, Referrals, Outreach), Sites and accounts (Platforms, Platform sync, Accounts), About you (Profile, Answers) and How it runs (Settings, Schedule, Memory); every page and saved value stays as it was (panel republish)", "dashboard", False, ""),
    ("0.36.0", "form_recipes", "Forms the hunt has already got through are saved as recipes (labels and sources, never your answers) and replayed next time from your current answers. See them, and turn any off, in Platforms, Saved form recipes.", "dashboard", False, ""),
    ("0.35.0", "interview_prep", "Upcoming interviews in the Inbox now get a prep pack: the role, short company notes with sources, the resume you sent, the numbers you gave on forms and likely questions built from your profile. Open it with Prep pack next to the interview.", "dashboard", False, ""),
    ("0.33.0", "first_run_settings", "Optional plugin options at install (target roles, locations, experience, notice period, quick apply only, job sites at the same time, minutes per run, referrals) prefill empty profile fields during setup; nothing changes for a profile that is already filled", "", False, ""),
    ("0.32.0", "safer_approvals", "Resume uploads without asking now cover only the resume version you allow on the panel (Profile, Resume uploads): if you had the old switch on, Needs attention asks you to allow your current resume once; lanes write heartbeats to a new lanes collection so a crashed lane frees its claims and queue links (panel republish, scheduled prompt refresh)", "", False, ""),
    ("0.31.0", "run_checker", "Every run ends with an independent run check (pass, warn or fail) shown in Needs attention, blocked jobs show the next step and who takes it, and a new yearRounding setting decides whole-number years fields, exact (ask once) by default (panel republish, scheduled prompt refresh)", "", False, ""),
    ("0.30.0", "referrals", "New Referrals section: ask saved contacts in waves of 10, follow up every 24 hours at most 3 times while asking the next 10, LinkedIn connection requests within daily caps, thank everyone once someone refers, then apply directly once the posting is checked open; referrals, referral_asks and contacts collections, on by default, nothing sent without approval (panel republish, scheduled prompt refresh)", "", False, ""),
    ("0.29.0", "follow_ups", "A follow-up is drafted for your approval after followUpDays (default 7) with no reply; nothing is sent without approval (scheduled prompt refresh)", "", False, ""),
    ("0.29.0", "insights", "New Insights section: per-site scorecard and where replies come from (panel republish)", "", False, ""),
    ("0.29.0", "time_budget", "Each application gets applyMinutesPerJob (default 15) and applyActionsPerJob (default 150) before it is left and retried next run", "", False, ""),
    ("0.26.0", "company_site_hunt", "Every run searches the web and applies on company career sites; new companySiteHunt setting, on by default (panel republish, scheduled prompt refresh)", "", False, ""),
    ("0.45.0", "panel_redesign", "The panel has a new look: five places in a side rail (a bottom bar on phones), and lists with the open item beside them; every page and saved value stays as it was (panel republish)", "dashboard", False, ""),
    ("0.12.1", "schedule_required", "A schedule is required unless the user chose none", "schedule", True,
     "Schedule not set: ask how often and for how long (setup-schedule)"),
]


def vt(v: str) -> tuple[int, ...]:
    try:
        return tuple(int(x) for x in v.split("."))
    except ValueError:
        return (0,)


def current_version() -> str:
    return json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())["version"]


def plan(frm: str, have: set[str]) -> dict:
    cur = current_version()
    base = vt(frm) if frm and frm != "none" else (0,)
    steps = []
    for ver, sid, desc, coll, ask, question in MIGRATIONS:
        ver = cur if ver == "unreleased" else ver  # scripts/release.py writes the real version at release
        # "dashboard" is not a collection: a panel republish from an older version is done once that version is reached
        if vt(ver) <= base and (not coll or coll == "dashboard" or coll in have):
            continue
        if coll and coll in have and sid != "dashboard":
            continue
        steps.append({"id": sid, "since": ver, "do": desc, "needs_user": ask, "question": question if ask else ""})
    if base < vt(cur) and not any(s["id"] == "dashboard" for s in steps):
        steps.append({"id": "dashboard", "since": cur, "do": "Republish the newest panel design over the same link", "needs_user": False, "question": ""})
    return {"from": frm, "to": cur, "steps": steps, "keep": "profile, answers, applications, queue, platforms and logins are never re-asked or overwritten"}


LATEST_URL = "https://raw.githubusercontent.com/thesunnysinha/job-hunt-autopilot/main/plugin/.claude-plugin/plugin.json"


def latest_version(now: float | None = None) -> str:
    """Newest published version, looked up at most once a day with a short timeout. Empty if unknown."""
    import time
    import urllib.request

    cache = state_file().with_name("latest")
    now = now or time.time()
    try:
        ts, ver = cache.read_text().split(" ", 1)
        if now - float(ts) < 86400:
            return ver.strip()
    except (OSError, ValueError):
        pass
    try:
        with urllib.request.urlopen(os.environ.get("JOBHUNT_LATEST_URL", LATEST_URL), timeout=3) as r:  # noqa: S310
            ver = json.loads(r.read())["version"]
    except Exception:
        ver = ""
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(f"{now} {ver}")
    except OSError:
        pass
    return ver


def state_file() -> Path:
    base = os.environ.get("JOBHUNT_STATE_DIR")
    return (Path(base) if base else Path.home() / ".claude" / "job-hunt-autopilot") / "version"


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--from", dest="frm", default="none")
    p.add_argument("--have", default="")
    sub.add_parser("notice")
    sub.add_parser("mark")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        print(json.dumps(plan(a.frm, {x for x in a.have.split(",") if x}), indent=2))
        return 0
    if a.cmd == "mark":
        f = state_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(current_version())
        return 0
    cur = current_version()
    try:
        seen = state_file().read_text().strip()
    except OSError:
        seen = ""
        f = state_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(cur)  # first sight on this machine: remember it so the next update is noticed
    notes = []
    if seen and seen != cur:
        notes.append(f"job-hunt-autopilot was updated from {seen} to {cur}. Before other job-hunt work, run the upgrade-plugin skill. "
                     "Continue on top of the existing panel and profile: do not repeat setup questions the user already answered; ask only about new things. "
                     "It also tells the user what's new since the panel's version.")
    latest = latest_version()
    if latest and vt(latest) > vt(cur):
        notes.append(f"A newer job-hunt-autopilot ({latest}) is available; this machine has {cur}. Tell the user once, briefly, and offer the update-plugin skill.")
    if notes:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": " ".join(notes)}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
