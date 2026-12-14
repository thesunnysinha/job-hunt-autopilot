---
name: run-pipeline
description: Runs the job hunt as a staged multi-agent workflow with a bounded retry loop (discover, triage, prepare, tailor, apply, verify, record). Use when the user says "run the pipeline", "multi-agent hunt", "workflow run", or when a scheduled hunt starts.
---

# Orchestrator

You coordinate; specialist agents (in `agents/`) do each stage. Each job is a Ticket that only advances when the previous stage hands over evidence, and every stage retries a limited number of times.

## Setup

1. Load config and panel data exactly as `run-platforms` does (slug from `job-hunt-config.md`, enabled platforms, profile, answers, applications).
2. If `trackerEnabled` is true, call `sheet-tracker` in read mode and add its keys to the applied list. If `trackerEnabled` is unset and the Drive connector exists, offer `setup-drive-tracker` once in the report.
3. Build the plan: `echo '{"platforms":[...]}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_workflow.py plan`. Platforms whose `loginStatus` is not `ok` get one recheck in the user's Chrome first when `useChromeWhenSignedOut` is not false and Claude in Chrome is connected ("Signed out in the run's browser" in `browser-fallback`): signed in there, the platform is planned with `browser: "chrome"`; otherwise it is skipped and reported. The plan adds a `Company site` lane on every run (see "Company-site hunt" below) unless profile `companySiteHunt` is false or `quickApplyOnly` is true.
4. `max_retries` for every ticket is the profile's `maxRetries` (default 3, range 1 to 10).

## Every run, in this order

