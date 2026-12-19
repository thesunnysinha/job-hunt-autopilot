<p align="center"><img src="plugin/assets/logo-lockup.svg" alt="Job Hunt Autopilot" width="420"></p>

# Job Hunt Autopilot

Applies to jobs for you on the job sites you list and on company career sites, answers screening questions only
from facts you gave, and keeps everything in a private Job Hunt Control Panel. Anything that needs you (a question,
a reply to approve, a sign-in, a human check) waits on one **Your turn** list.

```mermaid
flowchart LR
    You([You]) -->|run or schedule| Hunt[run-pipeline]
    Hunt --> Lanes[One lane per job site<br/>in parallel]
    Hunt --> Mail[gmail-handler<br/>replies you approve]
    Hunt --> Refs[Referrals<br/>messages you approve]
    Lanes -->|every step through typed gates| Sites[Job sites and company sites]
    Lanes --> Panel[(Your private<br/>Control Panel)]
    Mail --> Panel
    Refs --> Panel
    Panel -->|Your turn list| You
    Panel -.->|mirror| Sheet[[Google Sheet]]
```

How the whole thing works, with diagrams of every stage and state: **[plugin/docs/ARCHITECTURE.md](plugin/docs/ARCHITECTURE.md)**.
Every setting and its default: **[plugin/docs/SETTINGS.md](plugin/docs/SETTINGS.md)**.

## Quick start (for a friend)

1. **Install.** In Claude Desktop open **Settings**, **Plugins**, **Add**, **Add Marketplace**, enter
   `https://github.com/thesunnysinha/job-hunt-autopilot`, press **Sync**, and install **Job Hunt Autopilot**.
2. **Open Cowork with a folder connected.** The plugin keeps one small file there (`job-hunt-config.md`) that points
   to your panel.
3. **Say "set up my job hunt".** It builds your private Control Panel, asks for your profile once (roles,
   locations, experience, pay, notice period) and reads your resume. Anything your resume or LinkedIn already
   says is not asked.
4. **Sign in to your job sites** in the browser it uses (LinkedIn, Naukri, Foundit and the like). It never types
   your passwords.
5. **Pick a schedule** when it asks (for example every 4 hours for two weeks), or say "run the hunt" any time.
6. **Check Your turn** on the panel now and then: answer questions once, approve reply drafts, clear any human
   checks. Everything waiting on that answer finishes on the next run.

To stop, say "stop the hunt". To update, say "update the plugin".

## Install

