---
name: job-gates
description: Check job fit, screening answers, draft wording, and link evidence with the shared Python gates in Codex.
---

# Job hunt gates

Read `skills/job-gates/references/gate-rules.md` for the shared rules. From the plugin folder run `python scripts/codex_gate.py <gate>` with the gate's JSON object on stdin. Use the Site profile and saved answers as the source of stated facts. Use the exit status and the result: zero allows, three denies, and two means invalid input. Invalid input does not authorize an action.

Stop on a deny. If a gate cannot run, report the failure before typing or submitting anything. A passing gate does not change the Codex dry-run limits.
