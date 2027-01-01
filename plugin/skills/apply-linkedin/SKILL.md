---
name: apply-linkedin
description: Applies to LinkedIn Easy Apply jobs using the saved job profile. Use when the user says "apply on LinkedIn", "run Easy Apply", or "continue the LinkedIn hunt"; a run over every platform is run-pipeline.
---

# LinkedIn Easy Apply loop

This is the LinkedIn playbook used by `run-platforms` for platforms with applyMode `easy`. Read the profile and saved answers from the Job Hunt Control Panel database (`profile/main`, `answers`). If there is no dashboard, run `setup-dashboard` first. Use the browser the user prefers; the built-in browser works for this. The user must already be signed in. If LinkedIn shows a login page, follow `browser-fallback` (Signed out in the run's browser): use the user's Chrome when they are signed in there, otherwise report `login_needed` (in a `platform-runner` lane, as the lane's status; in a one-at-a-time pass, also set `loginStatus: "login_required"`), ask the user to sign in, and go on with the other platforms instead of waiting.

## Find jobs

Open a search URL per target keyword:
`https://www.linkedin.com/jobs/search/?keywords=<keyword>&f_AL=true&f_TPR=r86400&location=<location>`
(`f_AL=true` = Easy Apply only, `f_TPR=r86400` = last 24 hours.) Skip jobs already marked "Applied", roles clearly outside the profile targets, roles needing far more experience than the profile (more than about 2 years above), and anything matching deal-breakers.

## Apply

1. Select the job, then click Easy Apply. If the button does not open the modal, locate it with JavaScript by exact text "Easy Apply" and click it. If a "may not be the best fit" dialog appears, choose Continue applying.
2. Contact page: confirm email and phone match the profile. Next.
3. Resume page: keep the pre-selected resume unless the profile names a different one. Next. Browser tools cannot upload files; never try to. So every LinkedIn record you fill carries the `runId` and `tailor: {decision: "not_possible", why: "Easy Apply sends the resume already on LinkedIn"}` (with profile `tailorResume` `never` or unset, `not_needed`), in the same write as `applied` or `to_submit`. If the flow did upload a tailored file, record it as "Tailoring record" in `apply-job-boards` says.
4. Additional questions: answer only from the profile and saved answers, and run the `answer` gate from `job-gates` for each one. A deny means skip the job or ask the user; never type a denied answer.
   - Numeric fields take numbers only ("12.5", not "12.5 LPA"). Click elsewhere to clear stale "Invalid input".
   - Radio questions: pick the profile answer. Check pre-selected radios; LinkedIn prefills from old answers and they can be wrong (for example "start immediately").
   - Years of experience: use the per-skill years from the answer bank (`jobhunt_answers.py match`, which also reads what the resume and LinkedIn state). Years the user stated for a skill are their word even above total experience; anything else never goes above it.
   - If the profile has `unknown` for a required field, do not invent. Phrase around it honestly if free text. A yes/no or choice field is never answered as an estimate (the answer gate refuses it): record it as a pending answer for the user and leave the job waiting. If the answer would be a lie either way, skip the job.
5. Review page: run the `safety` gate for `follow_company` with `always_allowed` (true only when profile `alwaysAllow.follow_company` is set: the user pressed Always allow for following companies on the panel) and `user_approved` (true only when the user asked in chat for this run to follow companies); leave "Follow company" ticked only when it allows, otherwise untick it. Then, by profile `linkedinSubmit`:
   - `you` (the default when unset): do not press Submit. Close the modal with its X and choose **Save** when LinkedIn asks "Save this application?", so every answer stays filled. Write the application with `status: "to_submit"`, `link` (the job page), `filledAt`, the answers given, and `nextStep` "Open the job on LinkedIn, press Easy Apply (your answers are saved), check and press Submit". It shows in the panel's Your turn list for the user to submit. Never press Submit in this mode, and never count it as applied.
   - `claude`: run the `safety` gate for `submit_application`, press Submit once, confirm "Your application was sent", then dismiss.
6. Submitted by the user: at the start of every LinkedIn lane, open each `to_submit` application's job page. If LinkedIn shows "Applied" (with a date), set `status: "applied"`, `confirmation: "submitted by you on LinkedIn"`, `submittedBy: "user"`, `verified: true`, keeping its `runId` and `tailor` (when it has no `tailor`, add `tailor: {decision: "not_possible", why: "filled earlier with the resume already on LinkedIn"}`). If the posting says it no longer accepts applications, set `skipped` with "posting closed". Otherwise leave it.
7. Never apply when the form asks for a password, payment, an essay on a topic outside the profile, or when a CAPTCHA appears. Skip and list it.

## Avoid

Skip postings that route to unknown third-party forms asking for dates the profile lacks, and staffing-agency spam the user listed as a deal-breaker.

## Report

After each batch, send a short report: every application (company, role, location), how many were tailored, not needed, not possible, the jobs filled and saved for the user to submit (with links), every screening answer given, which answers were estimates, and what was skipped or blocked. No em dashes, concise, plain language.

## Browser tabs

Close each tab you open as soon as you are done with it, and only your own. Keep one that waits on the user, and open a new tab for your next job ("Close the tabs you opened" in `browser-fallback`).
