---
name: job-hunt-schedule
description: Set up, update, or pause job hunt runs in Codex Scheduled after the manual pilot has been verified.
---

# Schedule local job hunt runs

Use Codex Scheduled in the local Job Hunt Autopilot project. Use the user's cadence, timezone and optional end date. Prefer one recurring task for this Site. Include the job-hunt-run skill, explicit local project, and stopping condition in the prompt. Never copy any secret into the prompt. Create the task in dry-run mode. Save its mode (dry), enabled state, cadence, task identifier if exposed, and end date to schedule/main after checking the task actually exists. Treat Site values as last known state. Confirm an initial scheduled dry run can access the signed-in browser, run the guards, and write the run result with the Site tab closed before relying on recurring reports. Use a dry run while any Claude schedule remains enabled. To stop, pause the Codex task and persist enabled false. A run that observes an expired end date records completion of the schedule and exits before opening a browser.
