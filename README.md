<p align="center"><img src="assets/logo-lockup.svg" alt="Job Hunt Autopilot" width="420"></p>

# Job Hunt Autopilot

Applies to jobs for you on any job platform you list, then reports every application and screening answer. A private Job Hunt Control Panel shows what needs you.

## Install

Install through the GitHub marketplace. Use the tag on [the latest release page](https://github.com/thesunnysinha/job-hunt-autopilot/releases/latest) for the command-line installs below. These examples use `v0.22.0`.

### Claude

In Claude Desktop, open **Settings**, select **Plugins**, then choose **Add Marketplace** from **Add**. Add `https://github.com/thesunnysinha/job-hunt-autopilot`, select **Sync**, and install **Job Hunt Autopilot**. Open Cowork with a local folder connected.

To install a specific release in Claude Code, run:

```sh
claude plugin marketplace add "https://github.com/thesunnysinha/job-hunt-autopilot.git#v0.22.0"
claude plugin install job-hunt-autopilot@job-hunt-autopilot-marketplace
```

### Codex

```sh
codex plugin marketplace add thesunnysinha/job-hunt-autopilot --ref v0.22.0
codex plugin add job-hunt-autopilot@job-hunt-autopilot-marketplace
```

Follow the [Codex setup guide](docs/CODEX.md) to open a local project, review the hook, and connect your private Site. Use the dry-run pilot to check a board before starting a live hunt.

### ZIP files

The [latest release](https://github.com/thesunnysinha/job-hunt-autopilot/releases/latest) also includes ZIPs for manual installs.

## Skills

- **setup-dashboard**: creates your control panel (a private page with its own saved data).
- **setup-job-profile**: one-time interview; saves your facts to the panel. Forms are answered only from these.
- **run-platforms**: one pass over every enabled platform in the panel. Detects login walls and failures and records them.
- **apply-linkedin**, **apply-job-boards**: playbooks for Easy Apply and for Naukri-style boards with company-site redirects.
- Writing quality: cover letters, tailored summaries and free-text answers pass through the bundled `humanize-text` skill and a deterministic `lint` gate. Nothing extra to install.
- **run-pipeline**: multi-agent staged workflow: scout, triage, prepare, apply, verify, report, with a typed ticket state machine.
- **`/job-hunt-autopilot:hunt`** (Claude Code): the same run as a dynamic workflow in the background, with progress in `/workflows`.
- **setup-drive-tracker**: creates a Drive folder and a Google Sheet tracker; saves tailored resumes and cover letters under Company/Role.
- **job-gates**: Pydantic-typed checks for fit, answers, safety and status changes. Fails closed, with tests.
- **browser-fallback**: switches to Playwright or Chrome DevTools MCP when the main browser cannot upload, open tabs or explain a failing form. Never used to bypass CAPTCHAs or blocks.
- **create-account** and the **account-creator** agent: prepares a company-site sign-up after you approve the site; you type the password, code and CAPTCHA.
- **sync-platforms**: checks every platform profile against your base profile and shows what is in sync and what needs you (for example a resume upload).
- **validate-link** and the **link-validator** agent: checks a job's redirect to another site is the company, a known ATS or a verified recruiter, and not a scam, before anything is entered.
- **report-blocker**: when a job is blocked, shows you the reason, the page link and a screenshot in the panel; your reply and comment are read on the next run.
- **gmail-handler** agent: the only part that touches Gmail. Reads job mail, drafts humanized replies, finds sign-up codes for you, sends only replies you approved.
- **update-plugin**: run `/job-hunt-autopilot:update-plugin` to check for a newer version and update or reinstall from GitHub. A session notice also tells you when one is out.
- **upgrade-plugin**: after you update the plugin, continues on top of your existing panel and profile and asks only about new things.
- **setup-schedule**: last step of setup. Asks how often and for how long, creates the scheduled task and confirms it exists.
- **start-job-hunt**: runs a pass and can schedule it every few hours.
- **stop-job-hunt**: pauses or deletes the schedule.

## Control panel tabs

- Needs attention: platforms needing login, failed platforms, blocked or failed jobs, with Mark logged in and Mark resolved buttons
- Platform sync: matrix of what is in sync on each site, with the manual steps listed
- Accounts: company-site accounts Claude helped prepare, never with passwords
- Platforms: add, edit, enable or disable any job site; search URL template, login URL, apply method, notes
- Applications: every job with status, filters and search
- Answers: saved screening answers, each marked stated or estimate
- Profile: the facts forms are answered from

## Needs

- Claude Desktop with a connected folder, or Codex Desktop with a local checkout and a private Site.
- You signed in to each job site in the built-in browser. Claude never types passwords or solves CAPTCHAs.
- Resume uploads are not possible from the built-in browser; keep your resume already uploaded on each site, or let `browser-fallback` use Playwright for it.
- Python 3.10+. pydantic installs itself on session start (hook); without it the gates fall back to a manual checklist.
- Optional: Node.js, so the bundled Playwright and Chrome DevTools MCP servers can start. They use their own browser profile, so sign in there once.

## Privacy

Your profile includes salary details. It lives in your private panel and is only used to fill forms you authorized. Do not share the panel unless you mean to.
