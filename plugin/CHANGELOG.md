# Changelog

Keep a Changelog format. Newest first. Add entries under Unreleased as you work; `python3 scripts/release.py <patch|minor|major>` turns them into a dated release and bumps the version.

## [Unreleased]

### Fixed
- Runs close the Chrome tabs they opened when they are done, so a new tab group no longer stays behind after every run. A tab that waits on you is kept.

## [0.45.0] - 2026-12-31

### Changed
- The panel has a new look and new navigation: five places (Today, Jobs, Messages, Insights, Setup) in a dark side rail, or a bottom bar on phones, with Your turn opening first. No page or saved value was removed.
- Your turn is now a list with the open item beside it (on a phone, one then the other). There is one row for everything that waits on you, and you can answer, approve or clear it right there. Resume and platform sync steps no longer stop at six.
- Applications is a list with the job beside it instead of a table and a slide-over, with a box on top to paste a job link. The filters use plain words.
- Inbox, Referrals and Outreach use the same list with the open item beside it. Your contacts sit under the referral list.
- In these lists, nothing else opens in place of an item that leaves; you choose the next one. The list keeps its place, and unsaved typing stays with the item you typed it on.
- Settings and Profile show one row per setting with on and off switches, and a save bar that says when something is not saved yet. Platforms are rows that open to their fields. On a phone, tables show as cards.
- Each area has one colour, with one typeface, smaller controls and status shown as a dot with words.
- In the Codex copy, Import Claude data is now in Settings.

## [0.44.0] - 2026-12-31

### Added
- Resume tailoring is recorded on every applied job (tailored, not needed or not possible, with why), lanes run the `tailor-resume` skill before any upload, the report counts each, and with `tailorResume` `needed` or `always` the run check fails a run whose applied job has no record, says tailored without a saved file, or says not needed under `always`. It also reports applications the run counted but did not record under its id, and a check given no profile. A tailored file carries the base resume version and tailor result the upload gate needs, and without Drive nothing is tailored.

### Fixed
- Copies of one opening on different sites, however they punctuate the company and role, now share one referral record, so your contacts are asked once, including for 30 days after that record finished: a copy of a job you skipped or that is done is left alone, and a copy of a closed posting is applied to directly without asking anyone again. A repost on the same site gets a record of its own instead of being held back every run, and a referral for one company no longer holds the same role at another whose name starts the same way.
- Parallel platform lanes now ask for referrals: each lane routes the jobs that pass the fit gate (not your queued links or company invites), holds back those at a company where you have contacts, and the run drafts the asks for your approval. With no contacts saved, lanes apply as before, and the run check says to add contacts when referrals are on.
- Scheduled runs no longer try to upload a resume from the built-in browser, where the upload waits for an approval nobody can give. They upload through Claude in Chrome, or through Playwright with the file copied into the session folder first. When neither can, the job is blocked once as an upload with the next step, and is not opened again while Chrome is not connected, whichever way the run applies. A refused upload approval is recorded as one and waits for Try again, and a form that offers the resume already on the account is submitted with it instead of being parked.
- Blocked and failed applications are always saved complete: a write that sets either status without a known blocker kind, a reason and a next step is refused with what to add (guard and Codex site commands). `time_budget` is now an accepted kind. The run check also counts the older `needs_answer` and `answers` kinds as waiting on an answer.
- Catch-up runs: the check now reads the allowed hours and other values as the panel stores them. "any" no longer stops the check with an error, daytime-only wording is understood, hours it cannot read stop the check, and a next run time already in the past no longer causes a missed run to be skipped.

## [0.43.3] - 2026-12-19

