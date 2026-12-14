---
name: referrals
description: Ask saved contacts for a referral in waves of 10, follow up every 24 hours (at most 3) while asking the next 10, thank everyone once someone refers, and apply directly after the follow-ups or when the posting may close.
---

# Ask saved contacts for a referral in waves, follow up, and apply directly after the follow-ups

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/referrals/SKILL.md` as the shared playbook for states, waves, timing and drafts, and run `scripts/jobhunt_referrals.py route` and `plan` and the `referral` gate exactly as it says. The Codex workflow guide controls storage, permissions, and tool selection.

In Codex, referral messages are drafts only: save each person's draft (connection request, ask, follow-up, thank-you, sorted note) in the Site for the user to copy and send on any channel, email and LinkedIn included, and record what they did when they say so. Never send a referral message from Gmail or LinkedIn here. Always run `scripts/jobhunt_live.py check` before applying directly.
