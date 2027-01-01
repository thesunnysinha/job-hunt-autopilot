---
name: apply-job-boards
description: Applies on Naukri, Foundit, Hirist and Instahyre, including jobs that redirect to the company site, and on company career sites and ATS forms (Greenhouse, Lever, Ashby, Workable and the like) for the Company site lane. Use when the user says "apply on Naukri", "apply on Foundit", "apply on Hirist", "apply on Instahyre" or "apply on company site"; a run over every platform is run-pipeline.
---

# Naukri, Foundit, Hirist, Instahyre

This is the playbook used by `run-platforms` for platforms with applyMode `board`. Read the profile and saved answers from the Job Hunt Control Panel database (`profile/main`, `answers`). User must be signed in on each site. Answer questions only from the profile. Never create accounts or type passwords; if a site needs sign-in, ask the user and wait.

## Data first

On Hirist, Foundit, Naukri and Wellfound, read jobs through the site's own data first, as `references/data-first.md` says: it is faster, loads fewer pages and draws fewer CAPTCHAs. Every application is confirmed in the site's applied list with `jobhunt_workflow.py confirm`.

## Site playbooks

Before working on a site, check `references/platforms/<site>.md`. If it exists, follow it over the generic steps below. If a site has no playbook, use the generic steps and, at the end of the run, tell the user what you learned so it can be contributed using `references/platforms/_TEMPLATE.md`.

## Naukri

1. Search by keyword and location, sort by date, open the result list. Each card is `.srp-jobtuple-wrapper` with `a.title`, `a.comp-name`, `.locWdth`.
2. On a job page, find the button by exact text with JavaScript (`Apply` or `Apply on company site`), click, wait 3 seconds, then read the URL:
   - contains `multiApplyResp` and `200`: applied
   - `406`: rejected by the employer filter, record as not applied, do not retry with inflated answers
   - `202`: redirected to the company site
3. A chatbot drawer may ask questions one by one. Click the text box, type the profile answer, click Save. Radio options are clicked then Save. Free-text and "years in X" screens often end in 406; that is acceptable.

## Apply on company site

