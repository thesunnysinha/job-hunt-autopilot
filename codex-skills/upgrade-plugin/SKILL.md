---
name: upgrade-plugin
description: Refresh the Codex dashboard and task configuration after a plugin update.
---

# Refresh the Codex dashboard and task configuration after a plugin update

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/upgrade-plugin/SKILL.md` as the shared playbook. The Codex workflow guide controls storage, permissions, and tool selection.

Keep the Site project and D1 data. Build and redeploy only when upgrading the dashboard is requested or required. Refresh the Codex task prompt when its tools permit it. Save the verified plugin version to Site metadata.
