# Job Hunt Autopilot in Codex desktop

Install the plugin using the [Codex marketplace commands](https://github.com/thesunnysinha/job-hunt-autopilot#codex). To give the runner a local project, clone the same release tag you installed and open the checkout's `plugin` folder in a Local Codex chat (releases up to v0.42.1 have no `plugin` folder: open the checkout itself). Every path below is relative to that folder.

```sh
git clone --depth 1 --branch v0.42.1 https://github.com/thesunnysinha/job-hunt-autopilot.git
```

Enable **Job Hunt Autopilot** in Codex and review its PreToolUse hook. Codex setup starts with its own Site and profile. If you want to bring over an existing Claude profile or history, use the [optional import guide](IMPORT-CLAUDE.md) after connecting the Site.

## Deploy the Codex panel

Run `node codex-site/build.mjs` from the plugin folder. The build embeds the existing dashboard template and the Codex adapter in the Worker. For a Sites deployment, use a dedicated Site source checkout with `.openai/hosting.json` at its root. Use the generated `dist/server/index.js` as Worker source and copy `codex-site/drizzle` to the Site source root. Set the Site's project ID in the hosting manifest, keep the D1 binding named `DB`, and publish with owner-only access. The Sites packager includes migrations from `drizzle/`. Keep the project ID and DB binding when updating an existing Site.

In the Site's environment settings, set `JOBHUNT_OWNER_EMAIL` to your ChatGPT sign-in address and `JOBHUNT_RUNNER_KEY` to a randomly generated secret. The Site also checks that the browser visitor has a Sites-authenticated identity. Do not change its audience. For CLI access generate a Site service access token. In the local environment used to launch Codex, set:

| Variable | Value |
| --- | --- |
| `JOBHUNT_SITE_URL` | The private deployed Site HTTPS origin |
| `JOBHUNT_SITE_TOKEN` | The Sites service access token |
| `JOBHUNT_RUNNER_KEY` | The secret matching the Site runtime setting |

Keep tokens out of source, automation prompts and chat. The local CLI is `python scripts/jobhunt_site.py` and uses the system curl executable for HTTPS. Use `list COLLECTION` and `get COLLECTION ID` to read records. Use `create COLLECTION ID`, `update COLLECTION ID REVISION`, or `patch COLLECTION ID REVISION` with a JSON object on stdin. Update replaces the whole document and patch merges top-level fields. Exit code 9 means the record exists or its revision changed. Re-read before deciding whether to retry. The runner cannot create an owner approval or a new queue entry.

## Skills and project agents

The Codex plugin includes all 30 shared skills plus Codex setup and run helpers. A trusted local checkout provides all 18 corresponding project agents. The [Codex workflow guide](CODEX-WORKFLOW.md) explains how they use the Site, browser, and connectors.

## Verify and run

- From the root of a source checkout (one level above `plugin`), run `scripts/check.sh`, which runs the tests, `scripts/validate.py` and the Site worker tests.
- Run **job-hunt-setup** from a local Codex workspace. For a fresh Site, enter your profile and choose a job board when prompted. Then run **job-hunt-pilot** on a board you enabled. Sign in to that board yourself. The pilot stops before any action that could submit an application.
- Use **start-job-hunt** for a live run after verifying the selected boards and connectors. Confirmations and blockers go into the Site. Approve any Gmail reply in the panel before sending. Keep the same browser session across steps and hand off login, password, verification code, or CAPTCHA prompts.
- Enable recurring runs with **job-hunt-schedule** only after a scheduled dry run confirms desktop browser access and Site write-back. Manage the task in **Codex Scheduled**. The Site shows saved status and run history. Select **Live applications** in the Site's Schedule view to authorize scheduled submissions. Before moving live submission from one host to the other, pause the old scheduler and import its latest history. Resolve any uncertain submissions before resuming.