Use the tag on [the latest release page](https://github.com/thesunnysinha/job-hunt-autopilot/releases/latest) for the
command-line installs below. These examples use `v0.43.3`.

### Claude

The Desktop steps are in Quick start above. Claude Code asks a few optional first-run settings when you install
(target roles, locations, experience, notice period, quick apply only, job sites at the same time, minutes per run,
referrals). Setup uses them so it asks you less; change them later with `claude plugin configure job-hunt-autopilot`
or on the panel's Profile and Settings pages, which always win.

```sh
claude plugin marketplace add "https://github.com/thesunnysinha/job-hunt-autopilot.git#v0.43.3"
claude plugin install job-hunt-autopilot@job-hunt-autopilot-marketplace
```

### Codex

```sh
codex plugin marketplace add thesunnysinha/job-hunt-autopilot --ref v0.43.3
codex plugin add job-hunt-autopilot@job-hunt-autopilot-marketplace
```

Follow the [Codex setup guide](plugin/docs/CODEX.md) to open a local project, review the hook, and connect your private Site.
Use the dry-run pilot to check a board before starting a live hunt.

### ZIP files

The [latest release](https://github.com/thesunnysinha/job-hunt-autopilot/releases/latest) also includes ZIPs for
manual installs.

## What it does

- **Finds jobs** on your saved sites (reading a site's own data where it can, which is faster and meets fewer human
  checks), on company career pages and public ATS job feeds, and from job mail. Each job gets a 1 to 5 fit score;
  passed walk-in dates, dead links, reposts and jobs you already applied to are skipped.
- **Applies** on LinkedIn Easy Apply (filled and saved for you to press Submit, by default), on Naukri, Foundit,
  Hirist, Instahyre, Cutshort, Wellfound and other boards, and on company sites and ATS forms (Greenhouse, Lever,
  Ashby, Workday and the like). A board job that sends you to the company site is finished in the same run.
- **Answers questions only from your facts**: your profile, answers you saved, your resume, then your LinkedIn.
  Anything else is asked once on the panel and every job waiting on it retries next run. Written questions get a
  draft from your resume and LinkedIn that you approve first.
- **Confirms every application** in the site's own applied list before counting it.
- **Handles mail**: saves job mail, drafts humanized replies with your resume attached, follows up after 7 days with
  no reply, and sends only what you approved.
- **Asks for referrals** from contacts you saved, in waves, with gentle follow-ups, and applies directly once the
  follow-ups are over. Every message is a draft you approve.
- **Tailors** a resume and cover letter per job from your base resume only, saved in Drive under Company / Role.
- **Prepares interviews**: a prep pack per upcoming interview in your mail.
- **Keeps going**: parallel lanes, a time budget per application (15 minutes and 150 browser actions by default),
  recorded form paths replayed on the next visit (labels only, never your answers), recovery of stopped runs, an
  hourly catch-up for missed runs, and an independent check at the end of every run.

## Skills

| Area | Skills |
|---|---|
| Setup | `setup-dashboard`, `setup-job-profile`, `setup-drive-tracker`, `setup-schedule`, `start-job-hunt`, `stop-job-hunt`, `update-plugin`, `upgrade-plugin` |
| Running | `run-pipeline` (default), `run-platforms`, `check-run`, `hunt-memory`, `/job-hunt-autopilot:hunt` (Claude Code workflow) |
| Finding | `crawl-jobs`, `explore-sources`, `sync-platforms` |
| Applying | `apply-linkedin`, `apply-job-boards`, `browser-fallback`, `validate-link`, `create-account`, `report-blocker`, `handoff-to-user` |
| Answers and writing | `record-answers`, `answer-recruiter-questions`, `tailor-resume`, `humanize-text`, `job-gates` |
| Mail, referrals, interviews | `check-inbox`, `referrals`, `interview-prep`, `setup-telegram` (see drafts and run summaries in your own Telegram bot, skip or rewrite drafts; approving stays on the panel) |

The 18 agents behind them are listed in [plugin/docs/ARCHITECTURE.md](plugin/docs/ARCHITECTURE.md#the-parts).

## Control panel

- **Overview**: today's runs and counts.
- **Your turn**: one list of everything that waits on you, with counts on the sidebar badges: questions to answer
  (with how many jobs each unblocks), written-answer drafts to approve, reply drafts, LinkedIn applications to
  submit, human checks to clear, sign-ins and sign-ups, and blocked jobs.
- **Applications**: every job with status, filters and search; blocked ones show the reason, the page and a screenshot.
- **Job queue**: links you add for the next run.
- **Inbox**: job mail with drafted replies (newest drafts first), upcoming interviews and their prep packs.
- **Referrals**: contacts, asks and where each referral stands.
- **Answers**: saved answers, where each came from (you, your resume, your LinkedIn), and drafts to approve.
- **Insights**: a per-site scorecard (success rate, minutes per application, top block reason) and where replies
  come from.
- **Platform sync**, **Platforms**, **Accounts** (never with passwords), **Documents**, **Memory** (lessons from
  past runs), **Schedule**, **Profile** (your facts and settings, and resume upload approval).

## Safety

- Never types your passwords or one-time codes, never solves human checks on its own, never pays.
- Never sends mail, referral messages or LinkedIn messages you did not approve; the guard hook compares the exact text.
- Never creates an account without your yes; you type the password and code.
- Never guesses an answer; a value is typed only when your facts back it.
- Typed gates decide before every apply, answer, send and status change, and fail closed. Details in
  [plugin/docs/ARCHITECTURE.md](plugin/docs/ARCHITECTURE.md#gates-and-the-guard-hook).

### When a scheduled run meets a step that needs you

A scheduled run has nobody at the computer to say yes, so it does not wait for you. It parks the step, carries on
with other jobs, and lists what needs you on **Your turn**:

- **LinkedIn Easy Apply**: filled and saved for you to press Submit, unless you set Profile `linkedinSubmit` to let
  the run submit.
- **Signed-out platforms**: the run switches to your own Chrome if Claude in Chrome is connected and you are signed
  in there (Profile `useChromeWhenSignedOut`); otherwise the platform shows as signed out until you sign in and mark it.
- **New accounts and site sign-ins**: a sign-up or login card with the page. A scheduled run fills nothing there:
  you sign up or sign in yourself, and Claude puts any emailed code on the panel for you.
- **Human checks**: the run first tries another route to the same job (the same posting on another platform, or a
  mail to the employer or a referral ask, each drafted for your approval); a job with no other route is listed for
  you to clear.
- **Resume uploads**: a resume is uploaded only when it comes from the version you approved on Profile or you pressed
  Always allow (which covers resumes, not cover letters); otherwise the run applies with the resume already on that site, or the job waits.
- **Chrome site approvals**: when a run works in your Chrome, Claude in Chrome asks before acting on each new site
  ("New permissions required"). Nobody is there to answer, so that job waits on Your turn with the site named. Choose
  "Always allow actions on this site" on the prompt, or set the extension's mode to "Automatically approve", and later
  runs pass that site; press Try again on the waiting job. The extension's guide says it still asks before downloads,
  sensitive entries and authorizations.
- **Mail, referral and LinkedIn messages**: drafted only; each goes out after you approve it. Drafts for WhatsApp,
  phone or other channels are yours to send.
- **Answers**: facts such as pay, notice and years, and yes/no or choice questions, are asked on Your turn when your
  profile, resume and LinkedIn do not give them. Written answers wait there as drafts for you to approve. Only a
  short number or text judgment call may go in as an estimate, flagged on the application so you can check it.

So look at Your turn after runs; a job that waits there is not lost.

## Needs

- Claude Desktop with a connected folder, or Codex Desktop with a local checkout and a private Site.
- You signed in to each job site in the browser the run uses.
- Resume uploads: keep your resume uploaded on each site, or connect Claude in Chrome so uploads can come from your
  computer. Uploads without asking happen only for the resume version you allowed on the panel.
- Python 3.10+ and pydantic 2.6 or newer.
  - Claude runs the safety guard and the gates with the command `python3`, and Codex with `python`. If that command is
    missing or is not a working Python where the plugin runs (on Windows, `python3` and `python` can be Microsoft Store
    shortcuts that only open the store), the guard does not run at all and cannot stop a blocked action for you.
  - Claude tries to install pydantic into the plugin's data folder at session start, only when no pydantic can be
    imported, and without telling you if it fails. An older pydantic already installed has to be upgraded by hand.
  - When pydantic cannot be found, the gates exit with an error. Claude's skills then apply the written rules by hand;
    Codex reports that the gate could not run before typing or submitting anything.
- Optional: Node.js, so the bundled Playwright and Chrome DevTools MCP servers can start. They use their own browser
  profile, so sign in there once.

## Privacy

Your profile includes salary details. It lives in your private panel and is used only to fill forms you authorized.
Do not share the panel unless you mean to.
