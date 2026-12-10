# Job Hunt Autopilot in Codex desktop

Install the plugin using the [Codex marketplace commands](../README.md#codex). To give the runner a local project, clone the same release tag you installed and open the checkout in a Local Codex chat.

```sh
git clone --depth 1 --branch v0.21.1 https://github.com/thesunnysinha/job-hunt-autopilot.git
```

Enable **Job Hunt Autopilot** in Codex and review its PreToolUse hook. Codex setup starts with its own Site and profile. If you want to bring over an existing Claude profile or history, use the [optional import guide](IMPORT-CLAUDE.md) after connecting the Site.

## Deploy the Codex panel

Run `node codex-site/build.mjs` from the checkout. The build embeds the existing dashboard template and the Codex adapter in the Worker. For a Sites deployment, use a dedicated Site source checkout with `.openai/hosting.json` at its root. Use the generated `dist/server/index.js` as Worker source and copy `codex-site/drizzle` to the Site source root. Set the Site's project ID in the hosting manifest, keep the D1 binding named `DB`, and publish with owner-only access. The Sites packager includes migrations from `drizzle/`. Keep the project ID and DB binding when updating an existing Site.

In the Site's environment settings, set `JOBHUNT_OWNER_EMAIL` to your ChatGPT sign-in address and `JOBHUNT_RUNNER_KEY` to a randomly generated secret. The Site also checks that the browser visitor has a Sites-authenticated identity. Do not change its audience. For CLI access generate a Site service access token. In the local environment used to launch Codex, set:

| Variable | Value |
| --- | --- |
| `JOBHUNT_SITE_URL` | The private deployed Site HTTPS origin |
| `JOBHUNT_SITE_TOKEN` | The Sites service access token |
| `JOBHUNT_RUNNER_KEY` | The secret matching the Site runtime setting |

Keep tokens out of source, automation prompts and chat. The local CLI is `python scripts/jobhunt_site.py` and uses the system curl executable for HTTPS. Use `list COLLECTION` and `get COLLECTION ID` to read records. Use `create COLLECTION ID`, `update COLLECTION ID REVISION`, or `patch COLLECTION ID REVISION` with a JSON object on stdin. Update replaces the whole document and patch merges top-level fields. Exit code 9 means the record exists or its revision changed. Re-read before deciding whether to retry. The runner cannot create an owner approval or a new queue entry.

## Skills and project agents

The Codex plugin exposes gates, draft editing, link validation, resume tailoring, and blocker reporting as separate skills. A trusted local checkout also has four custom Codex agents for fit triage, screening answers, link validation, and resume tailoring. These agents return their results to the parent chat.

## Verify and run

- From a source checkout, run `python -m pytest -q`, `python scripts/validate.py`, and `node --experimental-sqlite --test codex-site/worker.test.mjs`.
- Run **job-hunt-setup** from a local Codex workspace. For a fresh Site, enter your profile and choose a job board when prompted. Then run **job-hunt-pilot** on a board you enabled. Sign in to that board yourself. The pilot stops before any action that could submit an application.
- Verify each additional board and the Gmail, Drive and Sheets connections from the same local project before relying on live runs. Use **job-hunt-run** for a manual preview. Codex prepares applications and records outcomes in this release. Submit applications and send replies yourself. Keep the same browser session across steps, and stop any item requiring a login, password, code or CAPTCHA.
- Enable recurring runs with **job-hunt-schedule** only after a scheduled dry run confirms desktop browser access and Site write-back. Manage the task in **Codex Scheduled**. The Site shows its last saved state and run history. Before moving live submission from one host to the other, pause the old scheduler and import its latest history. Resolve any uncertain submissions before resuming.
