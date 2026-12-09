---
name: job-hunt-setup
description: Set up or reconnect Job Hunt Autopilot in a local Codex desktop project.
---

# Set up the Codex job hunt

Work in the root of the Job Hunt Autopilot checkout so the Codex hook can identify this project. Read docs/CODEX.md for the Site and desktop setup. Confirm the hook is trusted and Python can run the bundled gates. Confirm the private Site can be read using the local Site CLI. Never print credentials. Reuse the existing Site and confirm that the dashboard opens as the owner. If the user already has an Artifact, use the export and import procedure in docs/CODEX.md before seeding platform defaults.

Check whether profile/main and the intended platform exist. Ask for missing job facts using skills/setup-job-profile/references/profile-template.md and save only facts the user gives. Create enabled platform records only for boards the user selects, with loginStatus unknown. Never save browser credentials. Run job-hunt-pilot before suggesting any live workflow. Use job-hunt-schedule only if the user asks to configure recurring runs.
