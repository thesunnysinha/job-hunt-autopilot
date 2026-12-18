---
name: upgrade-plugin
description: Brings an existing panel up to the installed plugin version without repeating setup. Use when the plugin was updated, when a session notice says so, or at the start of any run when the panel version is older than the plugin.
---

# Upgrade on top of what exists

The user's data lives in the panel database and `job-hunt-config.md`, not in the plugin. An update changes the plugin only. Continue on top of it: never re-run setup, never re-ask an answered question, never overwrite profile, answers, applications, queue, platforms, logins or memory.

## Steps

1. Find the panel: read the slug from `job-hunt-config.md`. If there is none, there is nothing to upgrade: run `setup-dashboard` and `setup-job-profile` instead.
2. Read `meta/main` (`pluginVersion`, `upgradedAt`) and list which collections exist (`queue`, `inbox`, `memory`, `schedule`, `accounts`, `handoffs`, `runs`, `referrals`, `referral_asks`, `contacts`). Missing `meta/main` means an older install: use `none`.
3. Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_migrate.py plan --from <pluginVersion or none> --have <comma list>`.
4. Do each step silently, in order. They are all additive:
   - `dashboard`: `get_artifact`, then publish `skills/setup-dashboard/references/dashboard.html` as `index.html` to the same slug with that `base_version`. Re-declare capabilities if the page needs new ones. The link and the data stay.
   - collection steps need no write: the panel creates documents on first use.
5. Ask the user only for steps with `needs_user: true`, and only that question (for the schedule, run `setup-schedule`). Everything else is already known: use the profile and answers as they are, and fill a new profile field only if the user wants to.
5b. If a schedule exists, run step 3b of `setup-schedule` (refresh the saved prompts of the scheduled task and the catch-up check from `references/scheduled-prompt.md` and `references/catchup-prompt.md`) so scheduled runs use the new steps, and create the catch-up check if it is missing (step 3c of `setup-schedule`). Do not change its interval, end date or enabled state.
6. Run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_whatsnew.py --from <pluginVersion or none>`. It lists the changelog entries released since that version, newest first, one sentence each.
7. Only after every step above succeeded, write `meta/main {pluginVersion, upgradedAt, whatsNew}` with a merge update, where `whatsNew` is `{from, to, at, items}` and `items` holds up to 6 of those sentences, the ones a user notices first. The panel shows the version in its sidebar and `whatsNew` on its Overview for two weeks. Then run `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_migrate.py mark` so the session notice stops. If a step failed, write neither: the old version keeps the next session's notice and plan pointing at the same work, so nothing is skipped. A prompt refresh that waits for the user's approval counts as done once you told them (step 5b), since repeating the upgrade every run would only ask them again.
8. Tell the user in two to four plain lines what is new that changes what they see or do, and what, if anything, you need from them. Then carry on with what they asked.

## Rules

- A failed step is reported and left for the next run. Do not roll back data, and do not save the new version (step 7 says why).
- Never delete or recreate the artifact, a collection, or the scheduled task.
