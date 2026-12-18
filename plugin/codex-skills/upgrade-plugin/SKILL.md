---
name: upgrade-plugin
description: Refresh the Codex dashboard and task configuration after a plugin update.
---

# Refresh the Codex dashboard and task configuration after a plugin update

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/upgrade-plugin/SKILL.md` as the shared playbook. The Codex workflow guide controls storage, permissions, and tool selection.

Keep the Site project and D1 data. Build and redeploy only when upgrading the dashboard is requested or required. It is required when `meta/main.redeployNeeded` is set (the Site refused a collection a newer plugin uses, such as the run lock); after the redeploy, clear it. Refresh the Codex task prompt when its tools permit it. Run `python scripts/jobhunt_whatsnew.py --from <saved pluginVersion or none>` and tell the user in two to four plain lines what changed for them. Only after every step succeeded, save the verified plugin version and `whatsNew` (`{from, to, at, items}`, up to 6 of those lines) to `meta/main` in one merge, so a failed step is retried next time.
