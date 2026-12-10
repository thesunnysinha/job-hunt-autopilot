---
name: job-hunt-run
description: Run the full or dry-run Job Hunt Autopilot workflow in Codex and record results in the private Site.
---

# Run Job Hunt Autopilot in Codex

Read `docs/CODEX-WORKFLOW.md`. Work from the trusted local checkout with the guard enabled and a verified Site connection. Read the profile, answers, enabled platforms, queue, applications, and schedule. If the profile or Site is missing, use `job-hunt-setup`. Ask only for missing job facts.

- Manual live hunt: use `run-pipeline` when the user authorizes submitting applications. Use `run-platforms` as the serial fallback. Verify each board in the user's signed-in browser. Use a persistent claim and require observed confirmation.
- Scheduled hunt: read the Site schedule before opening a browser. Stop when disabled or past its end date. Use live mode only when the owner selected it for this schedule and the invocation is from the verified local Codex task. Use a dry run for other scheduled or ambiguous requests.
- Pilot, preview, or discovery: use `job-hunt-pilot`. This prepares at most one match, with no submission or outbound communication.

Start and finish a Site run record. Record the boards checked, confirmed applications, blockers, estimated answers, and missing connections. Give the user the panel's Needs attention view for handoffs.
