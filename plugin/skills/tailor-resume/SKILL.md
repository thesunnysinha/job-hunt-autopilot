---
name: tailor-resume
description: Tailors a resume summary, bullets or a whole resume to one job using only the base resume the user gives. Use when the user says "tailor my resume", "rewrite my summary for this job", "match my resume to this JD", or pastes a resume and a job post.
---

# Tailor a resume to one job

The base resume in this conversation (pasted text, an attached file, or the profile's `baseResumeFileId`) is the only source of facts. Saved memories, profiles and earlier chats are not sources for this task, even when they hold more facts about the user: a recruiter compares the tailored text against the resume it came from.

1. List the base facts: skills, tools, numbers, employers, titles, dates. Nothing outside this list may appear in the output.
2. List what the job asks for. Mark each item as `in base` or `gap`.
3. Rewrite: reorder and emphasize base facts that match the job, mirror the job's wording only where the base already says the same thing, keep the page limit. Do not add a skill, number, year count or claim, and do not round or restate numbers ("3.6 years" stays as written or is left out).
4. Run `humanize-text` on the reworded lines, then the `lint` gate.
5. Run the `tailor` gate: `echo '<json>' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py tailor` with `base_resume_text`, `tailored_resume_text`, `base_skills`, `tailored_skills` and `job_skills`. On a deny, fix exactly the listed items and rerun. Never show the user text the gate denied.
6. Reply with the tailored text first, then a short gap list ("the job asks for Kubernetes and Go; the resume does not show them, so they are not claimed"). If the user may have more facts elsewhere, ask them to add those facts to the base resume first rather than pulling them in yourself.
7. In a hunt run (a lane or stage that is applying to the job), the reply is not enough, because the file is what gets uploaded:
   - When Drive is not set up (no `driveRootId` or `baseResumeFileId` on the profile, or no Drive connector), do not tailor; return `not_possible`, "Drive is not set up".
   - Render the allowed text to the profile's `resumeFormat` (default PDF) within `resumeMaxPages` and save the file in the folder the caller gave. If no file can be rendered, return `not_possible` with why.
   - Return `{path, basedOn, tailor_allowed}`: `basedOn` is `profile.baseResumeVersion.version`, the version of the base resume you read; `tailor_allowed` is the tailor gate's result for exactly the saved text. The upload gate refuses a tailored file without them.

If Python is unavailable, apply `skills/job-gates/references/gate-rules.md` (tailor section) by hand and say so.