1. Read `schedule/main`: if `endsAt` is set and past, disable the scheduled task, set `enabled:false`, tell the user the run period ended and stop. Then take the run lock, so only one run works the panel and the browser at a time (two runs would apply twice, fight over tabs, upgrade the panel twice, and each other's `recover` would close a run that is still going): pick this run's id now (the date and time plus a random suffix, so two runs started in the same minute never share one; the `runs` doc uses the same id) and create `lock/run` `{runId, acquiredAt, heartbeatAt, trigger}` with `set` and no `ifVersion`. Take it once per run: a caller that already took it for this run passes the run id, and you go on with that id. If the create is refused, the lock already exists: read it and its version, the holder's `runs` doc and its `lanes` docs, and run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_workflow.py lock` with `{now, run_id, trigger, lock, holder, lane_beats}` (`lane_beats` are the lanes' `heartbeatAt`, or `startedAt` before their first beat). When `take` is false, another run holds it: tell the user which run is in progress and stop here, writing no `runs` doc and skipping the run-checker and the release (both belong to the other run). When `take` is true, write its `write` to `lock/run` with the version you read as `ifVersion` (a refused write means a third run took it first: stop the same way), and mark `abort_run`, if set, as `status: "aborted"`. Keep the lock alive at every step, between waves and at least every 15 minutes while you wait: read `lock/run`; if its `runId` is not this run's or it has `releasedAt`, another run took it over, so start no new job, finish what is in progress and stop; otherwise merge `heartbeatAt` (now, in UTC) with the version you read as `ifVersion`. If that write is refused, another step of this run beat first: read again and retry once, and stop only when the lock names another run or has `releasedAt`. A run silent for 75 minutes may be taken over; lanes keep it alive with their own beats. Then run `upgrade-plugin` if panel `meta/main.pluginVersion` is older than the installed plugin (silent, additive, asks only about new decisions). Then mark any earlier `runs` doc still `running` past the run's time budget plus 30 minutes as `status: "aborted"` (it stopped before finishing, for example at a usage limit). Then free what a stopped run or lane left behind: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_workflow.py recover` with `{now, current_run_id, max_retries, runs, lanes, claims, queue, applied_ids, applications}` from the panel (`current_run_id` is the id this run is about to use; `applications` are `{id, runId, status, platform}`), and apply the result: merge each `close_runs` item into its `runs` doc (a run that stopped before its report keeps the totals its lanes saved, so it is never shown as empty), set each `crashed_lanes` doc to `crashed`, delete `release_claims`, merge `queue_updates`, and give each `verify` job to the `verifier` before anyone retries it (applied: write the application; not found: set its queue doc back to `pending`). Then read the base resume's Drive metadata (`baseResumeFileId`) and merge `baseResumeVersion: {version, name, fileId, checkedAt}` into `profile/main` (version is `md5Checksum`, or `modifiedTime` for a Google Doc); pass it and `uploadApproval` to every lane for the upload gate. When `resumeFacts` is missing or its `version` differs from the base resume's version, read the base resume and save `resumeFacts` as `record-answers/references/source-facts.md` says (only what the resume states). Then put away old rows: `jobhunt_workflow.py expire` with `{now, applications}` (blocked or failed with no change for 7 days, a job waiting on your answer or filled for you to submit after 14 days, and any whose posting closed) and merge its `updates`; the link stays on each row. Then read `memory/main` (`hunt-memory`), write a `runs/{id}` doc `{startedAt, status: "running", trigger}` (`scheduled`, `manual` or `catch_up`) and refresh `schedule/main` (`nextRunAt`, `lastRunAt` from the scheduled task) so the panel timer is right.
2. `platform-syncer` agent, on every run, scheduled or manual, before any lane starts (never skip, never "once a day"): it records what is in sync on each enabled platform and what needs the user. Start it in the background together with step 3 (`gmail-handler` uses no browser). When it returns, check that every enabled platform has `sync.checkedAt` at or after this run's `startedAt`; if one does not, rerun the syncer for just that platform once, then report "sync not run on <platform>". Save its `linkedin_facts`, when returned, to `profile/main.linkedinFacts` with `checkedAt`. Put `syncRan` (true or false) and the counts of synced, stale and manual items in the `runs` doc. Without subagents, do the `sync-platforms` skill yourself at this step.
3. `gmail-handler` agent (mode `inbox`, then `followup` unless profile `followUpDays` is 0, then `send`): read new job emails, save drafts (humanized), draft follow-ups for applications with no reply after `followUpDays` (default 7), send replies the user approved. All Gmail access goes through this agent.
3b. Mail leads: take `leads` with status `new` (written by `gmail-handler`). Run `link-validator` on each url (set `validated` or `skipped` with the verdict), then treat the validated ones like queue items: the fit gate on the page facts, then the platform lane that matches the link (or `Company site`), with the same gates and retry loop. Set the lead and its inbox doc (`handled: true` when applied) from the result. A lead the user already queued or applied to is skipped as a duplicate.
3b. Referrals (`referrals` skill), unless profile `referralMode` is `off`: run `jobhunt_referrals.py plan` on the panel `referrals`, `referral_asks`, `contacts`, the `inbox` docs and live checks for records about to be applied to directly, and act on each action. Email `send_*` actions go to `gmail-handler` mode `referral`; LinkedIn `send_*` and `check_connection` actions go to the LinkedIn lane, within the plan's `linkedin` caps; `new_wave` writes the next people to ask; `apply_with_referral` and `apply_direct` jobs join this run's tickets (with `via` and `referralId`) ahead of normal discovery, after the queue. Every job move goes through the `referral` gate. Put `referrals: {open, asking, given, appliedDirect, closed, draftsWaiting, sent}` in the `runs` doc.
3c. Interview prep (`interview-prep` skill), after the inbox pass: run `jobhunt_prep.py plan` and make a pack for each `due` invite. It reads only (the posting, the company's own site) and writes `preps/{threadId}`. Put `preps: {made, skipped}` in the `runs` doc.
4. `report-blocker`: read the user's replies on blocked jobs and act on them first. Then `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_answers.py ready` with `{answers, applications}`: every blocked job in `retry` had all of its `waitingOn` answers given since the last run, so put it back in its platform's queue for this run (first, like a user link), and merge `profile_patch` into `profile/main`. Every job that ends blocked or failed gets its reason, page link and a screenshot written to the panel.
5. Before any step on a page outside the job platform (a company site, ATS or recruiter), run `link-validator`; only `genuine` or `third_party` proceed. Queue first (below), then normal discovery.
6. Open hand-offs (`handoff-to-user`) for any account, code or CAPTCHA step. When the blocker is a missing company-site account, run `account-creator`; it hands the password, code or CAPTCHA to the user. Skip jobs with an open hand-off.
6b. Recruiter questions: each lane answers pending recruiter questions on existing applications first (`answer-recruiter-questions`). Sum the lanes into `questionnaires: {found, answered, waitingOnYou}`. Questions nothing could answer become pending `answers` docs (`record-answers`).
7. Jobs the `fit-triager` returns under `referral` are not applied this run: write each `record` to `referrals/{id}` and each of its `asks` to `referral_asks/{id}`, and draft their first messages (`referrals` step 3). Every ticket carries `origin` (`queue`, `mail_lead`, `search`, `crawler`, `feed` or `explorer`) and the `startedAt` and `finishedAt` of its apply attempt, so the reporter can store them and refresh `insights/main` (per-site scorecard and source funnel).
8. At the end update the `runs` doc (`status: "done"`, `finishedAt`, `applied`, `blocked`, `queueHandled`, `emailsChecked`, `repliesSent`, `realReplies`, `questionnaires`, `pendingQuestions`) and append lessons to memory.

## Parallel lanes (default)

When the Agent tool is available, run one `platform-runner` per platform at the same time, each in its own browser tab. Sequential order is the fallback only when subagents cannot be started or `parallelPlatforms` is 1. Never fall back silently: say why in the run record and the report. If the Agent tool is missing in a scheduled session, say that in the report so the user knows scheduled runs are sequential.

1. Do the shared pre-work first, once: steps 1 to 4 above (the `platform-syncer` finishes before any lane starts) (upgrade, schedule, memory, sync, Gmail inbox, blocker replies). The lanes never touch Gmail, the run log or memory.
2. Plan the lanes (also pass `quick_apply_only` from `quickApplyOnly`, `company_site_hunt` from `companySiteHunt` (unset means true), and `keep_exploring`, `explore_sources`, `budget_minutes`, `explore_percent` from the profile; see `explore-sources`): `echo '{"platforms":[...],"max_parallel":N}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_workflow.py plan`. `N` is profile `parallelPlatforms` (default 3, range 1 to 6; 1 means one platform after another). Use `lanes` and `waves` from the result.
3. Group the pending `queue` items by the platform their link points to, so the user's links are still done first inside each lane. Links to company sites go to a `Company site` lane.
3b. If the plan's `explore` is not empty (with the company-site hunt on it always is), start the `explorer` agent, and the `job-crawler` agent when `web_crawler` is in `explore` (see `crawl-jobs`), in the same message as the first lanes (read only, background). Their jobs go through `fit-triager`; kept jobs whose `apply_mode` is `external` go to the `Company site` lane, quick or easy apply jobs on a saved platform go to that platform's lane; its platform proposals are written by you as disabled `discovered` platforms. When a time budget is set, do not start new jobs once `apply_minutes` is used and stop the explorer at `explore_minutes`; finish the job in progress.
4. Start the first `waves[0]` lanes in one message (if `Company site` is in the first wave, start it as soon as the crawler and explorer have returned and their jobs are triaged, or right away when it has queue items), each Agent call with `subagent_type: "job-hunt-autopilot:platform-runner"` and `run_in_background: true`, passing the lane input. As each lane finishes, start the next waiting lane, so up to `N` run at any time. Wait for the completion notices; never poll.
5. A lane that fails or reports `login_needed` does not stop the others. When a lane's agent ends without its return, or its `lanes` doc has no heartbeat for 20 minutes, run `recover` (as in step 1) and start one replacement lane for each item in `restart`, with its `restarts` value and the lane's remaining jobs; a replacement that stops too is not started again. A lane that reports `login_needed` is never restarted.
6. Board hand-overs: as each lane returns, pass its `handover` list to `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_workflow.py handover` with `{now, jobs, queue, applied_keys, quick_apply_only, chrome_connected}` and merge `queue_writes` into `queue`. If the Company site lane has already finished and `extra_company_lane` is true, start one more Company site lane for those items when the run's time budget allows; anything left is taken first on the next run (queue first). Report `skipped` items with their reason; a job skipped because quick apply only is on, or because it needs an upload with Chrome not connected, is written as a `leads` doc with `status: "review"` for the user.
7. After every lane has finished, do the shared post-work once, by yourself: save the lanes' tailored files with `drive-organizer` (one pass, so Company folders are never created twice), call `sheet-tracker` once with all rows, write the `runs` doc (with `lanes: [{platform, status, applied, blocked, failed, skipped, seconds}]`), get any sign-up codes through `gmail-handler`, and append the lanes' lessons to memory through the memory gate.
6b. Record how the platforms ran so it can be checked afterwards: in the `runs` doc set `mode` to `parallel` or `sequential`, `fallbackReason` when it is sequential (for example "subagents unavailable in this session", "parallelPlatforms is 1", "one platform enabled"), and per lane `startedAt`, `finishedAt` and `seconds`. Parallel means lanes overlapped in time, so a run whose lanes have non-overlapping times is `sequential` whatever was intended. In the final report say in one line which mode was used and why.
8. Safety does not change: every apply still passes the `safety` gate, a duplicate claim blocks double applying, and a block is never retried by another lane.