Skip this section entirely when profile `quickApplyOnly` is true (unless the job is in the user's own queue): record the job as `skipped` with "not a quick apply". It also covers boards that say Applied and then redirect: stop at the board's own confirmation and do not follow the redirect.

The built-in browser blocks new tabs. Instead load, in the same tab:
`https://www.naukri.com/cloudgateway-apply/apply-services/v0/apply/saveCompanyApply?id=&file=<naukriJobId>&logstr=jdrestapi`
In a board lane (parallel run), do not follow the redirect yourself: return the employer link in the lane's `handover` with `reason: "external_apply"` (see `platform-runner`), so the Company site lane applies there in the same run. In a sequential run, or in the Company site lane, carry on here. This lands on the employer page. First run the `link-validator` agent on the redirect chain; only `genuine` or `third_party` may continue, anything else is skipped with the reason. Then complete the form by "Company career sites and ATS" below. Fill inputs with the native value setter plus `input`, `change` and `blur` events. Phone fields with a country selector need a real click on the selector, then pick the country. If blocked, hand off to the user with the link and exactly what is needed.

## Company career sites and ATS

Used by the `Company site` lane on every run (jobs from the web crawler, Google Jobs, company career pages, queue links and mail leads) and after a board redirects to the employer. Skip it when `quickApplyOnly` is true, except for the user's own queue links.

1. Before opening the page, run `link-validator` on the link; only `genuine` or `third_party` continue. Check the key against applied keys again (another lane or the sheet may have it).
2. Run the closed-job check first: `echo '{"urls":["<link>"]}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_live.py check`. `closed` means record `skipped` with "posting closed" without opening it; `open` or `unclear` continue. Then open the posting. If it says closed, filled or no longer accepting, record `skipped` with "posting closed". If the page shows you already applied, record `applied` with that text as the confirmation and do not submit.
3. Find the apply form on the same host or the ATS it links to (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday, the company's own form). Never follow a link to a different, unvalidated host. When the ATS has a playbook in `references/platforms/` (greenhouse, lever, ashby, workable, workday, smartrecruiters, icims, bamboohr, recruitee), follow it, and use `references/platforms/_choice-fields.md` for lists, typeaheads and radio menus on any form.
4. Read every field first. Answer only from the profile and prepared answers through the `answer` gate; an unprepared required question returns `needs_answer`. Optional questions with no saved answer stay empty. Demographic and voluntary self-identification questions get "Decline to answer" or stay empty.
5. Resume and cover letter upload: settle tailoring first ("Tailoring record" below), then run the `safety` gate for `upload_file` with `file_version` (the base resume version the file was made from: `profile.baseResumeVersion.version` for the base resume, the `basedOn` version recorded when tailoring for a tailored file), `approved_version` (`profile.uploadApproval.version`, empty when unset; only the user sets it, on the panel), `always_allowed` (true only when `profile.alwaysAllow.upload_file` is set: the user pressed Always allow on the panel), `base_version` (`profile.baseResumeVersion.version`), `file_kind` (`resume` or `cover_letter`), and, for a tailored file, `tailor_allowed`. Allowed: upload as "Resume uploads" in `browser-fallback` says (an unattended run never uploads from the built-in browser). Denied: use the resume already on the account if the form offers it, otherwise return `blocked` with the gate's reason ("resume upload needs your approval" or "your base resume changed since you allowed uploads"). The old `standingUploadApproval` flag alone no longer allows uploads.
6. A form that needs an account or sign-in returns `blocked` with `needs: "signup"` and the page link; the orchestrator runs `account-creator`. A CAPTCHA, password or code is never typed or solved: return `blocked` with what the user must do. A box that agrees to terms or attests something is the user's step: return `blocked` with the page link.
7. Run the `safety` gate for `submit_application`, submit once, then let the `verifier` read the confirmation page or message. No confirmation means not applied.
8. Fill inputs with the native value setter plus `input`, `change` and `blur` events. Phone fields with a country selector need a real click on the selector, then the country. If an upload or a new tab fails for a tool limit, use `browser-fallback`.

## Tailoring record

Every `applications` record with status `applied`, `to_submit` or `blocked` with `blockedKind: "unconfirmed"`, on any platform, carries `tailor: {decision, why}` and the `runId` of the run that applied, in the same write. When a record first moves to one of these from any other status (a `blocked`, `failed`, `skipped`, `resolved` or `expired` record that a later run applies), it takes the applying run's `runId`, `tailor` and `resumeFile`, replacing what an earlier run wrote (clear `resumeFile` when this resume was not tailored). The run check fails a run whose applied record has no `tailor` while profile `tailorResume` is `needed` or `always`.

Settle it before any upload. When Drive is not set up (no `driveRootId` or `baseResumeFileId` on the profile, or no Drive connector), do not tailor: upload the base resume and record `not_possible`, "Drive is not set up". Otherwise, with `tailorResume` `always`, or `needed` and the job asks for skills the base resume leads with differently:

1. Run the `tailor-resume` skill on the job. It renders and saves the file and returns its path, `basedOn` and `tailor_allowed`.
2. `basedOn` is `profile.baseResumeVersion.version` at the time of tailoring. Keep it on the record as `tailor.basedOn`.
3. Run the upload gate (step 5 of "Company career sites and ATS") with `file_kind: "resume"`, `file_version` set to that `basedOn`, `base_version` to `profile.baseResumeVersion.version` and `tailor_allowed` to the tailor gate's result (`true` only when it allowed this text). `approved_version` and `always_allowed` are filled as for any upload. Upload the saved file only when the gate allows.
4. A refused draft is never uploaded: send the base resume through the same gate and record `not_possible`.

- `tailored`: the tailored file is what was sent. `why` says what it leads with. Once the file is in Drive, set `resumeFile` to its link (`https://drive.google.com/file/d/<file id>/view`); `tailored` without a saved file fails the run check.
- `not_needed`: tailoring was not called for (`needed` and the base resume already fits, or `tailorResume` is `never` or unset). Never with `always`: the run check fails it, so a job that could not be tailored is `not_possible`.
- `not_possible`: no resume could be chosen or uploaded, or none could be made. `why` names it: "one-click apply sends the board's stored resume", "resume upload not allowed, sent the one on the account", "Drive is not set up", "the tailor gate refused the draft".

A record you only adopt (applied before this run, by the user, by a contact, or found in a site's applied list) is not counted in the run's or lane's `applied` total, gets no `runId` of this run and, if it has none, `tailor: {decision: "not_possible", why: "applied outside this run; the resume sent is not known"}`. On a record that is already `applied`, `to_submit` or blocked `unconfirmed`, and on an adopted one, a later edit never changes `runId` or `tailor` and never overwrites a `resumeFile` that is already set (adding a missing one after the file is saved is expected). Confirming such a record in a later run does not count in that run's `applied` total.

## Proof of applying

Read the proof right after each submit, before the next job, and keep its words as the `confirmation`:

- Job boards (Naukri, Foundit, Hirist, Instahyre): the job's apply button changes to show it was applied (for example "Applied"), or the job appears in the site's own applied-jobs list. Read it again after a reload, because the first change can be on the page only. Write the words the page shows.
- Cutshort: the job card shows "View conversation" in place of "Apply now".
- Company sites and ATS: the confirmation page or message, or the confirmation email (`gmail-handler`).

A confirmation the page did not show is never written. Clicking an external Apply link on a board is not an application to the employer.

## Saved form recipes (record and replay)

A form the hunt has already got through once does not need to be worked out again. The path is saved as a recipe and replayed from today's answers, with the normal flow taking over at the first step that does not match. Any platform or ATS form, LinkedIn Easy Apply included, can use it.

1. Key: `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_recipes.py key` with `{url}` of the apply form. Read `recipes/{key with / as --}`. A recipe with `disabled` or `userDisabled` true is not used.
2. Replay, one page at a time: run `extract-fields.js`, collect the page's button texts, then `jobhunt_recipes.py plan` with `{recipe, page, fields, buttons, profile, answers}` (the gate profile and panel answers). Do each of `actions` in order with the value given. An `upload` still runs the `safety` gate for `upload_file` first; a `submit` action means stop and follow step 7 (safety gate, submit once, verifier). At `fallback`, stop replaying and finish the form the normal way from that step; `users_steps` stay the user's exactly as in the normal flow. Note the step for the result.
3. After the verifier rules on an application that used a recipe, run `jobhunt_recipes.py result` with `{recipe, ok, failed_step, now}` (ok is true only for a confirmed application with no fallback) and write the returned recipe back. Two failures in a row turn it off.
4. Record: when a confirmed application had no recipe in use, or its recipe is turned off by failures, run `jobhunt_recipes.py record` with `{url, verified: true, applicationId, now, steps}`, where `steps` lists what you did in order (`page`, `kind`, `label`, `type`, `source`, `text`, never a value), and write `recipe` to `recipes/{recipe.id}` when `ok`. A recipe stores labels and sources only; the guard refuses a value, answer, password or code in it. Never record from a blocked, failed or unconfirmed application.

## Other boards

Foundit, Hirist and Instahyre: open the job, use the site's own Apply or Express interest button, answer from the profile. A board that sends its stored resume on that button records `tailor: {decision: "not_possible", why: ...}` ("Tailoring record"), and so does a Naukri one-click apply. Foundit and Instahyre may be using an old resume; tell the user if so, since uploads need the user or the Chrome extension.

## Rules

- Run the `answer` and `safety` gates from `job-gates` before answering questions or submitting. A deny is final.
- Do not solve CAPTCHAs or bypass bot checks. Pace each site and park a job at a check as `handoff-to-user/references/human-checks.md` says.
- Decline non-essential cookies.
- Salary below the user's floor: skip unless the company is an MNC and the profile allows relaxing.

## Report

Per batch: every application (company, role, platform), how many were tailored, not needed, not possible, every answer given, estimates flagged, rejected (406) jobs, and every blocked company-site form with the reason.

## Browser tabs

Close each tab you open as soon as you are done with it, and only your own. Keep one that waits on the user, and open a new tab for your next job ("Close the tabs you opened" in `browser-fallback`).
