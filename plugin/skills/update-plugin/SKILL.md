---
name: update-plugin
description: Checks for a newer Job Hunt Autopilot and updates or reinstalls it from GitHub, then continues on top of the existing panel. Use when the user says "update the plugin", "reinstall the plugin", "check for updates", "is there a new version", or a session notice says a newer version exists.
---

# Update or reinstall the plugin

The user's data lives in the panel, not the plugin, so updating is safe and keeps their setup. Do not claim the update happened until the installed version changes.

## 1. Compare versions

1. Installed: `version` in `${CLAUDE_PLUGIN_ROOT}/.claude-plugin/plugin.json`.
2. Latest: fetch `https://raw.githubusercontent.com/thesunnysinha/job-hunt-autopilot/main/plugin/.claude-plugin/plugin.json` (WebFetch) and read `version`. If it cannot be fetched (the repository is private or offline), say so and go on to step 2 anyway.
3. Same version and the user did not ask to reinstall: say they are up to date and stop. Otherwise show the two versions and the matching `CHANGELOG.md` lines in two or three plain sentences.

## 2. Update (needs a shell with the `claude` command)

Run in this order and report each exit status:

```
claude plugin marketplace update job-hunt-autopilot-marketplace
claude plugin update job-hunt-autopilot@job-hunt-autopilot-marketplace
```

If the marketplace is missing, add it first: `claude plugin marketplace add thesunnysinha/job-hunt-autopilot`.

## 3. Reinstall (only if the user asked, or the update fails)

```
claude plugin uninstall job-hunt-autopilot@job-hunt-autopilot-marketplace
claude plugin marketplace update job-hunt-autopilot-marketplace
claude plugin install job-hunt-autopilot@job-hunt-autopilot-marketplace
```

Confirm with the user before uninstalling. Uninstall removes only the plugin; the panel, scheduled task and profile stay.

## 4. Finish

1. Verify with `claude plugin list` that the new version is installed.
2. A restart is required to apply it. Tell the user to restart Claude Code or the session, then say: after restarting, the plugin continues on top of the existing panel; the `upgrade-plugin` skill runs by itself and asks only about new things.
3. If there is no shell with the `claude` command in this session (for example the desktop app without a terminal), say so plainly, give the two commands above for the user's own terminal, and do not describe app buttons you have not verified.
4. If the update fails, report the error text and stop. Never retry in a loop and never delete files by hand.

## Notes for maintainers

The manifest pins `version` in `plugin/.claude-plugin/plugin.json`. Cut every release with `python3 scripts/release.py <patch|minor|major>` from the repo root, which bumps it together with the Codex manifest, the old-path copy older installs read, the install tags in the docs and the changelog; otherwise installed copies will not see the update. The repository must be public for other people to fetch updates.