## As a workflow (Claude Code)

The same run is also packaged as a dynamic workflow, `/job-hunt-autopilot:hunt` (`workflows/hunt.js`), for Claude Code versions that have dynamic workflows. It runs the pre-work, discovery, the lanes in the plan's waves and the post-work as background agents, keeps the plan and lane results in the script instead of the conversation, shows progress in `/workflows`, and can be relaunched without rerunning lanes that finished. Each step starts the same plugin agent and follows this skill, so the stages, gates and rules do not change; only who holds the plan does. It takes `{trigger}` as args and writes `runner: "workflow"` on the runs doc.

- Use it when the user asks for the workflow (`/job-hunt-autopilot:hunt`, "run the hunt as a workflow"). This skill stays the default, including for scheduled runs.
- A workflow cannot ask the user anything mid-run, so every hand-off and pending answer goes to the panel as usual.
- In an interactive session a run that hits the usage limit waits for the reset and continues. Scheduled tasks, `claude -p` and background sessions do not wait (the agent fails), so the catch-up task still matters there. To start the workflow from a scheduled task the session needs an allow rule for `Workflow`; `setup-schedule` never adds one by itself.
- Where workflows are off or missing (other hosts, older Claude Code, `disableWorkflows`), run this skill as written.

## Company-site hunt (every run)

