# Data-first search and apply on job boards

A job board's own pages load their job lists from JSON calls the page makes in the user's signed-in tab. Reading that
data is faster than opening every job page (one Hirist lane read 29 jobs in about 14 minutes this way, against 8 in
the same time by page), it loads far fewer pages, and sites show fewer CAPTCHAs and blocks when a lane is not loading
page after page. Use it on every board that has a working entry below, and fall back to the page flow in `SKILL.md`
whenever a call fails.

## Rules

- Only the same site, in the tab where the user is already signed in, with `fetch` from that page (`javascript_tool`).
  The browser sends the user's own session; never copy cookies, tokens or headers out of the page, never add headers
  the page does not send, and never call another site from it.
- Only calls the site's own pages make. Find them by opening the search page once and reading the network requests
  (`read_network_requests`), or use an entry below. Never guess an endpoint or change an id to reach data the page
  would not show the user.
- Reading is always fine. Applying through the site's own apply call is allowed only where this file lists it as tested;
  everywhere else, read with data and apply with the page's own button.
- One call at a time per site, with the wait from `jobhunt_workflow.py pace` (`kind: "data"`) between calls.
- Every job read this way goes through the `fit` gate (with `today` and `apply_url`) before anything else, as in the page flow.
- Confirm every application in the site's own history before it counts (see Proof below). A JSON success is not proof.
- If a call answers with a sign-in page, a CAPTCHA page or an error twice, stop using data on that site for this run,
  record it in `hunt-memory`, and go back to the page flow.

## Hirist (tested 2026-12-13)

- Search and job detail: the `gladiator.hirist.com` JSON the job pages call (`job/search`, `job/detail`) works from the
  signed-in tab. `job/detail` reports `applied=1` once the user has applied.
- No reCAPTCHA was seen on the data route, while job pages can show one: prefer data here.
- Apply with the job page's own Apply button unless a run records the apply call as tested here.

## Foundit (tested 2026-12-13)

- Search: the `/middleware/jobsearch` JSON the search page calls. A job whose `redirectUrl` is empty is the site's own
  Quick Apply; one with a `redirectUrl` leads to another site and goes to the company-site lane (`handover`).
- Apply: open the job and press its Quick Apply button (by coordinate if the snapshot does not list it).
- Never open or apply to jobs that point to `monsterindia.com` or `/event/triumph`: they are dead links that Foundit
  still marks Applied. The `fit` gate drops them.

## Naukri (tested 2026-12-13)

- Scan: an iframe on the signed-in Naukri tab can load several job pages at once to read their apply type and
  questions, instead of opening each in turn.
- Apply: the page's own Apply button, then read the URL (`multiApplyResp`, 200, 406, 202) as `SKILL.md` says.
- "Web job" listings can return `multiApplyResp` 200 without applying. Always confirm in the application history.

## Wellfound (tested 2026-12-09 and 2026-12-13)

- Read `/jobs/applications` first: it can hold applications the panel lacks. Add those to the panel as `applied`, with no `runId` and `tailor: {decision: "not_possible", why: "applied outside this run; the resume sent is not known"}`,
  with `origin: "platform"` and skip those jobs.
- Role search can list closed jobs: skip a job whose page says it no longer takes applications.
- An apply sits in a 5 minute undo window. Confirm it on `/jobs/applications` after the window, not before.

## Instahyre and Cutshort

- Instahyre: keyword search returned 404; read and apply from `/candidate/opportunities/?matching=true` and reload
  after each apply.
- Cutshort: questionnaires arrive within a minute of applying and are part of the apply. Answers cannot be changed,
  so run the gates before submitting. Written questions get drafts for the user's approval (`answer-preparer`).
- Cutshort invites: jobs companies invited the user to sit on their own page and never show in keyword search. Read
  them first on every run, as "Company invites" in `run-platforms` says.

## Proof

After a lane's applies, read the site's applied list once (Naukri application history, Foundit applied jobs,
Hirist `job/detail` `applied`, Wellfound `/jobs/applications`, Instahyre and Cutshort applications) and pass it to
`jobhunt_workflow.py confirm` with the applications claimed this run. It returns which are confirmed and which are
not; write each unconfirmed update as returned (`blocked`, with its `blockedKind`, `reason` and `nextStep`) so the next
run checks again. Record a new working call or a changed one in `hunt-memory` and in this file's site entry.
