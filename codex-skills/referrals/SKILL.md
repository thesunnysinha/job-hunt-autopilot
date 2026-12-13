---
name: referrals
description: Ask a saved contact for a referral first, follow up once, and apply directly after the wait or when the posting may close.
---

# Ask a saved contact for a referral first, follow up once, and apply directly after the wait

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/referrals/SKILL.md` as the shared playbook for states, timing and drafts, and run `scripts/jobhunt_referrals.py route` and `plan` and the `referral` gate exactly as it says. The Codex workflow guide controls storage, permissions, and tool selection.

In Codex, referral messages are drafts only: save the draft in the Site for the user to copy and send on any channel, email included, and record what they did when they say so. Never send a referral message from Gmail here. Always run `scripts/jobhunt_live.py check` before applying directly.
