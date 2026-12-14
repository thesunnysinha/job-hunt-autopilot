---
name: start-job-hunt
description: Starts or schedules the full job hunt. Use when the user says "start the job hunt", "run this every 2 hours", "keep applying until I say stop", or "schedule job applications".
disable-model-invocation: true
---

# Start the job hunt

1. Confirm the dashboard exists (`job-hunt-config.md`). If not, run `setup-dashboard`, then `setup-job-profile`.
2. Show the enabled platforms from the panel and ask if they want to add or disable any (they can also do it in the panel). Run `setup-schedule` to ask how often and for how long, and to create and verify the scheduled task.
3. Run one pass now with `run-pipeline`.
4. Confirm `setup-schedule` finished: the task exists and `schedule/main` is written. If the user chose no schedule, say so.
5. Tell the user in plain words: the schedule only runs while their Claude desktop app is open on a computer that is awake and signed in to the job sites. They can stop it any time with `stop-job-hunt`, or from the scheduled tasks list.

## Safety rules for every run

- Applications are authorized by the user starting the hunt. Messages, purchases and account creation are not.
- Never invent a fact. Unknown means phrase around it or skip.
- Report every application and every answer. Flag estimates.
