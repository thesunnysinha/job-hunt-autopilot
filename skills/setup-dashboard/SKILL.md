---
name: setup-dashboard
description: Creates the user's Job Hunt Control Panel artifact, the single place for platforms, logins, applications, answers and profile. Use when the user says "set up my job dashboard", "create the control panel", "start job hunt" with no dashboard yet, or when other job-hunt skills find no dashboard id.
---

# Set up the Job Hunt Control Panel

The panel is a private artifact backed by its own database. It is the source of truth for everything the job-hunt skills use. Collections:

- `platforms/{id}`: `discovered` (true when `explore-sources` found it; it stays `enabled: false` until the user turns it on), name, searchUrl (template with `{keywords}` and `{location}`), loginUrl, enabled, loginStatus (`ok`, `login_required`, `failed`, `unknown`), lastChecked, lastError, applyMode (`easy`, `board`, `manual`), notes, order
- `applications/{id}`: company, role, platform, status (`applied`, `blocked`, `failed`, `skipped`, `resolved`), date, reason, link; link check fields `linkVerdict` (`genuine`, `third_party`, `suspicious`, `scam`, `unknown`), `linkReasons`, `linkChecked`; blocker fields `blockedKind`, `blockedUrl`, `screenshotId`; user reply fields `userAction` (`done`, `retry`, `info`, `skip`), `userNote`, `userReplyAt` (written only by the user in the panel) and `replyHandled`, `handledAt`, `handledNote` (Claude); followUp {threadId, draftedAt, sentAt} (one follow-up per application); origin (`queue`, `mail_lead`, `search`, `crawler`, `feed`, `explorer`), startedAt, finishedAt (the apply attempt's start and end); optional detail fields the panel shows when present: fitScore (1 to 5), fitConfidence (`high`, `medium`, `low`), listingId, stage, ats, retries, confirmation, notes, driveFolder, resumeFile, coverFile
- `claims/{runId}_{company}_{role}`: runId, laneId, claimedAt. Written by lanes with no ifVersion so a second lane's write is refused (an atomic claim against double applying)
- `shots/{applicationId}`: appId, dataUrl (small JPEG data URL from `shotprep.py`), capturedAt
- `queue/{id}`: url (https, set by the user), note, status (`pending`, `in_progress`, `applied`, `blocked`, `failed`, `skipped`), addedAt, startedAt, finishedAt, result, applicationId. Runs take `pending` items first
- `crawl/main`: queries `{<queryId>: {lastRunAt, found}}`, lastCrawlAt, jobsFound (written by `crawl-jobs`; lets each run use new search combinations)
- `leads/{id}`: source (`gmail` or `crawler`), status also `review` (crawler found it but quick apply only means the user applies), url, company, role, source (`gmail`), threadId, status (`new`, `validated`, `in_progress`, `applied`, `blocked`, `skipped`), verdict, result, foundAt. Apply links found in recruiter mail; written by `gmail-handler`, never by the user queue
- `inbox/{threadId}`: `applyLinks`, `leadIds`, `resumeLink` (Drive link in the suggested reply), from, fromName, subject, category (adds `opportunity`, `application_confirmation`, `job_alert`), needsYou (true for real recruiter replies; the panel lists those first), company, role, receivedAt, excerpt, schedule {start,tz,mode,link,location}, draft, draftStatus (`none`, `proposed`, `approved`, `rejected`, `sent`), draftKind (`followup` for a follow-up after silence), applicationId, approvedBody, handled, gmailLink
- `platforms/{id}.sync`: `{checkedAt, items:[{key, state (synced|stale|manual|unknown|na), evidence, note}]}` for keys login, resume, headline, summary, skills, experience, preferences, contact (written by `sync-platforms`)
- `accounts/{domain-with-dashes}`: company, domain, url, email, status (`needs_user`, `verify_pending`, `created`, `verified`, `exists`, `blocked`), note, createdAt, updatedAt. Never a password or code
- `handoffs/{id}`: kind, company, role, url, note, code, status (`open`, `done`)
- `insights/main`: written by the reporter after each run from `jobhunt_insights.py all`: `as_of`, `days`, `sites[]` (platform, attempts, applied, blocked, failed, skipped, success_rate, minutes_per_application, minutes_estimated, top_block_reason, top_block_count, small), `funnel` {totals, by_site[], by_origin[], by_fit[]} with applied, replied, interview, offer, reply_rate and small per group. The panel's Insights section reads it and never writes it.
- `runs/{id}`: startedAt, finishedAt, status (`running`, `done`, `failed`), applied, blocked, queueHandled, emailsChecked, repliesSent, syncRan, mode (`parallel` or `sequential`), fallbackReason, lanes[] with startedAt, finishedAt, seconds
- `meta/main`: pluginVersion, upgradedAt (written by `upgrade-plugin`)
- `schedule/main`: triggerId, enabled, cron, intervalHours, activeHours, endsAt (empty means until stopped), nextRunAt, lastRunAt
- `memory/main`: text, updatedAt
- `answers/{id}`: question, answer, source (`stated` or `estimate`), updated, pending (true while it waits for the user's answer; the panel lists those first), askedAt, jobs, kind, options, aliases (other wordings of the same question)
- `profile/main`: contact, targets, experience, CTC fixed/variable/total/expected/minimum, notice days, deal-breakers, avoidAts, targetCompanies (career page links whose public job feeds are read every run), plus automation and storage settings (tailorResume, resumeFormat, resumeMaxPages, maxRetries, parallelPlatforms (1 to 6, default 3), autoFixProfiles (bool: the platform syncer updates out-of-date headline, summary, skills and preferences itself; default false), quickApplyOnly (bool: apply only with the platform's own quick, easy or one-click apply, never on company sites; default false), companySiteHunt (bool: every run searches the web, Google Jobs and company career pages and applies on company sites; default true, unset means true), answerRecruiterQuestions (bool: each run answers pending recruiter questions on existing applications from the profile; default true), useChromeWhenSignedOut (bool: a platform signed out in the run browser switches to the user's Chrome when it is connected; default true), catchUpMissedRuns (bool: an hourly check makes up a scheduled run that stopped or was missed; default true), noticeOptionRule (`unset`, `longer`, `shorter`, `nearest` or `ask`: which notice period option to pick when the form lacks the exact value; unset keeps the next longer one and flags it; only the user sets it), keepExploring (bool, default false), exploreGoogleJobs, exploreNewPlatforms, exploreCompanySites, exploreWebSearch (bool), exploreWebCrawler (bool), crawlQueriesPerRun (default 12), runBudgetMinutes (0 = no limit), applyMinutesPerJob (minutes one application may take before it is left before the submit and retried next run; default 15, 0 = off), applyActionsPerJob (browser actions one application may take; default 150, 0 = off), followUpDays (days with no reply before a follow-up is drafted for approval; default 7, 0 = off), minFitScore (1 to 5: skip jobs whose fit score is lower, when the posting showed enough to judge; unset or 0 = off), explorePercent (default 30), standingUploadApproval, trackerEnabled, trackerMode, driveRootId, baseResumeFileId, trackerSheetId). Unknown extra keys are kept and shown under Other saved facts

## Steps

1. Check whether a dashboard already exists (after a plugin update this is the normal case: run `upgrade-plugin` and stop, do not set anything up again): look in the user's connected folder for `job-hunt-config.md` holding an artifact slug. If it exists and the artifact opens, reuse it. Do not create a second one.
2. Load the artifact tools (publish from files, declare capabilities, db read and write) with ToolSearch if they are deferred.
3. Copy `references/dashboard.html` from this skill into the working folder and publish it as a new artifact titled "Job Hunt Control Panel" from the file. Do not rewrite the page.
4. Declare capabilities `{"db": {}, "user": {}, "mcp": {"servers": [{"server": "Claude Code Remote", "tools": ["list_triggers", "update_trigger", "fire_trigger"]}]}}` using the version returned by the publish.
5. Seed the database with `db_write` in one call, no `ifVersion` for new documents. Seed only platforms, never invented facts:
   - LinkedIn (applyMode easy, searchUrl `https://www.linkedin.com/jobs/search/?keywords={keywords}&f_AL=true&f_TPR=r86400&location={location}`, loginUrl `https://www.linkedin.com/login`)
   - Naukri, Foundit, Hirist, Instahyre (applyMode board, loginUrl each site's login page)
   - All with `loginStatus: "unknown"`, `enabled: true`, increasing `order`.
6. Save the artifact slug to `job-hunt-config.md` in the user's connected folder (one line: `dashboard: <slug>`). If no folder is connected, ask the user to connect one.
7. Tell the user in plain words: the panel shows what needs their attention, the platforms list is editable (add any site, turn sites off), and Claude keeps statuses current after every run. Then run `setup-job-profile` to fill the profile.

## The panel design is part of the plugin

`references/dashboard.html` is the one source of the design: left sidebar (Overview, Needs attention, Job queue, Applications, Documents, Platforms, Answers, Profile), overview charts, platform health, a detail drawer per application, Drive and tracker links, grouped profile settings, light and dark themes. Never hand-write a different page, and never edit the design inside a published artifact only, or it is lost on the next install.

- To change the design: edit `references/dashboard.html`, run `python3 scripts/validate.py` and `python3 -m pytest -q tests`, then preview with `?demo` (sample data, nothing saved) before publishing.
- To apply a newer design to an existing panel: read its slug from `job-hunt-config.md`, call `get_artifact` for the live version, then publish `references/dashboard.html` as `index.html` to the same slug with that `base_version`. The database is separate, so no data is touched and the link stays the same.

## Rules

- Never put passwords or card numbers in the panel.
- The panel is private to the user until they share it. Do not share it.