Every run, scheduled or manual, also looks for matching jobs on the open web and applies on the company's own careers site or ATS. It does not depend on `keepExploring`; only `companySiteHunt: false` turns it off, and `quickApplyOnly: true` limits it to finding jobs.

1. Discover (read only): the `job-crawler` agent (`crawl-jobs`: first the direct ATS feeds of known company boards and profile `targetCompanies` through `jobhunt_feeds.py`, then rotating Google searches over ATS boards such as Greenhouse, Lever, Ashby, Workable and SmartRecruiters, and company career pages) and the `explorer` agent with `google_jobs` and `company_sites`. Give both the known URLs from `applications`, `queue`, `leads` and the tracker sheet links, so nothing already seen comes back.
2. Validate: every link not on a saved platform goes through `link-validator`; only `genuine` or `third_party` continue. Closed postings (`jobhunt_live.py check` says `closed`, or the page says so) and postings older than 45 days are dropped.
3. Triage: `fit-triager` with the applied keys (panel `applications` with status `applied` or `to_submit`, plus `sheet-tracker` keys) and the known applications for duplicate and repost checks, so a job already applied to on any platform or by hand is never applied to again. Experience, location and salary are checked by the `fit` gate as for any other job. Jobs the triager returns under `review` (the hidden-text guard, `jobhunt_posting.py`, flagged text aimed at AI tools) are written as `leads` with `status: "review"` and the reason, never applied to automatically, and listed in the report.
4. Apply: one `platform-runner` with platform `Company site` takes, in order, the user's queue links that point to company sites, validated mail leads that point to company sites, then the triaged jobs. It follows "Company career sites and ATS" in `apply-job-boards`: same answer, tailor, `safety`, upload and verify rules; a form that needs an account returns `needs: "signup"` and the orchestrator runs `account-creator` (the user does the password, code and CAPTCHA steps through `handoff-to-user`); any other block follows `report-blocker`.
5. With `quickApplyOnly` true there is no `Company site` lane: kept external jobs are written as `leads` with `status: "review"` (`for you to apply`), and the report says in one line that company-site applying is off because quick apply only is on.
6. Record: tickets, the tracker sheet and the panel are written exactly as for any platform (platform `Company site`, plus the company's host in `source`). Add `companySites: {searched, found, kept, applied, blocked, review}` to the `runs` doc.

## Queue first (user-added links)

Before any search, read the panel `queue` collection and take every document with `status: "pending"`, oldest `addedAt` first. These are jobs the user chose, so they come before discovery on every run, including scheduled ones.

1. Set the queue doc to `in_progress` (merge update, include `startedAt`).
2. Open the link. The platform is the site it points to (LinkedIn, Naukri, a company careers page and so on). If the platform is not logged in or the page is gone, set `blocked` or `failed` with a short `result` and move on.
3. Read the job detail and run the `fit` gate with `user_queued: true`. Location, experience and salary mismatches come back as `flags` and are reported, not denied. A deny still stands for already applied, an avoided ATS, a deal-breaker or a safety rule: set the queue doc to `skipped` with the reason in `result`.
4. Run the normal stages from `prepare` onward (answers, tailor, apply, verify, record). Safety gates, CAPTCHA and password rules are unchanged.
5. When the ticket ends, write the queue doc: `status` one of `applied`, `blocked`, `failed`, `skipped`; `result` the one-line reason or the confirmation seen; `finishedAt`; `applicationId` pointing at the `applications` doc. Never leave a doc `in_progress` after a run: resume it first on the next run.
6. Only after the queue is empty, continue with normal discovery.

Never invent queue items, and never write `pending` yourself. Only the user adds links.

## Stages

| # | Agent | Browser | Parallel | Hands over |
|---|---|---|---|---|
| 1 | `job-scout` | yes | no | candidate jobs with detail-pane facts |
| 2 | `fit-triager` | no | per platform | keep list, drop reasons |
| 3 | `answer-preparer` | no | per job | gate-checked answers |
| 4 | `resume-tailor`, then `cover-letter-writer`, then `drive-organizer` | no | per job | tailored files saved in Drive under Company/Role, `tailor` gate allow |
| 5 | `applicator` | yes | no | submit result, safety result |
| 6 | `verifier` | yes | no | confirmation text |
| 7 | `reporter` (calls `sheet-tracker`) | no | no | panel and sheet writes, report |

In stage 4 the text goes through the bundled `humanize-text` skill (then the `lint` gate) before the `tailor` gate (write, humanize, gate, save). Free-text answers in stage 3 are humanized too; numbers and yes/no answers never are. Stage 4 binds only when `tailor_required` is true: profile `tailorResume` is `always`, or `needed` and the job asks for skills the base resume leads with differently. If `tailorResume` is `never` or the Drive setup is missing, pass `tailor_required: false` and the stage passes straight through.

## The loop (per ticket, bounded)

```
ticket = new Ticket(stage=discover, attempts=0, max_retries=profile.maxRetries)
while ticket.stage not in (done, dropped):
    agent  = AGENT_FOR[ticket.stage]
    result = run agent with ticket + feedback from the last refusal
    check  = workflow advance(ticket, evidence from result)
    if check.ok:   ticket.stage = check.stage; ticket.attempts = 0   # progress resets the counter
    else:          ticket.attempts = check.attempts                   # retry same stage with check.reasons as feedback
```

- `advance` exit 0 with stage `dropped` means the retry budget is used: record the job as `failed` or `skipped` with the reasons, never retry further.
- Exit 3 means retry the same agent, passing the refusal reasons so it fixes exactly those items (for example "1 answers have not passed the answer gate", "numbers in cover letter not in the base resume").
- Never retry a gate deny that is policy, not a defect: a `safety` deny, a CAPTCHA or password wall, or a fit deny. Drop immediately with `drop_reason`. A CAPTCHA parks the job as `handoff-to-user/references/human-checks.md` says (another route first, then the Your turn list); the lane never waits on it.
- Before retrying the apply stage, ask the verifier whether the job already shows as applied. A retry must never submit twice.
- If the record stage exhausts retries, the ticket ends `done` with "applied, but logging failed": the application stays applied and the report lists the failed log.
- Tailoring failures only cost the tailored resume: after the budget is used on stage 4, you may continue with the user's existing resume if the user allowed it in the profile; otherwise drop the job as `skipped` with "tailoring failed".

### Time budget per application and per run

One stuck form must not use up a run. Before starting each job, and again between stages, run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_workflow.py budget` with `now`, `run_started_at` (the `runs` doc), `run_minutes` (the plan's `apply_minutes`, or `runBudgetMinutes`; 0 means no limit), `typical_job_minutes` (this site's `minutes_per_application` from `insights/main`, if any), `job_started_at`, `job_minutes` (profile `applyMinutesPerJob`, default 15, 0 = off), `actions` (browser actions taken on this job so far; count them as you go), `max_actions` (profile `applyActionsPerJob`, default 150, 0 = off), `stage` and `submitted`.
- `start_next_job: false`: start no new job in this lane; finish what is in progress and return.
- `stop_job: true`: leave the job before the submit. Record it `failed` with the reason (for example "time budget for one application used up at the apply stage") and `blockedKind: "time_budget"`, with the page link, so the next run can try again. It counts as one attempt; it is not a block for the user.
- It never says stop once the form was submitted or the job reached verify or record: those always finish, so nothing is submitted twice or left unrecorded.
The cap is time and browser actions. Tokens are not visible from inside a run, so the action count stands in for them.

Handoffs are structured data, not chat. Pass each agent only what it needs. Save the ticket's stage and attempts on the panel `applications` document after every transition so a stopped run resumes where it left off.

## Rules

- Agents never override gates. A deny is final.
- One failing job never stops the run.
- Inside one platform, browser stages run one job at a time. Different platforms run in parallel lanes, each in its own tab with its own `tabId`; a platform never has two lanes.
- If subagents are unavailable, run the same stages yourself in order, still calling the workflow CLI between them. Do the `Company site` lane after the saved platforms, never skip it for lack of subagents.
- If Python is unavailable, follow the table and loop by hand and say so in the report.

## Last step: check the run

After the reporter, always start the `run-checker` agent (except in a run the lock stopped, which wrote no runs doc) (the `check-run` skill) with the run id, even when the run stopped early or only some lanes ran. It checks the run independently and writes `check` on the `runs` doc; a `fail` turns a `done` run into `needs_attention`. Put its status and every fail and warn, user actions first, at the top of the final report. Never skip it, and never report the run as clean before it returns.

Then release the run lock: read `lock/run` and, when its `runId` is this run's, merge `releasedAt` (now) into it with the version you read as `ifVersion` (it is not deleted, so the next run's create is refused and it reads the lock, which `lock` then calls free). Release it the same way whenever the run stops after taking it, even early (but not when the lock stopped it, because then the lock is another run's), so the next run need not wait for the lock to go stale (75 minutes with no beat).

End with the reporter's report, led by the run-checker result, then real recruiter replies first (interviews with times, then other replies that need the user; automatic confirmations, rejections and job alerts only as one count line), then recruiter questionnaires answered and waiting, then screening questions waiting for the user's answer, then sent per platform (with `Company site` as its own line: searched, found, applied, blocked, left for review), tailored packs saved (Drive folder links), tracker mode and any rows not logged, retries used, jobs dropped and why, answers flagged as estimates, gaps the job asked for that the resume lacks.
