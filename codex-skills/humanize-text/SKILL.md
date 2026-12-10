---
name: humanize-text
description: Edit job-hunt drafts for a natural voice and check the wording before using it.
---

# Edit job-hunt drafts

Apply the wording rules in `skills/humanize-text/SKILL.md` to cover notes, resume prose, and free-text answers. Preserve all facts and numbers. Use `python scripts/codex_gate.py lint` on the final text through `job-gates`, then run the gate for the draft's purpose. Return the draft to the user without sending it.
