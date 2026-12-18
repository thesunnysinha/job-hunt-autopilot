---
name: job-hunt-setup
description: Set up or reconnect a private Job Hunt Control Panel in Codex desktop.
---

# Set up the Codex job hunt

Start with a standalone Codex setup. Run the setup from the `plugin` folder of the Job Hunt Autopilot checkout, which is the Codex project. Follow the deploy and verify sections of `docs/CODEX.md`.

1. Confirm the Codex hook is trusted and Python can run the bundled gates.
2. Connect to the user's existing private Codex Site, or create a private Codex Site if they have none. Check that the dashboard opens for the owner and the local Site CLI can read it. Keep credentials out of chat.
3. Read `profile/main` and the platform records on that Site. If the profile is missing, ask the user for their job targets and other missing facts, using `skills/setup-job-profile/references/profile-template.md` as a field reference. Save facts the user provides and preserve any existing profile fields. Add only the boards the user selects, with an unknown login status until verified. The user can start with any of the supported boards. LinkedIn is optional.
4. If `meta/main` has no `pluginVersion`, save the installed version from `.codex-plugin/plugin.json` there, so the first update knows what changed since setup.
5. Confirm the Site and profile are ready before running the pilot. Use `job-hunt-schedule` only when the user asks for recurring runs.

## Optional import

Use `docs/IMPORT-CLAUDE.md` only when the user explicitly asks to move existing data from Claude. An Artifact reference, an empty Codex profile, or a missing Codex Site does not request an import. During standalone setup, do not look for a Claude Artifact or ask for an export. If a requested import cannot proceed, offer to continue setup with the user's own profile details.
