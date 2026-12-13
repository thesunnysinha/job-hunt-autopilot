# Changelog

Keep a Changelog format. Newest first. Add entries under Unreleased as you work; `python3 scripts/release.py <patch|minor|major>` turns them into a dated release and bumps the version.

## [Unreleased]

## [0.27.0] - 2026-12-13

### Fixed

- Question keys ignore trailing context ("with Python in production", "for backend services") and read "Experience in X (in years)" as years, so one question stays one question.
- A whole-number years answer for a skill with no stated years is always asked once. It no longer borrows total experience as an estimate.

### Added
- Unknown form questions are asked once, not once per job. The answer-preparer gives each unanswerable question a stable key (`scripts/jobhunt_facts.py key`), the question is saved once in `questions`, and every blocked job that needs it waits on it. The panel shows an "Answer once, used for every job" card; after you answer, the answer is saved to your profile and every waiting job retries by itself (`jobhunt_facts.py retry`).
- `yearRounding` profile rule (nearest, up, down) and a `whole_number` flag on the answer gate, so a whole-number years field is answered under your rule instead of blocking the job for a decision. Setup asks for the rule and the common yes/no facts up front.
- The run-checker warns about open questions and says exactly which to answer.

## [0.26.1] - 2026-12-13

### Fixed

- A `failed` record with no page involved (browser crash, timeout) no longer needs an https link. `blocked` still does. The run check's vague-reason list matches the gate's, and `external` is a documented kind.

### Fixed
- Blocked and failed jobs can no longer be recorded as "Needs login." with no role or link. The `transition` gate now requires company, the real role, the exact https page, a blocker kind, a clear reason and a next step, and refuses to write anything less.
- With quick apply only on, a job that needs a company-site sign-up, login or external form is recorded as skipped and saved as a "for you to apply" lead with its link, instead of a vague blocked row.

### Added
- The run-checker flags thin blocked records: a fail for this run's, a warning for older ones.
- The panel shows each blocked job's next step.

## [0.26.0] - 2026-12-13

### Fixed

- Run check: a malformed platform entry is an invalid snapshot (exit 2), not a crash. An approved reply held on purpose with `heldReason` no longer fails. A scheduled run given no schedule data warns instead of skipping the check. A failed run no longer reports every missing lane.

### Added
- `run-checker` agent and `check-run` skill: the last step of every run checks it independently (run length and status, a lane with times for every enabled platform, sync freshness, mail read, approved replies sent, applied jobs verified, tracker rows, crawler ran, parallel or sequential matches real lane times, scheduled task alive) and records pass, warn or fail on the run. A failed check turns a `done` run into `needs_attention`.
- `scripts/jobhunt_runcheck.py`: the check rules, standard library only, exit 3 on fail.
- Control panel: "Last run check" card in Attention (your actions first) and a needs-attention status in the run history.

### Changed
- An approved reply that is still unsent after a full run is now a fail, not a note. A private resume Drive link is reported as "set the resume to Anyone with the link: Viewer". The check never changes Drive sharing itself.
- The scheduled prompt and `run-pipeline` end with the run-checker.

## [0.25.0] - 2026-12-13

### Added
- Web job crawler: `job-crawler` agent, `crawl-jobs` skill and `scripts/jobhunt_crawl.py`. It rotates role, keyword and location combinations across ATS career pages (Greenhouse, Lever, Ashby, Workable, Workday, SmartRecruiters), company career pages, job boards and the open web, remembers what it searched in `crawl/main`, skips recent queries and cleans, dedupes and filters results before reading postings. Found jobs go through the normal gates; with quick apply only on, jobs that are not quick apply are saved as `review` leads for the user. Settings: `exploreWebCrawler`, `crawlQueriesPerRun`.

## [0.24.0] - 2026-12-13

### Added
- Runs now record whether platforms ran in `parallel` or `sequential` mode, the fallback reason and per-lane start, finish and seconds, and the report says which. A silent fall back to one platform at a time is no longer allowed.
- `autoFixProfiles` setting: the platform syncer now updates out-of-date headline, summary, skills and preferences on each platform itself (copied verbatim from the base resume and profile, read back after saving, state `fixed`). Only what Claude cannot do stays with the user, and every such item says why (`why_manual`). Contact details, the resume without upload approval, passwords and privacy settings are never edited automatically. The `sync` gate rejects `stale` when auto fix is on; the `safety` gate has `edit_platform_profile`.

## [0.23.0] - 2026-12-13

