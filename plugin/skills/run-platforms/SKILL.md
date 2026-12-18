---
name: run-platforms
description: Runs one full pass over every enabled platform listed in the user's Job Hunt Control Panel, updating login status and applications. Use when the user says "run the hunt", "apply on my platforms", "do a pass", or when a scheduled job-hunt run starts.
---

# One pass over the user's platforms

Prefer `run-pipeline` (multi-agent, staged, resumable) when subagents are available. This skill is the single-agent version of the same pass.

Platforms are not hardcoded. The user adds, edits and disables them in the control panel.

> Every run starts with the `platform-syncer` agent (or the `sync-platforms` skill without subagents), before applying.
> For several platforms, prefer `run-pipeline`: it runs one lane per platform in parallel. This skill is the one-at-a-time fallback.
> Right after taking the run lock (step 1b), run `upgrade-plugin` if the panel version is older than the plugin. Never re-ask setup questions the panel already answers.

## Before starting

1. Read the dashboard slug from `job-hunt-config.md` in the connected folder. If missing, run `setup-dashboard`.
1b. Take the run lock exactly as `run-pipeline` step 1 says (as far as the lock, including the redeploy-needed stop), before the upgrade and before touching any browser, and keep it alive while you work. A pass that runs beside another run would apply twice. When `run-pipeline` runs this pass as its one-at-a-time fallback, it already holds the lock: go on with its run id, and leave the beats and the release to it. Otherwise, when the pass ends, early or not, release the lock as `run-pipeline`'s last step says; a pass the lock stopped leaves it alone.
2. With `db_query`, read `platforms` where `enabled` is true (sort by `order`), `profile/main`, `answers` and existing `applications`. Those are the only sources of facts and the only record of what was already applied to.
3. If `profile/main` lacks a field a form needs, treat it as unknown: phrase around it honestly, skip the job, or add it to the report as a question for the user. Never invent.

## Queue first (user-added links)

Before any search, read the panel `queue` collection and take every document with `status: "pending"`, oldest `addedAt` first. These are jobs the user chose, so they come before discovery on every run, including scheduled ones.

1. Set the queue doc to `in_progress` (merge update, include `startedAt`).
2. Open the link. The platform is the site it points to (LinkedIn, Naukri, a company careers page and so on). If the platform is not logged in or the page is gone, set `blocked` or `failed` with a short `result` and move on.
3. Read the job detail and run the `fit` gate with `user_queued: true`. Location, experience and salary mismatches come back as `flags` and are reported, not denied. A deny still stands for already applied, an avoided ATS, a deal-breaker or a safety rule: set the queue doc to `skipped` with the reason in `result`.
4. Run the normal stages from `prepare` onward (answers, tailor, apply, verify, record). Safety gates, CAPTCHA and password rules are unchanged.
5. When the ticket ends, write the queue doc: `status` one of `applied`, `blocked`, `failed`, `skipped`; `result` the one-line reason or the confirmation seen; `finishedAt`; `applicationId` pointing at the `applications` doc. Never leave a doc `in_progress` after a run: resume it first on the next run.
6. Only after the queue is empty, continue with normal discovery.

Never invent queue items, and never write `pending` yourself. Only the user adds links.

## For each enabled platform

### Company invites

Some platforms list jobs a company invited the user to apply for, apart from search: Cutshort's invites from companies, and the like on other boards. A keyword search never shows them, so a run that only searches misses them. Unless profile `applyToInvites` is false, read them first, then go on to Search on the same platform: invites add to the search, they never replace it.

