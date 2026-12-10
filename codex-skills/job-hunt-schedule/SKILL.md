---
name: job-hunt-schedule
description: Create, inspect, update, or pause the user's local Codex job hunt automation.
---

# Schedule the local Codex job hunt

Read `docs/CODEX-WORKFLOW.md` and the shared scheduling playbook for cadence, active hours, timezone and end date. Use Codex Scheduled. Verify the existing task from the Site's saved task ID before recreating anything. If the user does not request a schedule, do not create one.

Use a local automation tied to the Job Hunt Autopilot project. Its prompt runs `job-hunt-run`, checks the end date and enabled state on the Site, records outcomes, and contains no credentials. Save the verified task ID, cadence, and end date in `schedule/main`. Start in dry mode unless the owner already selected live mode on the Site. The runner cannot switch a schedule to live on the owner's behalf.

Verify a scheduled dry run can reach the signed-in browser and write its run result with the Site tab closed before relying on recurring submissions. Use `stop-job-hunt` to pause the task and the Site schedule.
