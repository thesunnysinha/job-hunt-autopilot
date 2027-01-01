---
name: sync-platforms
description: Checks that every enabled hiring platform matches the user's base profile and resume, records what is in sync and what needs the user, such as a resume upload. Use when the user says "sync my profiles", "check my platforms", or at the start of a run.
---

# Platform sync

The `platform-syncer` agent runs this skill at the start of every run (scheduled and manual). Run it directly only when the user asks to sync now.

Goal: the user's profile on every platform says the same true things as the base profile and base resume, and anything Claude cannot fix is shown on the panel under Platform sync and Your turn.

## Source of truth

Panel `profile/main` and the base resume (`baseResumeFileId`). Never infer facts from what a site shows. If the site differs, the site is out of date, not the profile.

## Per platform (logged in, enabled), on every run

Open the user's own profile page and compare these eight items (reading never changes anything; fixing is the next section):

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

- `synced`: matches. `evidence` must say what you saw, for example "resume on site: Sample_Person.pdf, 2026-11-30".
- `fixed`: Claude updated it this run and read it back. `note` says what changed (before and after), `evidence` is what the page showed after saving.
- `stale`: differs and Claude may fix it. Only used when `autoFixProfiles` is false; then `note` says what differs and the change waits for the user's approval in chat.
- `manual`: only the user can do it. The built-in browser cannot upload files, so a resume that is older than the base resume is `manual` with the note "Upload <file name> on <platform>", unless a browser that can upload is available and the `safety` gate for `upload_file` allows it (the user allowed this resume version on the panel). Also `manual` for a password, CAPTCHA or an identity check.
- `unknown`: could not read the page. `na`: the site has no such field.

## Fix what Claude can (when profile `autoFixProfiles` is true)

The goal is that the user only does what Claude cannot. For every item that differs:

1. Fields Claude may edit itself: `headline`, `summary`, `skills`, `preferences` (notice period, current and expected CTC, preferred locations, total experience). Copy the value from the base resume or `profile/main` verbatim. Never reword, never add a fact, never use anything from the site.
2. Run the `safety` gate: action `edit_platform_profile`, `field`, `auto_fix_profiles: true`. A deny means do not edit; mark it `manual`.
3. Edit it on the site in your own tab, save, then reload the page and read the field back. Only if it now matches is the state `fixed`, with `evidence` from that re-read and a `note` of before and after. If it does not match or the site refuses, retry once, then mark `manual` with `why_manual`.
4. Never edit `login`, `contact` (email, phone), or the resume; never change a password, recovery option, privacy or visibility setting, or delete anything. Those are `manual`.
5. Everything left `manual` must carry `why_manual`, the plain reason Claude could not do it: a resume upload the browser cannot make, a password or code, a CAPTCHA, an identity check, a site error after retry, or an `experience` entry that needs adding or restructuring. Resume files: if a browser that can upload is available and the `safety` gate for `upload_file` allows the base resume version (`file_kind` `resume`, `file_version` and `base_version` both `profile.baseResumeVersion.version`, `approved_version` `profile.uploadApproval.version`, `always_allowed` true only when `profile.alwaysAllow.upload_file` is set), upload the base resume and mark `fixed`; otherwise `manual` with "Upload <file name> on <platform>".

## Record

1. Build `{platform, auto_fix_profiles, items:[{key,state,evidence,note,why_manual} x 8]}` and run `echo '...' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py sync`. Exit 3 means fix the report (missing evidence, missing note, missing items) and rerun.
2. Merge into the panel doc `platforms/{id}`: `sync: {checkedAt, items}`. Do not touch other fields.
3. In the run report list every `manual` and `stale` item per platform.
4. Never write a password, code or token into `sync`. Never mark `synced` from memory: only from this run's page.

The panel lets the user press "I did it" on an item. The next run still re-checks it and corrects the state if the site disagrees.

## Browser tabs

Close each tab you open as soon as you are done with it, and only your own. Keep one that waits on the user, and open a new tab for your next job ("Close the tabs you opened" in `browser-fallback`).