### Fixed
- The send guard no longer blocks mail you approve in conversations that only talk about the job hunt. Its mail rules still apply for the whole session once it does hunt work (a plugin skill, agent, workflow, slash command or script, a write to your panel, or a read of the panel's drafts), so a hunt run stays fully guarded. A prompt or chat message that mentions the plugin, another panel read, or a machine with no panel known no longer turns them on, and a session that older versions marked only from such talk is let go once its transcript shows no plugin work.

## [0.43.2] - 2026-12-19

### Changed
- The panel's sidebar groups related pages together: Today (Overview, Your turn), Jobs (Job queue, Applications, Documents, Insights), Messages (Inbox, Referrals, Outreach), Sites and accounts (Platforms, Platform sync, Accounts), About you (Profile, Answers) and How it runs (Settings, Schedule, Memory). Every page, link and saved value stays as it was.

### Fixed
- Upgrading no longer lists panel changes from versions your panel already has as new work each time.

## [0.43.1] - 2026-12-19

### Changed
- Settings has its own page in the panel's sidebar. Profile keeps only facts about you (identity, what you are looking for, experience and pay, other saved facts) and your resume uploads. Settings holds how the hunt runs, in short groups (applying; browser, time and schedule; exploring; follow-ups and referrals; recruiter outreach; Telegram with its card; Drive and tracker) plus Always allow. Each page saves only its own fields, and every saved value stays as it was.

## [0.43.0] - 2026-12-19

### Added
- Telegram on the panel: Profile has a Telegram card that shows whether your bot is linked (by its public name), when a run last checked and sent, and the setup steps with the exact command for your computer, which each run fills in. A Telegram switch under Automation turns it off for runs without unlinking. The bot token is still typed only in your Terminal: every run reads the panel, so a token saved there would be copied into each run, and the card says so.
- Recruiter outreach now runs: each run (when outreach is on in Profile, Automation) searches LinkedIn hiring posts, drafts a note for each new recruiter, checks pending connection requests, and sends only the drafts approved in Outreach, exactly as approved and to the person they were approved for. A draft that changed after approval goes back for a new approval. In Codex the drafts are saved for you to send yourself.
- Telegram scheduled mode (`setup-telegram`): link your own bot once from a terminal with a one-time /start code. Each scheduled run sends a one-line summary and each new draft, reads your taps and replies at the start of the next run, and answers /status, /jobs and /help. Skip drops a draft, and a reply starting with `NEW:` and your text replaces it. Approving stays on the panel, where you see who a draft goes to, so Telegram cannot send anything. Only your linked private chat counts, and only the last action per draft is used. The token stays in a private file on your computer. No server and no deploy. Off until you set it up.
- Job queue: every link you add goes to the Company site lane, which starts first on every run (even with quick apply only on or the company-site hunt off). It checks the link with link-validator, then finds the same role on the company's own careers site and applies there. When the company's site has no posting and your link is on a job platform, the link is marked for that platform (`routeTo`) and its lane takes it next run, or the run tells you to sign in there. A link to a job platform you have not saved adds that platform to your Platforms, so you only need to sign in. A site you turned off on the panel is never added back. A link a crashed lane left in progress is sent back to its lane as `blocked` with `routeTo`, since only you can set a link to pending (the old reset to pending was refused). A link whose lane stopped after pressing Submit is not given back to that lane until the verifier has checked it, so it is never applied twice. With quick apply only on, the Company site lane opened for your links takes only them and starts first, and jobs discovery finds stay leads; when the company-site hunt is on, the lane still waits for discovery and takes your links first. A saved platform is recognised by its job board under any name ("Naukri.com", "LinkedIn Jobs"), so it is never added twice. Board hand-overs to the Company site lane are written as `blocked` with `routeTo` too (the guard refused them as pending, so they were lost). The run check fails a run that leaves an older link, pending or sent back, with no reason (also on a recheck), warns on links left in progress, and lists links waiting on you, including ones waiting for you to sign in to their platform, but not ones a signed-in platform takes next run.
- Run lock: only one hunt runs at a time. A run creates the panel doc `lock/run` before its runs doc, so a second run (an overlapping schedule, a catch-up or a manual run) stops without starting instead of applying twice or having its own `recover` close a run that is still going. `jobhunt_workflow.py lock` hands over a lock left by a run that ended or went 75 minutes (above the 60-minute lane stall limit) without a beat from it or its lanes, and ignores beats dated in the future, reading a time written without its offset in your time zone (or keeping the lock when that is unknown); a run that still beats keeps it, even past its time budget. The lock is taken before anything else (the Setup section, the Chrome login recheck and the panel upgrade), badly written times in the panel docs count as no beat instead of stopping every run, a lock with no usable time is treated as stopped and one that names no run is judged by its times (so a badly written live lock is not taken), the Codex Site's `{id, data, revision}` reply is read as the lock inside it, and a holder whose runs doc ended keeps the lock for 30 minutes after its last beat while it reports and releases it. The run and its discovery agents refresh the lock as they go, and a run that finds it taken over or missing finishes what is in progress and stops. A run stopped by the lock skips the run-checker. The workflow checks the lock before each wave of lanes, lanes check it before each new job, the catch-up check judges the lock's holder with the same check (its lanes' beats included) and leaves a live one alone, upgrades refresh the catch-up check's saved prompt as well as the scheduled one, a lock check that returns nothing twice counts as a lost lock, a run that lost the lock still finishes recording without beating or releasing it, and the workflow frees the lock when recording stops and releases it at the end by setting `releasedAt`, which a Codex runner may write. The Codex panel accepts the `lock` and `lanes` collections (so lanes can beat there) and never imports them. run-pipeline, the scheduled prompt, the hunt workflow and the panel docs say so. A panel that can't store the lock (a Codex Site deployed before this change) stops the run instead of letting it go on unlocked: the run upgrades the plugin once if the panel is behind (which redeploys a Codex Site) and tries again, and otherwise writes no runs doc, sets `meta/main.redeployNeeded` and tells you to upgrade the plugin, which redeploys the Site with its data kept (any other refusal stops that one run without this note); the panel shows a warning while it is set. The one-at-a-time `run-platforms` pass takes and releases the same lock.
- Recruiter outreach from LinkedIn hiring posts, groundwork: `scripts/jobhunt_outreach.py plan` builds rotating LinkedIn post searches (role, hiring phrase and location, past week, newest first) and `pick` decides per recruiter what to draft: a connection request with a note, a message when already connected, or an email only when the post or the recruiter's own profile gives the address. One record per person, so nobody is contacted twice; people you already wrote to are skipped; caps per run and per day (the message after an accepted request counts too), with LinkedIn caps shared with referral messages. A request is read as declined only from a check made after it went (`connectionCheckedAt`), so one saved as "none" from the post card still gets its follow-up once accepted. The referral planner and outreach never both write to one person: a referral connection request is never sent, even approved, to someone outreach already asked or who turned outreach down; a referral ask never writes to someone outreach already messaged or emailed, and waits while an outreach record is being drafted or waits for approval; pending requests are checked oldest check first, so none is skipped for good; a connection request drafted for someone who turns out to be a connection becomes a message draft; follow-up drafts waiting for approval count against the day's limit; and release ZIPs include the outreach script the referral planner now needs; and outreach's message after an accepted request is skipped when a referral ask already wrote to the person. Off by default (`outreachMode`).
- Recruiter outreach in the panel: a new Outreach section lists each recruiter found through a LinkedIn hiring post, waiting drafts first, with the post link, the channel (connection request, LinkedIn message, or email to the address the post or profile gave) and where the connection stands. You edit a draft, approve it (the exact text shown is saved as the only text that can be sent; an empty one, or a connection note over 200 characters, is refused), save edits, skip it, or take an approval back before it goes. The approval records the kind and the recipient too, and the `outreach_send` gate refuses a send of another kind or to anyone else, so an approved connection note is never sent as a message. A button on a draft that changed since the panel drew it (a new draft from a run, or one cancelled) does nothing and redraws the section, and a draft with a long dash or no recipient cannot be approved. Waiting drafts show on Your turn and as a count beside Outreach. Profile, Automation has the switch (off by default) and the per-run, per-day, post age and email limits.
- What's new after an update: when the plugin was updated, the upgrade tells you in a few plain lines what changed since the version your panel last had, read from the changelog by the new `scripts/jobhunt_whatsnew.py` (Claude Code and Codex). The panel's Overview shows the same list for two weeks. The new version is saved to the panel and the session notice is cleared only after every upgrade step worked, so a failed panel republish is tried again next session instead of being skipped. A new panel saves its version at setup, so the first update has something to compare with, and an upgrade from a computer with an older plugin never sets the panel's version back. A Codex Site is redeployed whenever its saved version is older, so its panel changes show.
- `outreach_send` gate: a connection request goes only when the profile shows Connect (an unread state is refused); only the draft you approved goes, to that recruiter's saved profile or to an address that appears in the post or profile text; the guard hook stops Claude approving an outreach draft itself.

### Changed
- README: a new part, "When a scheduled run meets a step that needs you", says what a run with nobody at the computer parks on Your turn (LinkedIn submits, signed-out platforms, sign-ups and sign-ins, human checks, uploads, messages, answers) instead of waiting. The LinkedIn playbook no longer waits for a sign-in: it uses your Chrome when you are signed in there, or marks LinkedIn signed out and goes on with the other platforms.
- Repo layout: everything the plugin installs (manifests, skills, agents, hooks, scripts, workflows, the dashboard and docs) now sits in `plugin/`, and both marketplaces point there. Tests, CI and the maintainer tools (`scripts/check.sh`, `validate.py`, `release.py`, `package_plugins.py`) stay at the repo root, so an install no longer carries them. The release ZIPs keep the same layout as before. An existing install moves over on its next marketplace and plugin update, with no reinstall. Installs now carry LICENSE and the third-party notices. The update check reads `plugin/.claude-plugin/plugin.json`, and a small copy at the old path keeps installs up to 0.42.1 hearing about updates. Codex users open the checkout's `plugin` folder as the project. Release ZIPs are byte-for-byte the same for the same commit, extract with normal file permissions, and now include the robots.txt helper the web crawler runs.
- Contributing: `scripts/check.sh` runs every CI check in one command; ruff lint rules (`ruff.toml`) run in CI and fixed an unused variable, a duplicated import and a test that hid another test of the same name so it never ran. `AGENTS.md` (read by coding sessions through `.claude/CLAUDE.md`) sets the workflow: plan every path first, tests first, checks, at most two review rounds. An optional pre-commit hook lints each commit, and the pull request template is fuller. The JavaScript syntax check covers every tracked script, including the field extractor (the workflow file is run by its own tests instead), and ruff is pinned so a new release can't fail CI on its own.
- README Needs now names pydantic 2.6 or newer, the Python command each app runs the guard and gates with (`python3` for Claude, `python` for Codex), that the guard does not run when that command is missing or not a working Python, when the automatic pydantic install runs, and what the gates do when pydantic is missing.
- Releases: a panel migration added since the last release is tagged `unreleased` in `jobhunt_migrate.py`, counts as the current version until then, and `scripts/release.py` writes the real version into it.

### Added
- The guard hook leaves sessions that do no job hunt work alone: personal mail is no longer refused as "has not passed the reply gate", and writes to other artifacts are no longer checked against panel rules once your panel is known from `job-hunt-config.md`. Typing rules (passwords, codes, CAPTCHAs) still apply in every session, and whenever the guard cannot tell, every rule applies.
- Panel Always allow card: next to Allow, the user can always allow uploads of every version of their base resume, updates to their job-site profiles (the existing autoFixProfiles setting) and following companies, and stop it again. Each run passes the choice to the safety gate. Sends, new accounts and terms still need a yes each time, and hard stops stay. For per-site prompts in Chrome, the extension's own "Always allow actions on this site" covers career sites.

### Fixed
- Career sites in your Chrome: the README, `setup-schedule` and `browser-fallback` now say that Claude in Chrome asks before acting on each new site, that a scheduled run parks that job on Your turn instead of answering, and how you can let later runs pass ("Always allow actions on this site" or "Automatically approve", then Try again on the waiting job).
- Referral asks send only the text you approved: the panel now saves it as `approvedBody` when you press Approve (or Approve all), and the send uses that, never the `draft` field, which can change afterwards. An ask whose approved text is missing or no longer matches its draft is not sent; it comes back with a note for you to approve again. Approve all now approves the text shown in each box, including edits you have not saved. Recruiter outreach uses the same rule, so none goes until the panel can approve it.
- Guard: Claude can no longer change `approvedBody` or `approvedAt`, so an approved reply goes out with the text you approved. Partial edits (db_str_replace) of status, approval and user-only fields, and of memory, are refused too, because the guard could not see the value they produce.
- Skills trigger the right way: "run the hunt", "do a pass", "apply on my platforms", "apply on all platforms", "apply to jobs for me" and "continue the hunt" start the multi-agent run (`run-pipeline`), not the one-at-a-time fallback or a single site's playbook; "set up my job hunt" from the Quick start now has a skill; "start job hunt" belongs to setup alone, and a returning user who says it gets the upgrade, the profile questions if the profile has no target roles, the schedule if none exists, and an offer of a run, never a second panel (setup stops if the saved panel does not open). A test keeps each phrase with one skill.
- The safety guard now screens typing done with Claude in Chrome's computer tool (type and key presses) and inside its batched actions, under either form of the tool's name. Typed text or a typing step's summary that names a password, code, card or CAPTCHA is refused there, as it already was for form filling, and a card number is now refused in every typing tool, also with its CVV or expiry after it, other separators between its groups, as a number value or typed in pieces across a batch. Clicks, page loads and searches in Chrome are not screened. A bare code typed with nothing that names it still looks like any other answer, so the hand-off rule in the skills is what stops it.
- Skill years in screening answers follow one rule: years for a skill never go above total experience; AI, ML and LLM skills come from the new panel field `aiExp` (AI, ML and LLM experience) and never go above it; a skill with no stated years is asked, never estimated. A question that names its skill before the word experience ("years of Kubernetes experience") is now read as that skill instead of total experience, and the answer preparer can name the skill a question asks about. A skill dropdown is checked against the same capped years.
- The `/job-hunt-autopilot:hunt` workflow now ends every run that wrote its runs doc with the run-checker, as the run-pipeline skill does, also when recording stops or the pre-work stops, and its result leads the final text (status, then your actions, then each fail and warn with its fix). The pre-work returns the panel slug and whether a stop was deliberate. A deliberate stop is checked as skipped (`stopped`); any other unfinished run is checked with `final: true` and `unfinished`, and the check script fails it. A run with no run id or no slug is not checked, and the text says so. The run-checker keeps `final` and `unfinished` on the run's check so a recheck still fails a run that did not finish, leaves a run marked running for the next run's recovery and catch-up, and sets a fixed `needs_attention` run back to `done` on a clean recheck. `needs_attention` counts as an ended run in the check script, and an `aborted` run gets its own fail with a fix. The panel no longer shows a run as running now once its own last check says it did not finish (a failed check on a run in progress leaves it running). The workflow releases the run lock after the check, and a run the lock or a needed redeploy stopped wrote no runs doc, so it is not checked. The scheduled prompt and run-pipeline say the same, and the panel's Runs table now labels needs attention and skipped runs instead of showing them as failed.
- A run whose own last check says it did not finish is now closed as `aborted`, also when recording had already marked it done before the report stopped (a run still marked running keeps its finish time empty, so the next run still rebuilds its totals from what it saved). The hourly catch-up no longer treats it as a live run for about 3.5 hours, and it counts a finished run whose check failed as finished. The next run's recovery keeps the reason the check recorded, and the panel's Schedule page shows a warning for the run that says plainly when it saved nothing, so you can run it again (hidden while another run is in progress). A run its own check closed no longer holds the run lock for 75 minutes, and the hourly catch-up makes it up when no newer run has started. A deliberate stop whose runs doc was not marked skipped is checked again as unfinished, so it is closed instead of staying running. A deliberate stop is checked as skipped only once its runner has marked its own run skipped, so the check never closes a run that is still running. The workflow's own text for such a run now gives the same fix, Run now, instead of a relaunch, which would reopen the closed run.
- A years answer you gave with its unit ("4 years", "3.5 yrs", "4 year(s)") is now read as the number. Before, the answer bank dropped it, so the answer gate denied a skill-years answer you had already given. A years answer it still cannot read ("4+", "2-3", "6 months") is asked again: `jobhunt_answers.py ready` returns it under `reask` and the run marks it waiting on you, instead of counting it as given and leaving its job blocked. The panel's number box shows such an answer empty, with what you wrote in its hint, so it is never saved as a number you did not give. A years figure found in your resume or LinkedIn is saved to the answer bank as the figure itself, not the form option picked for it ("4 Years" for 3.6), together with that figure, so an updated resume takes effect on the next run while your own edits to such an answer are kept (an edit the hunt cannot read is asked again instead of being replaced by the page, and never clears your own years answer for that skill). Your own years answers now always win over ones saved from your resume or LinkedIn, whatever order they are saved in. An older saved entry without that figure gives way to the page's figure when it is within a year of it (the option label saved for it, "4 Years" or "4" for 3.6), and is kept as your edit otherwise. A years answer you edit on the panel is always kept as yours, even when it matches the figure first saved. A years answer of your own the hunt cannot read ("4+") is asked again instead of being answered from your resume or LinkedIn, and a job waiting on an answer you removed is tried again. A skill's years are asked in a number box on the panel, not as form options that cannot be read as one number, and a rounding answer other than nearest, up or down is asked again too, with its three choices. An empty answer no longer counts as given, and is asked again rather than leaving its job blocked. The run check counts answers the same way. The gate still types only a bare number.
- Panel Schedule page: changing how often the hunt runs keeps the task's own time zone, minute and allowed hours, falling back to the saved active hours when a daily task has no range, instead of always writing Asia/Calcutta at any hour. Going daily from a task with allowed hours saves them as `activeHours`. It renames the task to match and saves `intervalHours` without overwriting the rest of `schedule/main`. It reads the task again just before changing it, and changes nothing, saying why, when the task cannot be read, names no time zone, its timing or the saved active hours cannot be read, or its allowed hours cross midnight. The page reads every page of scheduled tasks, never treats the catch-up check as the hunt task, reports a saved task that is gone instead of adopting another one, and reads the task as soon as the saved schedule arrives. It names the task's time zone instead of India Standard Time, and Last run now reads the task's latest run. Pause, Resume and Run now act only on the task read live, never on a saved id that could be the catch-up check.
- `docs/CODEX.md` now says 30 shared skills and 18 project agents. `scripts/validate.py` now fails when the skill or agent counts in `docs/CODEX.md` or the README are missing or stop matching the folders, when `.codex/agents` is missing or its agents differ by name from `agents/`, or when `codex-skills/` lacks a shared skill or holds one that is neither shared nor a Codex helper.
- Company invites: jobs a company invited you to (Cutshort's invites and the like) were never applied to, because lanes only searched by keyword and invites do not show in search. Each lane now reads its platform's list of pending invites first, then searches as before, and sends the invites through the same fit and answer gates as any job (`jobhunt_workflow.py invites` drops ones already applied or listed twice, matched by company and role). Invites are never declined for you. New `applyToInvites` setting, on by default.

## [0.42.1] - 2026-12-13

### Changed
- Docs: `docs/ARCHITECTURE.md` rewritten with diagrams of the parts, one run, the lanes, the stage machine and its retry loop, and the application, answer, referral and mail life cycles, plus where state lives, where a run waits on you, every gate and the guard hook. New `docs/SETTINGS.md` lists every setting and its default. The README gains an overview diagram and a quick start for friends.
- The transition rule in `gate-rules.md` now lists `to_submit` and `expired`.

## [0.42.0] - 2026-12-13

### Added
- Fewer human checks: `jobhunt_workflow.py pace` gives each site varied waits per page load, data call and submit, slows a site down after a check and rests it after two checks in an hour or too many loads; lanes stay signed in and reuse one tab.
- `scripts/jobhunt_robots.py`: the job crawler reads each host's robots.txt once per run, skips disallowed pages and honours its crawl delay.
- No stalls: a job at a human check is parked with its prepared answers and exact page, and the lane moves on. `jobhunt_workflow.py routes` first tries the same posting on another signed-in platform, the employer's own apply address (a mail you approve) or a referral.
- One list: parked checks show together on Your turn with an "I cleared it" button; the next run finishes those applications. Where the runtime has its own per-check allow tool, the safety gate's new `complete_human_check` allows one check only after you allow it there.

## [0.41.0] - 2026-12-13

### Added
- Data-first boards: Hirist, Foundit, Naukri and Wellfound lanes read jobs through the JSON the site's own pages load in the signed-in tab (`apply-job-boards/references/data-first.md`), with a fallback to pages.
- `jobhunt_workflow.py confirm`: an application counts as applied only when the platform's applied list shows it (listing id, link, or company and role); Wellfound's 5 minute undo window is waited out. Unshown ones become `blocked` with kind `unconfirmed`.
- Written answers: open-ended questions (projects, hardest problem, why this company, Cutshort questionnaires) come back as `needs: "draft"`. `answer-preparer` drafts them only from the resume, LinkedIn, profile and approved answers, `jobhunt_answers.py drafts` saves them as pending, and the panel shows each draft to edit and approve. Nothing is typed before approval.

### Fixed
- The transition gate now knows the `to_submit` and `expired` statuses and the `answer` and `unconfirmed` blocker kinds, so those writes are no longer denied.

## [0.40.0] - 2026-12-13

### Added

- Old blocked and failed rows are put away (status "put away (old)") after 7 days with no change, or as soon as the posting closes; a job waiting on your answer, or filled for you to submit, is kept 14 days. The link stays on every row.
- Each application is confirmed on the platform right after it is submitted, before the next job, and saved at once, so a run that stops halfway keeps what it did.

### Fixed

- Walk-ins and hiring drives whose date has passed, apply-by dates that have passed, and join-by dates your notice period cannot meet are skipped at discovery instead of being tried.
- Foundit external jobs whose apply link is the old monsterindia.com redirect (it only leads back to Foundit's home page) are skipped at discovery.
- A run that stopped before its report is closed on the next run with totals rebuilt from the applications its lanes saved, instead of showing as empty.

## [0.39.0] - 2026-12-13

### Added

- Your turn (was Needs attention) is one list of everything that waits on you: questions to answer with how many jobs each unblocks, reply drafts to check, LinkedIn applications to submit, logins and blocked jobs.
- New setting "LinkedIn Easy Apply: who presses Submit", default you. The hunt fills every step, saves the application on LinkedIn and lists it for you; it marks it applied once LinkedIn shows Applied, or when you press I submitted it.

### Fixed

- Board jobs whose Apply button goes to the company site, or whose form needs a resume upload, are handed to the Company site lane in the same run instead of being left blocked. Uploads use your own Chrome when it is connected. The run check flags any that were still left behind.

## [0.38.0] - 2026-12-13

### Added

- Before asking you for a missing form detail, the hunt looks in your resume and then your LinkedIn profile (read only), using only what they state. Each answer found there is saved to Answers with "from your resume" or "from your LinkedIn", so the next run reuses it; you can edit or remove it.

### Fixed

- Skill years and yes/no questions are asked once: "years in Python" and "Python programming experience" are one answer, and every job waiting on it is listed with it.
- Jobs blocked on a question now record which answers they wait on and retry by themselves on the next run once you answer. The run check flags a question block with no pending answer, and a job that has its answers but was not retried.
- Years you stated for a skill are accepted even when they are above your total work experience, and flagged in the report instead of blocking the job.
- Answers asks with a dropdown when the form offered choices, and a number box for years.

## [0.37.0] - 2026-12-13

### Fixed

- Approved replies are no longer held because the resume Drive link is private: the run attaches your resume PDF and sends the exact approved text. New drafts say the resume is attached.
- Inbox shows drafts waiting for your decision first, then approved replies waiting to send.
- Every sidebar section with waiting items shows a count, not only Needs attention.

## [0.36.0] - 2026-12-13

### Added

- Record and replay: after an application is confirmed, the path through that site's form (which field, in which order, from which source, which button) is saved as a recipe in `recipes/{key}`. The next application to the same form replays it page by page with values worked out again from today's profile and answers through the answer gate, and the normal flow takes over at the first step that does not match. A recipe never holds a value, password or code (the guard refuses one), never ticks terms or declarations, and stops before every submit. Two failures in a row turn a recipe off; you can turn any recipe off in Platforms, Saved form recipes. `scripts/jobhunt_recipes.py` (`key`, `record`, `plan`, `result`), tests on the saved Workday form.

## [0.35.0] - 2026-12-13

### Added

- Interview prep pack: every upcoming interview invite in the Inbox gets a prep page (`preps/{threadId}`) with the time and join link, the job posting and tailored resume you applied with, short company notes from the company's own site with their sources, the skills the posting and your profile share, likely questions with your own facts beside each, the pay and notice figures you gave on forms, a checklist and questions to ask. `scripts/jobhunt_prep.py` picks the invites and builds the pack from your data only; a time change makes a fresh pack. Open it from Prep pack under Upcoming interviews. Nothing is sent.

## [0.34.0] - 2026-12-13

### Added

- Offline replay tests: `scripts/jobhunt_formscan.py` reads a saved form page and lists its questions (labels, chips, dropdowns, chat questions), and `replay` runs them through the answer bank and the answer gate with no browser. Saved Naukri chatbot, Instahyre and Workday forms in `tests/fixtures/forms` now guard the question matching on every change.

## [0.33.0] - 2026-12-13

### Added

- First-run settings: Claude Code now asks for optional plugin options at install (target roles, locations, total experience, notice period, quick apply only, job sites at the same time, minutes per run, referrals). A session-start hook passes the ones you set to setup, which fills only empty profile fields with them and skips those questions. The panel Profile always wins, nothing secret is asked, and `claude plugin configure job-hunt-autopilot` changes them later.

## [0.32.0] - 2026-12-13

### Changed

- Resume uploads without asking now cover one resume version. Profile has a Resume uploads card with Allow uploads of this resume; Claude records the base resume's version every run, and if you change the resume, uploads pause and Needs attention asks you to allow the new one. The old "Allow resume uploads without asking" switch no longer allows uploads by itself. Only you can set the approval; the guard refuses Claude writing it.

### Added

- Recovery after a crash: each lane writes a heartbeat to a new `lanes` collection, and `jobhunt_workflow.py recover` frees what a stopped lane left behind. Claims of jobs that never reached submit are released, links stuck in progress go back to pending (or failed after the retry limit, or applied when the application exists), jobs submitted but not confirmed are checked before anyone retries them, and a stopped lane is started again once.

## [0.31.0] - 2026-12-13

### Added

- Run checker: after every run, a separate check reads the run log, lanes, sync, mail and schedule and records pass, warn or fail on the run. A failed check marks the run "needs attention" and the panel shows what to fix, your actions first. It also warns when screening questions are waiting for your answer, with how many jobs they hold.
- Whole-number years: when a form takes only whole years and your experience has decimals, the answer follows your `yearRounding` setting (nearest, up or down). With no rule saved, you are asked once, and skill years never borrow total experience.

### Changed

- Blocked jobs must say what blocks them, the page, and the next step and who takes it. Vague reasons are refused, a failed job needs no page link, and with quick apply only, a block on another site is recorded as skipped.
- Tests, evals and examples use sample figures and names only.

## [0.30.0] - 2026-12-13

### Added

- Referrals. Save the people who can refer you in the panel's new Referrals section. When a job comes up at one of their companies, the hunt drafts referral asks to up to `referralWaveSize` (default 10) of them for you to approve instead of applying straight away. Every `referralFollowUpHours` (default 24) with no referral, each person asked gets a gentle follow-up, at most `referralMaxFollowUps` (default 3), and the next group is asked at the same time. A LinkedIn contact who is not a connection gets a connection request with a short note first; LinkedIn sends stay under `linkedinConnectsPerDay` (15) and `linkedinMessagesPerDay` (30). Once someone refers you, every pending message stops, the referrer gets a thank-you and everyone else a short note that it's sorted. With no referral after the follow-ups, the hunt checks the posting is still open and applies directly. A posting older than `referralMaxPostingAgeDays` (default 21) is applied to at once. You can approve a whole group in one press, and nobody is contacted twice for the same job. Turn it off with `referralMode: off`.
- Referral state lives in the panel database (`referrals` and `contacts`); the tracker sheet only mirrors it in Notes. Every move goes through the new `referral` gate, and approved email asks go out only through the new `referral_send` gate: the exact approved text, to the contact's saved address, once per kind, no cc. LinkedIn, WhatsApp and other channels are drafts you send yourself, then tell the hunt with "I sent the message myself".
- Panel buttons to tell the hunt what happened: they referred me (with an optional referral link), they submitted my application, they can't refer, apply now, skip this job. A reply from your contact is shown, but only you mark a referral given or declined.
- The guard stops Claude from approving a referral draft or writing what a contact said or did.
- Existing panels pick this up on the next run with no setup: the upgrade republishes the panel and the defaults apply until you change them.

## [0.29.1] - 2026-12-13

### Fixed

- Catch-up runs: active hours that run past midnight, such as 21 to 2, are now understood. Before, every hour counted as outside them.
- Hidden-text guard: ordinary small print, such as text at 0.875rem or 11px, and boxes with a negative margin are no longer removed from a posting as hidden. Only text at 1px or less, under 0.3em or 30%, or moved far off screen counts as hidden.
- Answer bank: a saved answer is no longer reused for a question that swaps a key word, such as work authorization for India and for the US, or experience with Python and with Java. Those now come back as questions for you. Word endings are folded so "working" and "work" still match.
- Follow-ups: mail from hiring systems and job boards (Greenhouse, Lever, Workday, LinkedIn, Naukri and others) no longer counts as a person to follow up with.

## [0.29.0] - 2026-12-13

### Added

- Fit score: `scripts/jobhunt_match.py score` gives every candidate a 1 to 5 fit score from title, skills, experience, location and pay, with a confidence line (`high`, `medium`, `low`) that says how much of that the posting showed. Missing facts lower the confidence, never the score. The triager ranks by it, the panel shows it on each application, and the new profile setting `minFitScore` (off by default) skips jobs below it when the confidence is not low. Jobs the user queued are never held back by it.
- Repost detection: `jobhunt_match.py identity` reads a listing id from a job link (`greenhouse:acme:4012345`, `linkedin:3999888777` and the like for Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Keka, Workday, LinkedIn, Naukri, Foundit, Hirist and Instahyre), and `dedupe` sorts candidates into new, the same listing, a repost of an opening already applied to, or a separate opening with the same title. Separate openings go to review instead of being dropped or applied to twice. The fit gate takes `applied_listings` and a job's `listing_id`: the same listing is always denied, and a second opening with the same title goes ahead only when the user queues it. Applications store `fitScore`, `fitConfidence` and `listingId`.
- Follow-ups after silence: `scripts/jobhunt_followups.py due` finds applications with no reply or outcome from the company after `followUpDays` (new setting, default 7, 0 turns it off) and a thread from a person at that company to reply in. `gmail-handler` gets a `followup` mode that drafts a short, humanized follow-up into that thread for the user to approve in the panel Inbox; it is sent only through the existing approved-send path, so the reply gate's rules (exact approved text, original sender, no cc) still hold. One follow-up per application, recorded as `followUp` on it. Applications with only automatic mail are listed as having no one to follow up with; no address is ever guessed.
- Per-site scorecard: `scripts/jobhunt_insights.py scorecard` shows, for each job site over the last 30 days, how many applications were tried, applied, blocked and failed, the success rate, the median minutes per application (from each application's `startedAt` and `finishedAt`, or estimated from run time and marked so) and the most common block reason.
- Source funnel: `jobhunt_insights.py funnel` follows applied, replied, interview and offer by site, by where the job came from (`origin`: queue, mail lead, platform search, crawler, feed, explorer) and by fit score, from the inbox mail after each application. Groups under 5 applications are marked as few. The reporter saves both to `insights/main` after every run and adds one line to the report; the panel has a new Insights section under Monitor, with sample data in demo mode.
- Time budget per application: `jobhunt_workflow.py budget` tells a lane, before each job and between stages, whether another job fits in the run's time (using the site's usual minutes per application from the scorecard) and whether the current job has used its share. New settings `applyMinutesPerJob` (default 15) and `applyActionsPerJob` (browser actions, default 150), 0 turns either off. A job over budget is left before the submit, recorded as failed with `blockedKind: "time_budget"` and tried again next run. A job whose form was submitted, or that reached verify or record, always finishes. Tokens are not visible from inside a run, so the action count stands in for a token cap.

## [0.28.0] - 2026-12-13

### Added

- ATS playbooks: `apply-job-boards` now has playbooks for Greenhouse, Lever, Ashby, Workable, Workday, SmartRecruiters, iCIMS, BambooHR and Recruitee, plus `_choice-fields.md` for lists, typeaheads and radio menus on any form. Adapted from AIHawk (MIT) and rewritten to this plugin's rules: passwords, CAPTCHAs, consent and attestation boxes and accounts are always handed to the user.
- Closed-job check: `scripts/jobhunt_live.py check` asks one plain request per posting on Greenhouse, Lever, Ashby, Workable, Workday, BambooHR and Paylocity and says `open`, `closed` or `unclear`. The crawler and the Company site lane drop closed postings before opening them; unclear never drops a job. Signals adapted from AIHawk (MIT).
- Direct job board feeds: `scripts/jobhunt_feeds.py` reads the public job APIs of Greenhouse, Lever, Ashby, Workable, SmartRecruiters and Recruitee boards, and of the India ATSs Keka, Darwinbox and Zoho Recruit, before any web search. Boards are learned from ATS links the crawler finds and from the new profile setting `targetCompanies` (panel Profile tab, Targeting), saved in `crawl/main.boards` and read oldest first. Jobs are filtered by roles, keywords, locations, age, known links and `avoidAts`. One request at a time, and an ATS that answers 403 or 429 is left alone for the rest of the run. Endpoints adapted from career-ops (MIT). The plugin manifest lists the API hosts.
- Hidden-text guard for postings: `scripts/jobhunt_posting.py clean` strips hidden HTML (display none, zero-size or transparent text, off-screen boxes, the hidden attribute), scripts and invisible characters from a posting, and flags lines aimed at AI tools ("ignore previous instructions", "note to the AI", score steering), tampering characters and look-alike letters. The scout, the crawler and the feeds read postings through it. A flagged posting is never applied to automatically: the triager returns it under `review` and it is saved as a lead for the user to decide (the user's own queued links are still applied, with the flag reported). Patterns adapted from career-ops and ai-job-search (MIT).
- Answer bank: `scripts/jobhunt_answers.py match` answers a form's questions from what the user already said. A reworded question reuses the saved answer (matched by shared words, or through the answer's new `aliases` list), a saved answer is mapped onto the form's own option wording, and contact fields, experience, notice and pay come from the profile. Every proposal still goes through the `answer` gate, unknown questions become pending answers, and passwords, codes, ID numbers, consent and attestation boxes are always the user's. Self-identification questions are answered only when the user said to decline them. `apply-job-boards` gains `references/extract-fields.js`, which lists a live form's fields with labels, options and selectors. Matching and the field extractor adapted from JobApplyAgent (MIT); its built-in default answers were left out.
- Hunt workflow: `workflows/hunt.js` packages a run as a Claude Code dynamic workflow, `/job-hunt-autopilot:hunt`. It runs the pre-work, discovery, the lanes in the plan's waves and the post-work as background agents that start the plugin's own agents and follow `run-pipeline`, so stages, gates and rules are unchanged. The plan and lane results stay in the script, progress shows in `/workflows`, and a relaunch does not rerun lanes that finished. `run-pipeline` stays the default, including for scheduled runs; `setup-schedule` explains the `Workflow` allow rule a scheduled workflow would need. Claude package only.
- `THIRD_PARTY_NOTICES.md` lists the MIT projects parts of the plugin are adapted from.

## [0.27.0] - 2026-12-13

### Added

- Recruiter questions: new `answer-recruiter-questions` skill. Each platform lane first clears pending recruiter questions and questionnaires on existing applications (Cutshort, Naukri, and any platform that has them), answering only from the profile and saved answers through `answer-preparer` and the answer gate, submitting through the safety gate, and leaving anything else as a pending answer or a hand-off. Runs record `questionnaires: {found, answered, waitingOnYou}`. New setting `answerRecruiterQuestions`, on by default.
- Reply sorting: the inbox now tells real recruiter replies apart from automatic mail with new categories `application_confirmation` and `job_alert` and a `needsYou` flag. The panel Inbox, `gmail-handler`, `reporter` and the run report list real replies first; confirmations, rejections and alerts become one count line.
- Chrome when signed out: a platform signed out in the run's browser is rechecked in a new tab of the user's own Chrome (Claude in Chrome) when it is connected, and the lane carries on there if the user is signed in. `login_needed` is reported only when it is signed out in both. New setting `useChromeWhenSignedOut`, on by default.
- Catch-up runs: `jobhunt_workflow.py catchup` finds a scheduled run that stopped before finishing (for example at a usage limit) or a missed run, and `setup-schedule` creates an hourly "Job hunt catch-up check" task that makes it up at the next chance, never close to the next scheduled run or outside active hours. Stopped runs are marked `aborted`. `stop-job-hunt` stops both tasks. New setting `catchUpMissedRuns`, on by default.
- Answer gaps: new `record-answers` skill. Questions nothing could answer are saved once as pending answers (listed first in the panel Answers tab and in the report), and the user's answers, from the panel or chat, are reused on every later run.
- Notice period option rule: new setting `noticeOptionRule` (`longer`, `shorter`, `nearest`, `ask`) decides which dropdown option to pick when the form lacks the exact notice period. It is left unset for the user to choose; while unset the gate keeps the next longer option and flags it.

### Fixed

- The answer gate read month and week notice options as days ("1 Month" counted as 1 day). Options are now converted to days, and "or less" and "or more" options are understood.

## [0.26.0] - 2026-12-13

### Added

- Company-site hunt on every run: scheduled and manual runs now search the open web, Google Jobs and company career pages (web crawler, `explorer` with `google_jobs` and `company_sites`) and apply on the company's own careers site or ATS in a `Company site` lane, whether or not `keepExploring` is on. Same gates, link checks, dedupe against the panel and the tracker sheet, sign-up hand-offs through `account-creator`, and reporting as every other platform. New profile setting `companySiteHunt` (panel Profile tab, Automation), on by default; `quickApplyOnly` still wins and turns found jobs into leads for review.
- `apply-job-boards` gains a "Company career sites and ATS" section (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday): closed and already-applied checks, answers only from the profile, resume upload under `standingUploadApproval`, terms boxes handed to the user.
- Workflow plan takes `company_site_hunt` and returns `company_site_lane`; the `Company site` lane is added to `lanes` and `waves`.

### Changed

- `sheet-tracker` read mode also returns the Link column so the crawler skips pages already applied to.
- Scheduled prompt and `run-platforms` include the company-site hunt; `upgrade-plugin` refreshes the saved prompt.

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
