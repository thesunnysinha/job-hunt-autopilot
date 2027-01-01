---
name: browser-fallback
description: Chooses a fallback browser tool when the main browser cannot do a step. Use when a job site step fails with uploads, new tabs, blocked pages, missing buttons, or when debugging why a form will not submit, and the user mentions Playwright or Chrome DevTools.
user-invocable: false
---

# Browser fallback

Default order: the user's preferred browser first. Switch only when the current browser technically cannot do the step. Say in one line which tool you moved to and why.

## When to switch, and to what

| Problem | Use |
|---|---|
| File upload needed (resume) | "Resume uploads" below |
| New tab or popup blocked | Playwright MCP, which handles tabs |
| Form or button silently does nothing | Chrome DevTools MCP: read console messages and network requests to find the error, then fix the input |
| Page content not readable or selectors unclear | Chrome DevTools MCP snapshot or Playwright snapshot |
| Signed out in the run's browser, signed in in the user's Chrome | Claude in Chrome, in a new tab of its own (see below) |
| Site refuses one browser (403, blank page) | Another available browser, as long as the site did not show a CAPTCHA or a bot check |

## Resume uploads

The file is always the resume the `safety` gate allowed, under 3.8 MB. Download it from Drive with the Drive connector (or take the tailored file) and copy the file into the session folder first: the folder the session started in (`pwd` before any `cd`). Neither upload tool below can read `/tmp` or `/mnt/project-files`. Delete the copy after the run.

In an unattended run (a scheduled one, or any run with nobody at the computer), upload through these two, never the built-in browser: its upload can stop for an approval that nobody is there to give. With someone at the computer, the preferred browser may try first.

1. Claude in Chrome `file_upload`, in a tab of your own, when Chrome is connected.
2. Otherwise Playwright MCP: open the form there, click its upload control so the file chooser is open, then `browser_file_upload` with the session folder copy. A file elsewhere fails with "outside allowed roots", and a call with no open chooser fails with "no modal state". Another browser's tab never receives that file, so fill and submit the form in that Playwright window, under the same gates, and confirm it there. Playwright is one browser shared by the whole session: in a parallel run only the Company site lane uses it, and a board lane hands the job over instead. Playwright is not signed in to the user's sites, so it serves only a form that needs no sign-in.

A refused permission or approval is not a tool limit: do not try that upload again in any tool or browser, and never change a permission setting to get past it. It is recorded by the lane that got it, board lane or not, and never handed to another lane or browser.

- Claude in Chrome's "New permissions required" prompt follows "Chrome's own site prompt" below.
- Any other refusal, such as a tool saying the upload needs the user's approval, is recorded with `report-blocker` as `status: "blocked"`, `blockedKind: "other"`, `blockedUrl` the form page, `reason: "The resume upload needs your approval, which was not given."` and `nextStep: "Press Try again when you are at the computer to approve the upload, or upload the resume on that page yourself."`

When neither tool can upload and the form offers the resume already on the account, submit with that one and record `tailor: {decision: "not_possible", why: "resume upload not allowed, sent the one on the account"}` with no `resumeFile` ("Tailoring record" in `apply-job-boards`). Otherwise park the job once with `report-blocker`: `status: "blocked"`, `blockedKind: "upload"`, `blockedUrl` the form page, `reason: "The form needs a resume file and no browser here could upload it."` and `nextStep: "Connect Claude in Chrome if it is not connected, then press Try again, or upload the resume on that page yourself."` A board lane does not write this: it hands the job to the Company site lane (`platform-runner`).

### Parked jobs

Before opening a job, skip it if it is parked: (a) an `applications` record with `blockedKind: "upload"`, or a `review` lead whose `result` starts "needs a file upload", in an unattended run where Chrome is not connected; (b) a record blocked for a refused approval (its `reason` starts "The resume upload needs your approval" or "Chrome asks to allow"), until the user presses Try again (`userAction: "retry"` not yet handled). Match by link, or by company and role. Write nothing for a skipped job, except that a queue item still gets `lastRunId` and a `result` saying why it is parked. A search or a board turning the job up again does not reopen it. Once Chrome is connected an upload job may be tried again.

## Signed out in the run's browser

A scheduled run often uses a browser where the user is not signed in, while their own Chrome (Claude in Chrome) is. When a platform shows a login wall in the run's browser:

1. If profile `useChromeWhenSignedOut` is not false (unset means on) and Claude in Chrome is connected (its tools load and `tabs_context_mcp` answers), open a new tab of your own there with `tabs_create_mcp` and load the same page. Never use or close a tab you did not create.
2. If the user is signed in there, carry on in that tab for this platform or lane, say so in one line ("Naukri: signed out in the run browser, switched to your Chrome"), and record `browser: "chrome"` and `browserSwitchReason: "signed_out"` on the lane result and the platform doc. Keep `loginStatus: "ok"`.
3. If Chrome is not connected, or the user is signed out there too, report `login_needed` (`loginStatus: "login_required"`) as before, and say which browsers were checked.
4. The switch changes only the browser. Every gate, the claim rule and the safety rules still apply. Never type a password or code, never solve a CAPTCHA, and never sign in for the user in either browser.

## Sign-ins

Playwright and DevTools open their own browser profile, so the user is not signed in there. When a login wall appears, set the platform to `login_required` in the control panel and ask the user to sign in inside that browser window. Never type passwords or one-time codes. Sessions persist in that profile for later runs.

## Chrome's own site prompt

Claude in Chrome asks before it acts on a site it has not been allowed on: a "New permissions required" prompt in the user's Chrome. That prompt is the user's, so never answer it and never look for a way around it, which includes moving an upload to another browser. In a run with nobody at the computer the step cannot go on. For a job, report it with `report-blocker` as `blockedKind` `other`, with a `reason` such as "Chrome asks to allow careers.example.com" (name the host; leave out words like "company site" or "redirected to", which the run check reads as a missed hand-over) and a `nextStep` saying to allow that site in Chrome and then press Try again; carry on with other jobs. For a step that is not a job (a sign-in recheck or a sync check in Chrome), leave the platform as it was and name the site in the run report. The user can choose "Always allow actions on this site" on the prompt, or switch the extension to "Automatically approve", so later runs pass that site; the extension's own guide says it still asks before downloads, sensitive entries and authorizations.

## Never use a fallback to

- solve or skip a CAPTCHA, bot check, or "verify you are human" step
- get around a site the user declined, a refused approval, or a legal restriction on content
- scrape private data, or act on a site in a way its terms forbid
- reach the user's saved passwords, autofill or browsing history

If the only way forward is one of those, mark the job `blocked` with the reason and hand it to the user.

## Setup note for the user

These tools need Node.js on the computer. The plugin starts them with `npx`, which downloads them on first use. If they are missing or fail to start, continue with the main browser and tell the user once.

## Close the tabs you opened

Chrome keeps a session's tab group until its last tab is closed, so a run that leaves tabs behind adds one more group to the user's window every time.

- Close each Chrome tab you created with `tabs_close_mcp` as soon as you are done with it.
- Before you finish, list what is left with `tabs_context_mcp` (without `createIfEmpty`, which would open a new group) and close the ones this run opened.
- Keep a tab only when it waits on the user, such as a human check or a form filled for them to submit, and say which tab and why.
- Never close a tab you did not create.
