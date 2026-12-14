---
name: stop-job-hunt
description: Stop the active hunt and pause its recurring Codex automation.
---

# Stop the active hunt and pause its recurring Codex automation

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/stop-job-hunt/SKILL.md` as the shared playbook. The Codex workflow guide controls storage, permissions, and tool selection.

Find the task using the ID in schedule/main. Pause it in Codex Scheduled, verify its state, then set enabled false in the Site. Stop any active work you control. Delete the task only when explicitly requested.
