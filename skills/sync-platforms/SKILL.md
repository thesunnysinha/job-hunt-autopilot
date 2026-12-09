---
name: sync-platforms
description: Checks that every enabled hiring platform matches the user's base profile and resume, records what is in sync and what needs the user, such as a resume upload. Use when the user says "sync my profiles", "check my platforms", or at the start of a run.
---

# Platform sync

The `platform-syncer` agent runs this skill at the start of every run (scheduled and manual). Run it directly only when the user asks to sync now.

Goal: the user's profile on every platform says the same true things as the base profile and base resume, and anything Claude cannot fix is shown on the panel under Platform sync and Needs attention.

## Source of truth

Panel `profile/main` and the base resume (`baseResumeFileId`). Never infer facts from what a site shows. If the site differs, the site is out of date, not the profile.

## Per platform (logged in, enabled), on every run

Read only. Open the user's own profile page and compare these eight items:

| key | compare |
|---|---|
| `login` | session is active |
| `resume` | file name and date shown on the site against the base resume file and its modified time |
| `headline` | site headline against the profile target role |
| `summary` | about or summary text against the base resume summary |
| `skills` | key skills listed against the resume's skills |
| `experience` | latest employer, title, dates and total years |
| `preferences` | notice period, current and expected CTC, preferred locations |
| `contact` | email and phone |

## State rules

- `synced`: matches. `evidence` must say what you saw, for example "resume on site: Sunny_Sinha.pdf, 2026-11-30".
- `stale`: differs and Claude may fix it. `note` says what differs. Change it only after the user approves editing that account in chat; otherwise leave it `stale` for the panel.
- `manual`: only the user can do it. The built-in browser cannot upload files, so a resume that is older than the base resume is `manual` with the note "Upload <file name> on <platform>", unless `standingUploadApproval` is true and a browser that can upload is available. Also `manual` for a password, CAPTCHA or an identity check.
- `unknown`: could not read the page. `na`: the site has no such field.

## Record

1. Build `{platform, items:[{key,state,evidence,note} x 8]}` and run `echo '...' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py sync`. Exit 3 means fix the report (missing evidence, missing note, missing items) and rerun.
2. Merge into the panel doc `platforms/{id}`: `sync: {checkedAt, items}`. Do not touch other fields.
3. In the run report list every `manual` and `stale` item per platform.
4. Never write a password, code or token into `sync`. Never mark `synced` from memory: only from this run's page.

The panel lets the user press "I did it" on an item. The next run still re-checks it and corrects the state if the site disagrees.