### Added
- `quickApplyOnly` profile setting (panel Profile tab, Automation): apply only with each platform's own quick, easy or one-click apply. The `fit` gate denies jobs whose apply mode is external or unconfirmed, and the `safety` gate denies `leave_platform` and `create_account`, so a run cannot apply on a company site. The user's own queued links still go through with a flag. Company career pages are not explored while it is on.

## [0.22.0] - 2026-12-10

### Added
- Codex now packages all 24 shared skills and 16 project agents, alongside its own setup and run helpers.
- Codex live runs share the staged pipeline, track persistent job claims, and write to the private Site. Scheduled live mode requires a Site owner action.
- Gmail replies use a one-time approval for the exact original message, recipient, subject, and body.

### Changed
- The Codex dry run can start on any of the five supported job boards. Setup no longer requires LinkedIn.

## [0.21.1] - 2026-12-10

### Fixed
- Codex setup starts with its own profile and Site. Importing Claude data is an optional step.

### Added
- GitHub releases publish installable ZIPs for Claude and Codex. The README shows how to install either package.

## [0.21.0] - 2026-12-10

### Added
- Codex desktop preview with a private Control Panel, one-time import from Claude, and a LinkedIn dry run.

### Changed
- Both Control Panels use a section picker on narrow screens and show setup shortcuts before the first application.

## [0.20.1] - 2026-12-09

### Changed
- `setup-schedule` keeps the scheduled prompt in one file (`references/scheduled-prompt.md`: syncer, inbox and leads, parallel lanes, exploring), recreates a task the panel says exists but the task list does not, and refreshes the saved prompt of an existing task. `upgrade-plugin` now does that refresh after an update so scheduled runs never lag behind the plugin.

## [0.20.0] - 2026-12-09

### Added
- `platform-syncer` agent: platform sync now runs at the start of every run, scheduled or manual, before any lane, in its own browser tab. Every enabled platform must get a fresh result or the run reports "sync not run".

### Changed
- Platform sync is no longer "once a day"; the scheduled task prompt names it explicitly.

## [0.19.0] - 2026-12-09

### Added
- Opportunity mail: the Gmail handler now spots recruiter and job-alert mail with a role, drafts a reply that carries the latest resume as a Drive link, and saves apply links as `leads`. The orchestrator runs the link validator, then the apply agents on each lead, so mail, link check and applying work as one team. Panel Inbox shows the apply links and resume; Job queue shows "Found in your email".

## [0.18.0] - 2026-12-09

### Added
- Keep exploring (off by default): `explorer` agent and `explore-sources` skill search Google Jobs, company career pages, the web and look for new job platforms. Discovered platforms are added disabled for the user to approve; nothing is applied or signed up automatically.
- Settings in the panel Profile tab: `keepExploring`, per-source switches, `runBudgetMinutes` and `explorePercent`; the workflow plan returns `explore`, `apply_minutes` and `explore_minutes`.

## [0.17.0] - 2026-12-09

### Added
- Parallel runs: `platform-runner` agent runs one platform as its own lane in its own browser tab, so platforms run at the same time instead of one by one (up to `parallelPlatforms`, default 3, 1 means sequential). The orchestrator does Gmail, Drive, the Google Sheet, memory and the run log once, before and after the lanes.
- Atomic job claims (`claims/` documents) stop two lanes applying to the same job; workflow `plan` now returns `lanes`, `waves` and `max_parallel`.

### Changed
- The "one browser, one platform at a time" rule is now per lane: each lane uses its own tab by `tabId`; a platform never has two lanes. Sequential `run-platforms` stays as the fallback.

## [0.16.0] - 2026-12-09

### Added
- `scripts/release.py`: one command to cut a release. It bumps `version` in `plugin.json`, dates the Unreleased entries as the new release and prints the commit and tag commands.
- Version and changelog are kept in step: `validate.py` and a test fail if `plugin.json` and the newest changelog release disagree, if Unreleased is missing, or if releases are out of order.
- The panel sidebar shows the plugin version it was last upgraded to.

## [0.15.0]

### Added
- `update-plugin` skill (`/job-hunt-autopilot:update-plugin`): compares the installed version with GitHub, updates or reinstalls with the `claude plugin` commands, verifies the new version and continues on top of the existing panel.
- Update notice: at session start Claude is told, at most once a day, when a newer version is published, and offers the update.

## [0.14.0]

### Added
- `link-validator` agent, `validate-link` skill and `link` gate: when a job redirects to another site, the link is checked before anything is entered. The company's own site, a known ATS or a verified third-party recruiter is fine; scams, look-alike domains, fees, early ID requests and messenger-only contact are not. Verdict and reasons show in the application detail.
- `account` gate accepts hosts the link gate approved.

