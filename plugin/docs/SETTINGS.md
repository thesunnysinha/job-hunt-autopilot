# Settings and defaults

Every setting lives in `profile/main` on your Control Panel and is changed on the panel's Settings page (facts about you are on the Profile page). An unset
setting uses the default below. The full field list is in `skills/setup-dashboard/SKILL.md`.

## What the hunt does

| Setting | Default | What it does |
|---|---|---|
| `quickApplyOnly` | false | Apply only with a platform's own quick, easy or one-click apply; company-site jobs are saved for you |
| `companySiteHunt` | true | Every run also searches the web, Google Jobs and company career pages and applies on company sites |
| `answerRecruiterQuestions` | true | Each run answers pending recruiter questions on existing applications from your profile |
| `applyToInvites` | true | Each run reads the jobs companies invited you to (Cutshort's invites and the like) first; they still pass the fit and answer checks |
| `linkedinSubmit` | `you` | LinkedIn Easy Apply is filled and saved for you to press Submit; `claude` submits it |
| `useChromeWhenSignedOut` | true | A platform signed out in the run browser is retried in your Chrome when it is connected |
| `keepExploring` | false | Look beyond your saved platforms (Google Jobs, new platforms, company sites, web search) |
| `explorePercent` | 30 | Share of the run's time given to exploring |
| `crawlQueriesPerRun` | 12 | Search combinations the web crawler tries per run |
| `targetCompanies` | none | Career pages whose public job feeds are read every run |
| `minFitScore` | off | Skip jobs whose 1 to 5 fit score is lower, when the posting shows enough to judge |
| `alwaysAllow` | `{}` | Kinds the user pressed Always allow for on the panel: `upload_file` (uploads of every version of the base resume) and `follow_company`. Written only by the panel buttons. Sends, accounts and terms still ask each time |
| `autoFixProfiles` | false | The platform syncer updates out-of-date headline, summary, skills and preferences itself |

## Time and pace

| Setting | Default | What it does |
|---|---|---|
| `parallelPlatforms` | 3 (1 to 6) | Platforms run at the same time; 1 means one after another |
| `runBudgetMinutes` | 0 (no limit) | Minutes one run may spend applying |
| `applyMinutesPerJob` | 15 (0 = off) | Minutes one application may take before it is left before submit and retried next run |
| `applyActionsPerJob` | 150 (0 = off) | Browser actions one application may take |
| `maxRetries` | 3 (1 to 10) | Retries per stage of one job |
| `catchUpMissedRuns` | true | An hourly check makes up a scheduled run that stopped or was missed |

Site pacing (varied waits per page load, data call and submit, and rests after repeated human checks) is built in
(`scripts/jobhunt/pace.py`) and has no setting.

## Answers and resume

| Setting | Default | What it does |
|---|---|---|
| `yearRounding` | `exact` (ask once) | How a whole-number years field is filled when your experience has decimals: `nearest`, `up`, `down` |
| `noticeOptionRule` | `unset` (next longer, flagged) | Which notice option to pick when a form lacks your exact notice period |
| `tailorResume` | from setup | Tailor the resume `always`, only when `needed`, or `never`; unset tailors nothing. With `needed` or `always`, every applied job records what was done and the run check fails one that does not |
| `resumeFormat` | from setup | `pdf` or `docx` for tailored resumes |
| `resumeMaxPages` | from setup | Page limit for a tailored resume |
| `uploadApproval` | none | Set only by your Allow uploads button: uploads without asking for that one resume version |

## Mail and referrals

| Setting | Default | What it does |
|---|---|---|
| `followUpDays` | 7 (0 = off) | Days with no reply before a follow-up is drafted for your approval |
| `referralMode` | `contacts` | Ask saved contacts for a referral first; `off` applies directly |
| `referralWaveSize` | 10 | People asked at once for one job; the next group is asked with each round of follow-ups |
| `referralFollowUpHours` | 24 (at least 8) | Hours between follow-ups |
| `referralMaxFollowUps` | 3 (0 to 5) | Follow-ups per person before applying directly |
| `referralMaxPostingAgeDays` | 21 | A posting older than this is applied to at once |
| `linkedinConnectsPerDay` | 15 | LinkedIn connection requests per day |
| `linkedinMessagesPerDay` | 30 | LinkedIn messages per day |

## Storage

| Setting | Default | What it does |
|---|---|---|
| `trackerEnabled`, `trackerMode` | from setup | The Google Sheet mirror: `sheets` updates rows live (needs the Google Sheets connector), `snapshot` saves a dated copy |
| `driveRootId`, `trackerSheetId`, `baseResumeFileId` | from setup | Where tailored files, the tracker and your base resume are |

Claude Code also asks a few optional settings at install (roles, locations, experience, notice period, quick apply
only, sites at once, minutes per run, referrals). Setup uses them so it asks less; the panel always wins.
