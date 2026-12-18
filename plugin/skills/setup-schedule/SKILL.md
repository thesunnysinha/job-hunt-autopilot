---
name: setup-schedule
description: Asks the user how often and for how long the job hunt should run, creates the scheduled task, verifies it exists and records it on the panel. Use at the end of setup, when the user says "schedule it", "run every N hours", or when no schedule exists.
---

# Set up the schedule

Setup is not finished until a schedule exists or the user has clearly said they want none. Never end setup with only an offer.

## 1. Check first

Read panel `schedule/main`. If it has a `triggerId`, list scheduled tasks and confirm that exact id is in the list.

- It exists: show interval, next run and end date, refresh its saved prompt (step 3b), give the Chrome line from step 4, and ask only whether to change the interval. Do not create a second task.
- The id is not in the list (deleted, or the list is empty): the schedule is gone even though the panel says enabled. Do not trust the panel. Recreate the task with the interval, duration and hours already in `schedule/main` without asking again, and write the new id back (step 4). Say plainly that it had disappeared.
- Catch-up check: if profile `catchUpMissedRuns` is not false, confirm `catchUpTriggerId` in `schedule/main` is in the list too; if it is missing, create it as in step 3c without asking. If the setting is false and the task exists, disable it.
- More than one task named "Job hunt": keep the one matching `triggerId`, tell the user about the others and do not delete them without asking.

## 2. Ask (one AskUserQuestion call, three questions)

1. **How often?** Every 1 hour, every 2 hours (recommended), every 4 hours, every 6 hours, once a day, or no schedule (run only when I ask).
2. **For how long?** Until I stop it (recommended), 3 days, 7 days, 30 days.
3. **When may it run?** Any time, or daytime only (09:00 to 21:00 in the user's timezone).

Use the user's timezone from the conversation. If unknown, ask for it. If the user picked no schedule, write `schedule/main {enabled:false}`, say how to start one later ("schedule my job hunt"), and stop.

## 3. Create

1. Find the scheduling tools with ToolSearch (`create_trigger`, `list_triggers`, `update_trigger`). If none exist in this session, say so plainly, do not pretend a schedule was set, and tell the user to open the session where scheduled tasks are available.
2. Build the cron with the user's zone and a minute offset such as 7: every N hours is `CRON_TZ=<zone> 7 */N * * *`; daytime only is `CRON_TZ=<zone> 7 9-21/N * * *`; daily is `CRON_TZ=<zone> 7 9 * * *`.
3. Create the task named "Job hunt every N hours" with `requires_local_device: true` (it drives the user's signed-in browser) and, as its prompt, the exact text of `${CLAUDE_PLUGIN_ROOT}/skills/setup-schedule/references/scheduled-prompt.md` (read the file; do not retype it from memory). That one file is the single source of what a scheduled run does: it names the platform-syncer, inbox and leads, parallel lanes, exploring and the safety rules.
4. List scheduled tasks again and confirm the new task is present and enabled. If not, report the error and retry once.

## 3c. Catch-up check

Runs stop early (a usage limit, the computer sleeping, the app closed) and the next one is hours away. Unless profile `catchUpMissedRuns` is false, also create one task named "Job hunt catch-up check" with `requires_local_device: true`, cron `CRON_TZ=<zone> 37 * * * *` (hourly, away from the main run's minute; with daytime only, `37 9-21 * * *`) and, as its prompt, the exact text of `${CLAUDE_PLUGIN_ROOT}/skills/setup-schedule/references/catchup-prompt.md`. It does nothing unless `jobhunt_workflow.py catchup` finds a run that stopped before finishing or no finished run in one and a half intervals, and it never runs when the next scheduled run is within 30 minutes or outside the active hours. Confirm it in the task list and write its id as `catchUpTriggerId` in `schedule/main`. Keep its saved prompt current the same way as step 3b.

## 3b. Keep the saved prompt current

A scheduled task keeps the prompt it was created with, so it silently misses steps added by later plugin versions. After creating a task, and whenever `upgrade-plugin` or the user runs this skill on an existing one, compare the task's saved prompt with `references/scheduled-prompt.md`. If they differ, call `update_trigger` with the file's text (it may need the user's approval on the linked computer; if it is refused, say the saved prompt is outdated and which steps it lacks). Then list tasks again and confirm the prompt shows the new text. Do the same for the catch-up check (`catchUpTriggerId`) with `references/catchup-prompt.md`, because an old catch-up prompt can mark a run that is still working as aborted.

## 4. Record and tell

Write `schedule/main` `{triggerId, catchUpTriggerId, enabled:true, cron, intervalHours, activeHours, endsAt (ISO or empty for until stopped), nextRunAt, lastRunAt:""}`.

Reply in plain words: the interval, the first run time, the end date, and that it runs only while the Claude desktop app is open on a computer that is awake and signed in to the job sites. Say in one line that an hourly check makes up a run that stopped early. Point to the Schedule page in the panel to pause, change the interval or run now, and to `stop-job-hunt`.

If Claude in Chrome is connected, add one short line, also when step 1 found the task already there: the extension asks before acting on each new site ("New permissions required"), and a scheduled run cannot answer that, so those jobs wait on Your turn. The user can pick "Always allow actions on this site" on each prompt, or set the mode drop-down on the extension's chat box to "Automatically approve", then press Try again on the waiting job. Those settings are the user's: never change them and never answer the prompt.

Scheduled runs use `run-pipeline`. If the user asks for scheduled runs to use the `hunt` workflow instead, say that a scheduled session can start a workflow only with an allow rule for `Workflow` in their Claude Code settings, which they add themselves (never edit their settings), and that a scheduled workflow run does not wait at a usage limit, so the catch-up check stays on.
