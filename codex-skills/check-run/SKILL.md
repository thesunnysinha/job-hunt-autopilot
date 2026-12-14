---
name: check-run
description: Check that a hunt run really did everything it should and record pass, warn or fail on the run.
---

# Check the run at the end

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/check-run/SKILL.md` as the shared playbook and `scripts/jobhunt_runcheck.py` for the checks. The Codex workflow guide controls storage, permissions, and tool selection.

Read only apart from the run's own check result and the status changes the shared playbook's Rules allow. Never change Drive sharing or send mail to clear a finding.