1. Find the invites page. If the panel has `invitesUrl`, open it. If it is empty, look once in the site's own menu (on Cutshort, the jobs companies invited you to); save the page as `invitesUrl`, or `invitesUrl: "none"` when the site has no such page, so later runs skip the look. When it is `"none"`, go straight to Search. If the page shows a login wall, handle it now exactly as Search step 2 says (the user's Chrome if they are signed in there, otherwise `login_required` and skip the platform). Never type a password or code and never create an account to read invites.
2. Read only the invites still waiting on the user (the pending list; on Cutshort, the invites with Apply or I'm interested still open). Leave out any card that shows applied, declined, not interested, closed or expired: the site already settled those, and reopening one the user turned down would go against their choice. For each card take the company, role, link and how it applies (`applyMode`, in the card's words, blank when it does not show), in the page's order. A bare Apply or I'm interested does not say where the apply happens, so it counts as no mode; on Cutshort, whose invite buttons apply on Cutshort itself, pass `quick` instead.
3. Run `jobhunt_workflow.py invites` with `{platform, platform_hosts, invites, applied_keys, enabled}`, each invite as `{company, role, url, applyMode}`. `platform_hosts` are the platform's `searchUrl`, `loginUrl` and `invitesUrl` as saved (templates are fine; only their hosts are used, and a link on any other host goes through the link check). It drops invites with no https link, no company or role, already applied, or listed twice (matched by company and role, the same key as "already applied"), and returns the rest as candidate jobs with `source: "invite"` and `origin: "invite"`, in the page's order.
4. Send those jobs through the same stages as searched jobs, ahead of them: the `fit-triager` (dedupe and the `fit` gate), then `answer-preparer` (the `answer` gate, written answers as drafts for approval), then apply with the site's own button for the invite (Apply, or "I'm interested" where that is the apply) after the `safety` gate. A job with `leaves_platform: true` links off the board, its link could not be read as a plain https link, or its card says the apply happens on the company's site (then it has no `apply_url`: follow the board's Apply button and use the employer link it opens): treat it as an external apply (run `link-validator` first, only `genuine` or `third_party` go on, it respects `quickApplyOnly`, and in a parallel run it is handed to the Company site lane as `external_apply`). An invite is a reason to look first, not a reason to skip a gate: a job the fit gate denies is recorded `skipped` with its reason, and the invite is left as it is. Never decline or dismiss an invite for the user, and never message the company beyond the apply.

### Search

1. Open `searchUrl` with `{keywords}` and `{location}` filled from the profile (one pass per keyword and location). If `searchUrl` is empty, open the site's job search page and search by hand.
2. Detect a login wall (login form, "Sign in" gate, redirect to a login URL, 401). If found:
   - first follow "Signed out in the run's browser" in `browser-fallback`: with `useChromeWhenSignedOut` not false and Claude in Chrome connected, open a new tab of your own there; if the user is signed in, continue this platform in that tab and skip the rest of this step
   - otherwise set `loginStatus` to `login_required`, `lastChecked` to now, `lastError` to a short reason
   - do not try passwords, do not create accounts, skip to the next platform
3. If a step fails because of a tool limit (upload, popup, silent form failure), follow `browser-fallback` before giving up. If an unexpected error repeats three times (page will not load, site blocks the browser, buttons missing), set `loginStatus` to `failed` with the error text and move on.
4. If the page works, set `loginStatus` to `ok` and update `lastChecked`.
5. Apply using the playbook for `applyMode`:
   - `easy`: follow the `apply-linkedin` skill for the on-site modal flow
   - `board`: follow the `apply-job-boards` skill (apply button, redirect to company site, chatbot questions)
   - `manual`: collect matching job links into `applications` with status `skipped` and reason "manual platform", do not apply
   - Unknown site: find the primary apply button, follow the same rules, and add a note on the platform if you learn a quirk
6. Run the `fit` gate from `job-gates` on every job before applying (pass the existing applications as `applied`). If it denies, record the job as `skipped` with the reason and move on.
7. Run the `answer` gate for every screening answer and the `safety` gate before submit, account creation, uploads or messages. Run the `transition` gate before every status write.

## Company sites (every run)

After the enabled platforms, do the company-site hunt from `run-pipeline` ("Company-site hunt") yourself, unless profile `companySiteHunt` is false: run `crawl-jobs` and the `google_jobs` and `company_sites` sources of `explore-sources`, triage with the `fit` gate, then apply on each kept job's own careers site or ATS by "Company career sites and ATS" in `apply-job-boards`. With `quickApplyOnly` true, save those jobs as `leads` with `status: "review"` instead of applying.

## Recording results

After each job, write one `applications/{id}` document: company, role, platform, status (`applied`, `blocked`, `failed` or `skipped`), date, reason (what blocked it: CAPTCHA, account needed, upload needed, 406), link. For every new screening answer used, write or update an `answers` document with source `stated` if it came from the profile, `estimate` if it was a judgment call. Writes need `ifVersion` for existing documents; read first.

## Report

End with a short report: applications sent per platform (company sites as their own line), platforms needing login or failed, blocked jobs with exactly what the user must do, and answers flagged as estimates. Point the user to the control panel's "Your turn" tab. No em dashes.