## [0.13.0]

### Added
- Blocked jobs now show why: the exact page link, the blocker type and a screenshot in the panel (Needs attention and the application detail), with a full-size view.
- You can reply on a blocked job: a comment plus I did it, Try again, Send info or Skip this job. Every run reads these first (`report-blocker` skill), verifies "done" on the platform before marking applied, and records what it did.
- `shotprep.py` shrinks screenshots to a small JPEG; never used for pages that show passwords, codes or tokens.
- The guard hook refuses Claude writing your reply fields.

## [0.12.1]

### Fixed
- Setup could finish without a schedule. New `setup-schedule` skill is now the last step of `setup-job-profile` and of `start-job-hunt`: it asks how often, for how long and when it may run, creates the scheduled task, verifies it exists and records it. The panel flags "No schedule is set up" in Needs attention.

### Added
- `gmail-handler` agent: the single owner of all Gmail access (inbox, sign-up codes, approved sends). The run pipeline and `account-creator` call it instead of touching mail themselves.
- Updates continue on top of existing data: `upgrade-plugin` skill and `jobhunt_migrate.py` plan what is new since the panel's version, republish the design over the same link, and ask only about new decisions such as the schedule. A SessionStart notice tells Claude when the plugin version changed. Profile, answers, applications, queue and logins are never re-asked or overwritten.
- Run period: `endsAt` in `schedule/main`; the run disables the scheduled task itself once it has passed.

## [0.12.0]

### Added
- `account-creator` agent and `create-account` skill: helps create an account on a company careers site or ATS. Needs the user's approval in chat for each site; unattended runs only write a sign-up hand-off. Fills only profile fields, never types passwords or codes, leaves marketing boxes unticked, shows emailed codes on the panel, records the account without secrets.
- `account` gate: https, company domain or known ATS only, no shorteners or bare IPs, no password, code or identity fields, one account per site, terms need separate approval.
- `sync-platforms` skill and `sync` gate: per platform check of login, resume, headline, summary, skills, experience, pay and notice, and contact against the base profile. "In sync" needs evidence, "Needs you" needs a named action such as uploading a resume.
- Panel: Platform sync matrix with "I did it" buttons, Accounts view, sync items in Needs attention.
- Guard hook refuses passwords, codes, tokens and cookies in `accounts/` records.

### Changed
- Panel restyle: indigo accent, depth and motion, animated charts and counters, slide-in drawer with scrim, Ctrl+K jump menu, theme switch. Motion respects reduced-motion.

## [0.11.0]

### Added
- Inbox: Gmail job emails in the panel with category, interview times and a humanized suggested reply. Replies send only after the user presses Approve in the panel, to the original sender, with the exact approved text.
- Schedule page: live countdown to the next run, pause and resume, run every 1 to 24 hours, run now, and run history with a chart. Uses the Claude Code Remote connector from the page.
- Memory page and `memory.md` notebook in the panel that every run reads first and appends to, screened by a new `memory` gate.
- Hand-offs: sign-up, sign-in, password, code and CAPTCHA steps are shown in Needs attention for the user; verification codes found in Gmail are shown, never typed.
- PreToolUse guard hook: denies password and code entry, forwarded mail, email text that did not pass the `reply` gate (single use, 15 minutes), Claude approving its own drafts or queueing jobs, and secrets in memory.
- Skills `check-inbox`, `handoff-to-user`, `hunt-memory`; gates `reply` and `memory`; safety actions `read_mail`, `send_reply`.

## [0.10.0]

### Added
- Job queue: a Job queue section in the control panel where you paste job links. Every run, including scheduled ones, takes pending links first, before any search, and writes the outcome back to each queue item.
- `user_queued` option on the fit gate: location, experience and pay mismatches become flags for jobs you queued; already applied, avoided ATS, deal-breakers and safety rules still deny.

## [0.9.0]

### Added
- Control panel redesign shipped as the plugin's single dashboard template: left sidebar, overview KPIs, daily applications chart with table view, outcome mix, platform bars, platform health, application detail drawer, Documents section (Drive and tracker links), grouped profile settings, light and dark themes, `?demo` preview with sample data.
- `tailor-resume` skill: the base resume is the only fact source; humanize, lint gate, then tailor gate.
- `avoid_ats` rule in the fit gate (for example skip PyjamaHR jobs).
- Answer gate handles dropdown options and requires a stated fact for choice and text answers.
- Dashboard tests and validator checks (structure, self-contained, JS parses).

