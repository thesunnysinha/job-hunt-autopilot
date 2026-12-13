---
name: stop-job-hunt
description: Stops the recurring job hunt. Use when the user says "stop the hunt", "pause job applications", "cancel the schedule", or "stop applying".
---

# Stop the job hunt

1. Find the scheduled task for the job hunt with the scheduling tools (search for them if deferred). List scheduled tasks and match the one named for the job hunt.
2. Ask which to do if unclear: pause or delete. Delete the scheduled task if the user wants it stopped for good; disable it if they want to resume later. Do the same to the "Job hunt catch-up check" task (`catchUpTriggerId` in `schedule/main`), so a stopped hunt is never made up later. Set `schedule/main.enabled` to false.
3. If a pass is running right now, finish the current application cleanly (never leave a form half submitted), then stop.
4. Confirm in one sentence what was stopped, both tasks. Offer to leave the control panel in place so history stays visible.
