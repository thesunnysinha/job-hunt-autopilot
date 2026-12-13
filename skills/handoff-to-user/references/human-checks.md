# Human checks (CAPTCHAs): fewer of them, no stalls, one list

A site's "are you human" check is never solved by a script, a solving service or a workaround. What the hunt can
change is how often checks appear and how little they hold up. Four parts, in this order.

## 1. Fewer checks

- **Pace every site.** Before each page load, data call or submit, ask `jobhunt_workflow.py pace` with
  `{now, site, kind: page|data|apply, recent, checks}` and wait its `wait_seconds`. The waits vary on purpose. After a
  check the site is slowed down; after two checks within an hour, or too many loads in an hour, `rest_until` says to
  leave the site alone until then: work other lanes and come back.
- **Stay signed in.** Keep the run browser's profile and sign-ins between runs. Never clear cookies or sign out at the
  end of a lane. Reuse one tab per site in a lane instead of opening a new tab per job.
- **Read data, not pages.** Use `apply-job-boards/references/data-first.md` on boards that have it, and public ATS job
  feeds (`targetCompanies`, Greenhouse, Lever, Ashby and the like) before company career pages.
- **Respect robots.txt in the crawler.** `job-crawler` reads each host's robots.txt once per run and passes its URLs
  through `jobhunt_robots.py`; disallowed pages are skipped and `crawl_delay` is added to the pace.

## 2. No stalls

When a check appears on a job:

1. Stop on that job at once. Do not retry, reload in a loop or switch browsers to dodge it.
2. Look for another way to the same job with `jobhunt_workflow.py routes` (part 4).
3. If none, **park** it: save the answers already prepared on the application (`preparedAnswers`, ids only, never
   secrets), keep the tab open where the runtime allows it, write the application `blocked` with
   `blockedKind: "captcha"`, the exact `blockedUrl`, and `nextStep` "clear the check on the page, then press I cleared
   it". Record the check time for `pace`. Move to the next job.

## 3. One list to clear them

- **Where the runtime offers its own per-check allow tool** (a tool that shows the user an Allow card for one check,
  in the run's own browser): call it for that check. Only on the user's Allow, run the `safety` gate with
  `action: "complete_human_check"`, `own_browser: true` and `user_allowed_check: true`, and complete the check with the
  page's own controls. A decline, no answer, a text-entry check, a check in the user's Chrome or a check in the
  plugin's Playwright or DevTools browser (the allow tool does not cover them) means park it. Each
  check needs its own Allow; an earlier yes never covers a new one.
- **Everywhere else**, the parked jobs show together on the panel's Your turn list as "N human checks wait for you",
  each with its page link and an **I cleared it** button. The run report lists them once, as one batch, with links.
- **Resume.** The button writes `userAction: "retry"`. At the start of the next run `report-blocker` picks those up:
  reopen the page, reuse the saved answers and finish the application under the normal gates. A `Company site` job
  is reopened in the user's Chrome, where they cleared the check, not in the plugin's Playwright browser. If a check shows again,
  park it again; never loop.

## 4. Routes without a check

`jobhunt_workflow.py routes` with `{site, sightings, apply_email, apply_email_verified, referral_contacts,
referral_mode}` orders the other ways to the same job (same company and role):

1. the same posting on another platform the user is signed in to that showed no check today;
2. the employer's own apply address, when `link-validator` says it is theirs: a drafted mail with the resume, sent
   only after the user approves it;
3. a referral ask through `referrals` when saved contacts work there;
4. parking it (part 2).