## [0.8.0]
### Added
- Modular package `scripts/jobhunt/`: `common`, `models`, one module per gate under `gates/`, `workflow`, `cli`, `bootstrap`. `jobhunt_gates.py` and `jobhunt_workflow.py` stay as thin, stable entry points.
- SessionStart hook (`hooks/hooks.json`, `scripts/ensure-deps.sh`) installs pydantic into the plugin data folder; `bootstrap` finds it. A missing pydantic fails closed with a clear message.
- Eval suite `evals/` (5 cases: years over experience, CAPTCHA and password, tailoring without fabrication, cover letter style, fit deal-breaker).
- `.claude-plugin/marketplace.json`, `network.hosts`, agent `maxTurns` and `color`, `fit-triager` limited to Bash and Read.
- `docs/optional-google-mcp.md`: why Google's Workspace MCP servers are not bundled and how to add them yourself.
### Changed
- `start-job-hunt` is `disable-model-invocation: true` (it creates a schedule); run it with `/job-hunt-autopilot:start-job-hunt`.
- `validate.py` also checks hooks, script permissions and eval cases.

## [0.7.3]
### Fixed
- Skills and agents called the gate scripts by a relative or placeholder path that does not resolve from a user's project. They now use `${CLAUDE_PLUGIN_ROOT}/scripts/...`, which Claude Code substitutes inline.
### Changed
- `job-gates`, `humanize-text` and `browser-fallback` are `user-invocable: false` (background knowledge, not actions).
- `plugin.json` gains `displayName` and `license`; `claude plugin validate --strict` now passes with no errors.

## [0.7.2]
### Changed
- The humanizer step is bundled as `humanize-text`, so it installs with the plugin. New `lint` gate backs it deterministically (dashes and contrast frames deny; stock words flag).

## [0.7.1]
### Changed
- Cover letters, tailored resume wording and free-text answers go through the `humanizer` skill before the gates; the workflow requires `humanized` before the tailor stage can advance.

## [0.7.0]
### Added
- Drive and Sheets tracking: `setup-drive-tracker` skill, `sheet-tracker` agent (live row updates with the Sheets connector, dated snapshot without it).
- Tailoring agents: `resume-tailor`, `cover-letter-writer`, `drive-organizer`; files saved as Job Hunt / Company / Role.
- `tailor` gate (no new skills, no new numbers, no placeholders, page limit; job gaps are flagged, never added) and `drivepath` gate.
- Bounded retry loop: per-ticket `max_retries` (1 to 10, default 3), attempts counted per stage and reset on progress.
- New `tailor` stage and sheet-logged evidence; a record failure never un-applies a job.

### Changed
- `job-scout` reads each job's detail pane and link; `fit-triager` returns jobs with missing facts as `needs_detail` (found in the dry run).
- `run-pipeline` documents the loop and the stage table; the reporter logs through `sheet-tracker`.

## [0.6.1]
### Added
- `icon` in `plugin.json` points to `assets/logo.png` for directory listings.

## [0.6.0]
### Added
- Logo: `assets/logo.svg`, `assets/logo-lockup.svg` and PNG exports.
- Multi-agent workflow: `run-pipeline` orchestrator and six agents (`job-scout`, `fit-triager`, `answer-preparer`, `applicator`, `verifier`, `reporter`).
- `scripts/jobhunt_workflow.py`: typed Ticket and stage machine, evidence required per stage, lane planner, 9 tests.
- Verifier stage: nothing is recorded as applied without confirmation.

## [0.5.0]
### Added
- `job-gates` skill and `scripts/jobhunt_gates.py`: Pydantic gates for fit, answers, safety and status transitions, with 23 tests.
- Skills now call the gates before applying, answering, submitting and writing statuses.

## [0.4.0]
### Added
- Bundled Playwright MCP and Chrome DevTools MCP (pinned versions) and a `browser-fallback` skill with explicit limits.

## [0.3.0]
### Added
- Contribution files: LICENSE, CONTRIBUTING, CODE_OF_CONDUCT, SECURITY, issue and PR templates, validation script and CI workflow.
- Platform playbook template and architecture doc.

### Changed
- Removed a personal salary figure from an example in the LinkedIn skill.

## [0.2.0]
### Added
- Job Hunt Control Panel (dashboard) with Needs attention, Platforms, Applications, Answers and Profile tabs.
- `setup-dashboard`, `run-platforms`, `stop-job-hunt` skills. Platforms are user configurable.

## [0.1.0]
### Added
- Initial skills: profile setup, LinkedIn Easy Apply, job boards, start-job-hunt.
