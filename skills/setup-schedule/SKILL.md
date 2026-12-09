---
name: setup-schedule
description: Asks the user how often and for how long the job hunt should run, creates the scheduled task, verifies it exists and records it on the panel. Use at the end of setup, when the user says "schedule it", "run every N hours", or when no schedule exists.
---

# Set up the schedule

Setup is not finished until a schedule exists or the user has clearly said they want none. Never end setup with only an offer.

## 1. Check first

Read panel `schedule/main`. If it has a `triggerId`, list scheduled tasks and confirm it still exists. If it does, show interval, next run and end date, and ask only whether to change it. Do not create a second task.

## 2. Ask (one AskUserQuestion call, three questions)

1. **How often?** Every 1 hour, every 2 hours (recommended), every 4 hours, every 6 hours, once a day, or no schedule (run only when I ask).
2. **For how long?** Until I stop it (recommended), 3 days, 7 days, 30 days.
3. **When may it run?** Any time, or daytime only (09:00 to 21:00 in the user's timezone).

Use the user's timezone from the conversation. If unknown, ask for it. If the user picked no schedule, write `schedule/main {enabled:false}`, say how to start one later ("schedule my job hunt"), and stop.

## 3. Create

1. Find the scheduling tools with ToolSearch (`create_trigger`, `list_triggers`, `update_trigger`). If none exist in this session, say so plainly, do not pretend a schedule was set, and tell the user to open the session where scheduled tasks are available.
2. Build the cron with the user's zone and a minute offset such as 7: every N hours is `CRON_TZ=<zone> 7 */N * * *`; daytime only is `CRON_TZ=<zone> 7 9-21/N * * *`; daily is `CRON_TZ=<zone> 7 9 * * *`.
3. Create the task named "Job hunt every N hours" with `requires_local_device: true` (it drives the user's signed-in browser) and this standalone prompt: "Read the dashboard slug from job-hunt-config.md. If panel schedule/main has endsAt in the past, disable this scheduled task, write enabled:false, tell the user the run period ended, and stop. Otherwise run the job-hunt-autopilot run-pipeline skill: memory first, platform sync, inbox, queue links first, then discovery. Skip jobs already applied. Answer only from the profile. Never type passwords or codes, never solve CAPTCHAs, never create an account or send mail without approval; write hand-offs instead. End with a short report."
4. List scheduled tasks again and confirm the new task is present and enabled. If not, report the error and retry once.

## 4. Record and tell

Write `schedule/main` `{triggerId, enabled:true, cron, intervalHours, activeHours, endsAt (ISO or empty for until stopped), nextRunAt, lastRunAt:""}`.

Reply in plain words: the interval, the first run time, the end date, and that it runs only while the Claude desktop app is open on a computer that is awake and signed in to the job sites. Point to the Schedule page in the panel to pause, change the interval or run now, and to `stop-job-hunt`.
