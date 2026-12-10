---
name: run-pipeline
description: Run the staged queue, inbox and platform workflow against the Codex Site.
---

# Run the staged queue, inbox and platform workflow against the Codex Site

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/run-pipeline/SKILL.md` as the shared playbook. The Codex workflow guide controls storage, permissions, and tool selection.

Follow the run order and ticket evidence defined in the shared playbook. Use the Site CLI for all records. Use native custom agents when available, with a serial browser lane when they share a signed-in session. Use the persistent claim from the Codex workflow guide before each submission, regardless of the per-run claim examples in the playbook.
