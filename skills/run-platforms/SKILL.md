---
name: run-platforms
description: Runs one full pass over every enabled platform listed in the user's Job Hunt Control Panel, updating login status and applications. Use when the user says "run the hunt", "apply on my platforms", "do a pass", or when a scheduled job-hunt run starts.
---

# One pass over the user's platforms

Prefer `run-pipeline` (multi-agent, staged, resumable) when subagents are available. This skill is the single-agent version of the same pass.

Platforms are not hardcoded. The user adds, edits and disables them in the control panel.

## Before starting

1. Read the dashboard slug from `job-hunt-config.md` in the connected folder. If missing, run `setup-dashboard`.
2. With `db_query`, read `platforms` where `enabled` is true (sort by `order`), `profile/main`, `answers` and existing `applications`. Those are the only sources of facts and the only record of what was already applied to.
3. If `profile/main` lacks a field a form needs, treat it as unknown: phrase around it honestly, skip the job, or add it to the report as a question for the user. Never invent.

## For each enabled platform

1. Open `searchUrl` with `{keywords}` and `{location}` filled from the profile (one pass per keyword and location). If `searchUrl` is empty, open the site's job search page and search by hand.
2. Detect a login wall (login form, "Sign in" gate, redirect to a login URL, 401). If found:
   - set `loginStatus` to `login_required`, `lastChecked` to now, `lastError` to a short reason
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

## Recording results

After each job, write one `applications/{id}` document: company, role, platform, status (`applied`, `blocked`, `failed` or `skipped`), date, reason (what blocked it: CAPTCHA, account needed, upload needed, 406), link. For every new screening answer used, write or update an `answers` document with source `stated` if it came from the profile, `estimate` if it was a judgment call. Writes need `ifVersion` for existing documents; read first.

## Report

End with a short report: applications sent per platform, platforms needing login or failed, blocked jobs with exactly what the user must do, and answers flagged as estimates. Point the user to the control panel's "Needs attention" tab. No em dashes.
