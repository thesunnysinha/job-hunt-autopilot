---
name: start-job-hunt
description: Starts or schedules the full job hunt. Use when the user says "start the job hunt", "run this every 2 hours", "keep applying until I say stop", or "schedule job applications".
disable-model-invocation: true
---

# Start the job hunt

1. Confirm the dashboard exists (`job-hunt-config.md`). If not, run `setup-dashboard`, then `setup-job-profile`.
2. Show the enabled platforms from the panel and ask if they want to add or disable any (they can also do it in the panel). Ask: run once now or also on a schedule, and the interval (default every 2 hours).
3. Run one pass now with `run-pipeline`.
4. If a schedule was chosen, create a scheduled task with the scheduling tools available in the session (search for them if needed). Requires the user's computer, because it drives their signed-in browser. Write the task prompt as a standalone instruction: read the dashboard slug from `job-hunt-config.md`, run `run-pipeline` (falls back to `run-platforms` without subagents), skip jobs already in the applications list, answer only from the profile, never solve CAPTCHAs or create accounts, send a short report at the end. Use a minute offset such as 7 rather than 0.
5. Tell the user in plain words: the schedule only runs while their Claude desktop app is open on a computer that is awake and signed in to the job sites. They can stop it any time with `stop-job-hunt`, or from the scheduled tasks list.

## Safety rules for every run

- Applications are authorized by the user starting the hunt. Messages, purchases and account creation are not.
- Never invent a fact. Unknown means phrase around it or skip.
- Report every application and every answer. Flag estimates.
