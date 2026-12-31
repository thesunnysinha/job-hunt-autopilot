# How Job Hunt Autopilot works

This page explains the whole system: the parts, the order a run goes in, where each piece of state lives, every
place that waits on you, and the rules nothing gets past. The diagrams render on GitHub (Mermaid). The files named
here are the source of truth; if this page and a file disagree, the file wins and this page needs a fix.

- [The parts](#the-parts)
- [One run, start to finish](#one-run-start-to-finish)
- [Lanes: platforms in parallel](#lanes-platforms-in-parallel)
- [One job: the stage machine and its retry loop](#one-job-the-stage-machine-and-its-retry-loop)
- [Life cycles](#life-cycles): applications, answers, referrals, mail drafts
- [Where state lives](#where-state-lives)
- [Where it waits on you](#where-it-waits-on-you)
- [Gates and the guard hook](#gates-and-the-guard-hook)
- [Human checks (CAPTCHAs)](#human-checks-captchas)
- [Code layout](#code-layout)

Settings and their defaults are in [SETTINGS.md](SETTINGS.md).

## The parts

```mermaid
flowchart LR
    U([You]) -->|chat, schedule| O
    U <-->|approve, answer, edit| P

    subgraph Claude["Claude session"]
        O[run-pipeline<br/>orchestrator]
        S[skills<br/>30 playbooks]
        A[agents<br/>18 specialists]
        G[gates<br/>14 typed checks]
        H[guard hook<br/>before every MCP call]
        O --- S
        O --> A
        A --> G
    end

    subgraph Data["Your private data"]
        P[(Control Panel<br/>artifact database)]
        SH[[Google Sheet<br/>mirror]]
        DR[[Google Drive<br/>tailored files]]
    end

    subgraph Outside["Outside"]
        B[Job sites<br/>in the run browser]
        CH[Your Chrome<br/>when connected]
        GM[Gmail]
        WEB[Open web<br/>ATS feeds, Google Jobs]
    end

    A <-->|read, write| P
    A -->|rows| SH
    A -->|files| DR
    A <-->|apply| B
    A <-->|uploads, signed-in sites| CH
    A <-->|only gmail-handler| GM
    A -->|read only| WEB
    H -. checks .-> A
```

- **Skills** (`skills/`, 30) say what to do. `run-pipeline` is the orchestrator; `apply-linkedin` and
  `apply-job-boards` are the apply playbooks, with per-site notes in `skills/apply-job-boards/references/platforms/`
  and the data-first routes in `references/data-first.md`.
- **Agents** (`agents/`, 18) each do one job: `job-scout`, `fit-triager`, `answer-preparer`, `resume-tailor`,
  `cover-letter-writer`, `drive-organizer`, `applicator`, `verifier`, `reporter`, `sheet-tracker`, `platform-runner`,
  `platform-syncer`, `gmail-handler`, `link-validator`, `account-creator`, `job-crawler`, `explorer`, `run-checker`.
- **Gates** (`scripts/jobhunt/gates/`, 14) are typed Python checks that decide before Claude acts.
- **The guard hook** (`hooks/hooks.json` runs `scripts/guard.py` before every MCP tool call) refuses the clear
  cases even if a skill is skipped.
- **The Control Panel** is one private artifact page with its own database. It is the source of truth. The page id
  is kept in `job-hunt-config.md` in your connected folder (your data, git-ignored).
- **The Google Sheet** only mirrors applications (`sheet-tracker`). **Drive** holds tailored resumes and cover
  letters under Job Hunt / Company / Role (`drive-organizer`).
- **Gmail** is touched only by `gmail-handler`.

## One run, start to finish

A run starts from chat ("run the hunt"), from the schedule (`setup-schedule`), or from the hourly catch-up that
makes up a missed run. `skills/run-pipeline/SKILL.md` is the exact order; this is its shape.

```mermaid
flowchart TD
    T([Trigger: you, schedule or catch-up]) --> PRE

    subgraph PRE["1. Before any lane, once"]
        direction TB
        P1[Upgrade the panel if the plugin is newer<br/>stop if the schedule period ended]
        P2[recover: close stopped runs with their totals<br/>free claims and crashed lanes]
        P3[Resume version and resumeFacts<br/>expire: put away old rows]
        P4[Read hunt memory, open the runs doc]
        P1 --> P2 --> P3 --> P4
    end

    PRE --> PAR

    subgraph PAR["2. Side by side, before lanes"]
        direction LR
        SY[platform-syncer<br/>profiles in sync, LinkedIn facts]
        GH[gmail-handler<br/>inbox, follow-ups, send approved]
    end

    PAR --> MID

    subgraph MID["3. Shared work"]
        direction TB
        M1[Mail leads: link-validator, then fit]
        M2[Referrals plan: asks, follow-ups, waves,<br/>apply with a referral or directly]
        M3[Interview prep packs]
        M4[report-blocker: your replies first<br/>answers ready: retry jobs you unblocked]
        M1 --> M2 --> M3 --> M4
    end

    MID --> PLAN[plan: lanes and waves<br/>parallelPlatforms, time budget, explore share]
    PLAN --> LANES

    subgraph LANES["4. Lanes, see the next diagram"]
        L1[LinkedIn lane]
        L2[Board lanes<br/>Naukri, Foundit, Hirist, Instahyre and others]
        L3[Company site lane]
        EX[job-crawler and explorer<br/>read only]
    end

    LANES --> HO[handover: board jobs that redirect<br/>or need an upload go to the Company site lane]
    HO --> POST

    subgraph POST["5. After every lane, once"]
        direction TB
        Q1[drive-organizer: one pass]
        Q2[sheet-tracker: all rows]
        Q3[reporter: runs doc, insights, report]
        Q4[hunt memory: lessons through the memory gate]
        Q1 --> Q2 --> Q3 --> Q4
    end

    POST --> CK[run-checker: independent check of the run]
    CK --> R([Report: check result first,<br/>then replies, questions, results])
```

## Lanes: platforms in parallel

Each enabled platform gets its own `platform-runner`, in its own browser tab, up to `parallelPlatforms` (default 3)
at once. A lane never touches Gmail, memory or the run log; the orchestrator does that once.

```mermaid
flowchart TD
    START([Lane starts]) --> QF[Your queued links first<br/>Company site lane: link check, then the company's own site]
    QF --> RQ[Recruiter questionnaires on existing applications]
    RQ --> INV[Jobs companies invited you to<br/>Cutshort invites and the like]
    INV --> TRI
    INV --> DISC{Data route for this site?<br/>data-first.md}
    DISC -->|yes| DATA[Read jobs from the site's own JSON<br/>in the signed-in tab]
    DISC -->|no| PAGES[Search pages]
    DATA --> TRI
    PAGES --> TRI[fit-triager: fit gate,<br/>dates, dead links, duplicates, reposts]
    TRI --> CLAIM[claim the job<br/>no second lane can take it]
    CLAIM -. contacts at the company .-> REF[return a referral record and asks<br/>written after all lanes, you approve each message]
    CLAIM --> STAGES[prepare, tailor, apply, verify, record]
    STAGES --> NEXT{more jobs and<br/>time budget left?}
    NEXT -->|yes| CLAIM
    NEXT -->|no| CONF[confirm: read the site's applied list<br/>unshown ones stay blocked as unconfirmed]
    CONF --> RET([Return counts, hand-overs, lessons])

    STAGES -. human check .-> PARK[routes, else park the job<br/>and move on]
    STAGES -. company site redirect or upload .-> HAND[handover list]
    STAGES -. missing answer .-> GAP[gaps: one pending answer per fact<br/>the job waits on it]
```

Before every page load, data call and submit, the lane waits what `jobhunt_workflow.py pace` returns: varied waits,
slower after a human check, and a rest after repeated checks.

## One job: the stage machine and its retry loop

Each job is a Ticket (`scripts/jobhunt/workflow.py`). `advance` lets it leave a stage only with that stage's
evidence, and counts attempts. Progress resets the count; using up `maxRetries` (default 3) drops the job.

```mermaid
stateDiagram-v2
    [*] --> discover
    discover --> triage: job facts
    triage --> prepare: fit allow
    prepare --> tailor: every answer passed the answer gate
    tailor --> apply: tailor gate allow, or not needed
    apply --> verify: safety allow and submitted
    verify --> record: confirmation seen
    record --> done: panel and sheet written
    done --> [*]

    triage --> dropped: fit deny, never retried
    apply --> dropped: safety deny or human check, never retried
    prepare --> prepare: refused, retry with the reasons
    tailor --> tailor: refused, retry with the reasons
    apply --> apply: refused, retry once the verifier says not applied
    verify --> verify: refused, retry
    prepare --> dropped: retries used up
    tailor --> dropped: retries used up
    apply --> dropped: retries used up
    record --> done: retries used up, applied but logging failed
    dropped --> [*]
```

- A gate deny that is policy (safety, fit, a human check, a password wall) is never retried.
- Before retrying apply, the `verifier` checks the job is not already applied, so nothing is submitted twice.
- `budget` caps one application at 15 minutes and 150 browser actions by default; it never stops a job after submit.

## Life cycles

### Applications

Status changes go through the `transition` gate (`scripts/jobhunt/gates/transition.py`).

```mermaid
stateDiagram-v2
    [*] --> new
    new --> applied
    new --> blocked
    new --> failed
    new --> skipped
    new --> to_submit: LinkedIn filled and saved for you
    blocked --> applied
    blocked --> resolved
    blocked --> failed
    blocked --> to_submit
    blocked --> expired: no change for 7 days
    failed --> applied
    failed --> resolved
    failed --> expired
    skipped --> applied
    resolved --> applied
    to_submit --> applied: you press I submitted it
    to_submit --> expired: after 14 days
    expired --> applied
    expired --> blocked
    applied --> [*]
```

A blocked job carries `blockedKind` (`captcha`, `login`, `signup`, `password`, `otp`, `upload`, `form`, `external`,
`answer`, `unconfirmed`, `time_budget`, `other`), the exact page, a screenshot and the next step. A job waiting on your answer
carries `waitingOn` and is retried as soon as every answer is in (`jobhunt_answers.py ready`).

### Screening answers

```mermaid
flowchart LR
    Q[Form question] --> M{match}
    M -->|profile or saved answer| GATE[answer gate] --> TYPE[typed]
    M -->|resume, then LinkedIn| FOUND[saved with foundIn] --> GATE
    M -->|written question| DRAFT[draft from resume,<br/>LinkedIn and profile] --> PEND
    M -->|nothing backs it| PEND[pending answer<br/>one per fact, jobs wait on it]
    PEND -->|you answer or approve<br/>on the panel| SAVED[saved answer]
    SAVED -->|next run: ready| GATE
```

Nothing is guessed: a value is typed only when the profile, a saved answer, your resume or your LinkedIn states it,
or you approved the draft.

### Referrals

One record per job (`referrals/{jobId}`) and one per person asked (`referral_asks/{jobId}--{contactId}`), planned by
`scripts/jobhunt_referrals.py`. The job:

```mermaid
stateDiagram-v2
    direction LR
    [*] --> wanted
    wanted --> asking: first ask sent
    asking --> given: someone referred you
    given --> done: applied via the referral
    asking --> done: no referral after the follow-ups, posting open, applied directly
    wanted --> closed: posting closed
    asking --> closed: posting closed
    wanted --> skipped: you dropped it
    asking --> skipped: you dropped it
    done --> [*]
```

Each person asked:

```mermaid
stateDiagram-v2
    direction LR
    [*] --> queued
    queued --> asked: ask sent, connection request first if needed
    asked --> asked: gentle follow-up every 24 hours, at most 3
    asked --> replied
    asked --> declined
    replied --> given
    given --> thanked: thank-you
    asked --> closed: someone else referred you, short note
    replied --> closed: someone else referred you, short note
```

Every 24 hours with no referral, the next wave (default 10 people) is asked at the same time as the follow-ups.
Every message is a draft you approve first.

### Mail drafts

`gmail-handler` saves each job email to `inbox/{threadId}` with a drafted reply (`proposed`). You approve, edit or
reject it on the panel; only approved drafts are sent, on the next run, through the `reply` gate and the guard hook,
which compares the exact text and attachment.

## Where state lives

| What | Where | Written by |
|---|---|---|
| Platforms, login state, sync matrix | `platforms/{id}` | setup, lanes, `platform-syncer`; you enable and edit |
| Applications and blockers | `applications/{id}`, screenshots in `shots/{applicationId}` | lanes, `reporter`; you reply with `userAction` |
| Your links to apply to | `queue/{id}` | you only |
| Leads from mail, crawler, explorer | `leads/{id}`, `crawl/main` | `gmail-handler`, `job-crawler`, `explorer` |
| Screening answers and drafts | `answers/{id}` | runs write pending ones; you answer and approve |
| Profile, settings, resume and LinkedIn facts | `profile/main` | `setup-job-profile` and you; runs add `resumeFacts`, `linkedinFacts` |
| Mail and reply drafts | `inbox/{threadId}` | `gmail-handler`; you approve |
| Sign-up and code hand-offs | `handoffs/{id}`, `accounts/{domain}` | `handoff-to-user`, `account-creator`; never passwords |
| Referral contacts, jobs, asks | `contacts/{id}` (you only), `referrals/{jobId}`, `referral_asks/{id}` | `referrals` skill |
| Interview prep packs | `preps/{threadId}` | `interview-prep` |
| Form recipes (labels, never values) | `recipes/{key}` | lanes; you turn them off |
| Runs, lanes, claims | `runs/{id}`, `lanes/{runId}_{laneId}`, `claims/{runId}_...` | orchestrator, lanes, `recover` |
| Scorecard per site | `insights/main` | `reporter` |
| Lessons learned | `memory/main` | `hunt-memory`, through the memory gate |
| Schedule and plugin version | `schedule/main`, `meta/main` | `setup-schedule`, `upgrade-plugin` |
| Readable copy of applications | Google Sheet | `sheet-tracker` (mirror only) |
| Tailored resumes and cover letters | Google Drive, Job Hunt / Company / Role | `drive-organizer` |

The full field list is in `skills/setup-dashboard/SKILL.md`. Fields only you write (`userAction`, `userNote`,
`uploadApproval`, the queue, contacts, draft approvals) are refused to Claude by the guard hook.

## Where it waits on you

Everything below shows on the panel's **Your turn** list, with counts on the sidebar badges.

| Waits on you | Why | What you do | What happens next |
|---|---|---|---|
| Questions to answer | not in your profile, resume or LinkedIn | answer once on Answers | every job waiting on it retries next run |
| Written-answer drafts | open-ended questions are answered in your words | edit and approve | used from then on |
| Reply drafts | mail goes out in your name | approve, edit or reject in Inbox | approved ones are sent next run |
| Referral messages | they go out in your name | approve one or a whole wave | sent by email or LinkedIn within daily caps |
| LinkedIn to submit | by default you press Submit (`linkedinSubmit: you`) | submit on LinkedIn, press I submitted it | marked applied |
| Human checks | never solved on its own | clear each page, press I cleared it | the next run finishes the application |
| Sign-ups, sign-ins, codes | passwords and codes are yours | do the step from the hand-off link | the job continues next run |
| Resume uploads | uploads need your yes per resume version | press Allow uploads of this resume | uploads go ahead until the resume changes |
| Platforms signed out | signing in is yours | sign in, press Mark logged in | the lane runs again |
| Blocked jobs | anything else | reply retry, info, done or skip | handled first on the next run |

## Gates and the guard hook

| Gate | Decides |
|---|---|
| `fit` | experience, location, pay, deal-breakers, avoided ATS, already applied, reposts, passed dates, dead links |
| `answer` | a value may be typed only if the profile or a saved answer backs it |
| `safety` | submit, accounts, messages, terms, uploads; always denies passwords, codes, CAPTCHA solving, bot-check bypass and payment |
| `transition` | legal status changes and actionable blocker records |
| `tailor`, `lint`, `drivepath` | tailored files add nothing new, read like a person and land in the right folder |
| `reply`, `referral_send`, `outreach_send` | only the exact approved text goes to the saved address, once; an outreach email only to an address the post or the recruiter's profile shows |
| `referral` | legal referral job moves |
| `link` | a redirect is the company, a known ATS or a verified recruiter, not a scam |
| `account` | which sign-up form may be opened and pre-filled, after your yes; never a password or code |
| `memory` | lessons hold no personal data or secrets |
| `sync` | a platform sync report claims only what was seen and names what you must do |

Gates fail closed: invalid input is a deny. They run when skills follow `job-gates`; they are not a sandbox. The
guard hook is the backstop: before every MCP call it refuses typing into password or code fields, typing a CAPTCHA
answer, mail that did not pass the `reply`, `referral_send` or `outreach_send` gate in the last 15 minutes, Claude writing fields
only you write, and secrets in memory or account records. The send window is keyed by the message text, not the
recipient: the gate checks the address, and the skill sends to the address the gate allowed.

The typing rules apply in every session. The mail rules apply only in sessions that do job hunt work, and the panel
rules apply to writes on your panel and, in those sessions, to every artifact write (`scripts/guardscope.py`). A
session does job hunt work for good once it uses a plugin skill, agent, workflow or slash command, runs or opens the
plugin's scripts or `job-hunt-config.md`, writes your panel, reads the panel's drafts (inbox, referrals, referral asks,
outreach), or its transcript shows such work. Talking about the plugin is not work: a prompt's words, a chat message
or another panel read never mark a session, so a reply you approve in another conversation goes out. Inside hunt work
every doubt counts as job hunt. The panel is known only from `job-hunt-config.md`. When the guard cannot tell (no
session id, state it cannot read or write, a write that names no artifact, a transcript it cannot read), every rule
applies, and while no panel is known the panel rules cover every artifact write. The Codex guard applies every rule.

## Human checks (CAPTCHAs)

Never solved by a script or a service. `skills/handoff-to-user/references/human-checks.md` sets four parts:

1. **Fewer:** paced, varied waits per site (`pace`), staying signed in, data routes instead of page loads, and the
   crawler following each site's robots.txt (`jobhunt_robots.py`).
2. **No stalls:** a job at a check is parked with its prepared answers and exact page; the lane moves on.
3. **One list:** parked checks wait together on Your turn with an I cleared it button. Where the runtime has its own
   per-check allow tool, one check may be completed only after you allow that one check there.
4. **Other routes first:** the same job on another signed-in platform, the employer's own apply address (a mail you
   approve) or a referral (`routes`).

## Code layout

```
scripts/
  jobhunt_gates.py, jobhunt_workflow.py      stable entry points (thin wrappers over jobhunt/cli.py)
  jobhunt_answers.py                         answer bank: match, gaps, ready, drafts
  jobhunt_referrals.py, jobhunt_followups.py referral waves, follow-ups
  jobhunt_runcheck.py, jobhunt_insights.py   run check, per-site scorecard
  jobhunt_crawl.py, jobhunt_feeds.py         crawler queries, ATS job feeds
  jobhunt_robots.py, jobhunt_live.py         robots.txt, open or closed postings
  jobhunt_posting.py                         hidden-text guard for job descriptions
  jobhunt_recipes.py, jobhunt_formscan.py    form record and replay
  jobhunt_prep.py, jobhunt_match.py          interview prep; fit score and reposts
  jobhunt_migrate.py, jobhunt_userconfig.py  panel upgrades, install-time settings
  guard.py, guardlib.py                      the guard hook
  jobhunt/
    common.py     Strict, Decision, deny
    models.py     Profile, Job
    gates/        one module per gate, registered in gates/__init__.py
    workflow.py   Ticket, advance, plan, budget, recover, handover, expire, confirm, routes
    lock.py       the run lock: one run at a time
    pace.py       per-site pacing
    dates.py      passed and too-soon dates in postings
    cli.py        JSON in and out; exit codes 0 ok, 3 deny, 2 bad input
```

Add a gate: create `gates/<name>.py` with an input model and a function returning `Decision`, register it in
`gates/__init__.py`, add tests, and add the rule to `skills/job-gates/references/gate-rules.md`. Changing a panel
field means changing the page, `setup-dashboard`, the skills that write it and the table above together, plus a
migration in `scripts/jobhunt_migrate.py`.

The bundled MCP servers (`.mcp.json`) start Playwright and Chrome DevTools at pinned versions in their own browser
profile, used by `browser-fallback` for uploads, new tabs and failing forms. Codex support lives in `codex-skills/`,
`codex-hooks/` and `codex-site/` (see [CODEX.md](CODEX.md)).
