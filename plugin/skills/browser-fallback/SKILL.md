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
| File upload needed (resume) | Claude in Chrome `file_upload` in a tab of your own, when connected; otherwise Playwright MCP (`browser_file_upload`). Either way the file is the resume the `safety` gate allowed, downloaded from Drive with the Drive connector into the folder the session started in (`pwd` before any `cd`; not `/tmp` or `/mnt/project-files`, which Chrome cannot upload from), under 3.8 MB, and deleted after the run |
| New tab or popup blocked | Playwright MCP, which handles tabs |
| Form or button silently does nothing | Chrome DevTools MCP: read console messages and network requests to find the error, then fix the input |
| Page content not readable or selectors unclear | Chrome DevTools MCP snapshot or Playwright snapshot |
| Signed out in the run's browser, signed in in the user's Chrome | Claude in Chrome, in a new tab of its own (see below) |
| Site refuses one browser (403, blank page) | Another available browser, as long as the site did not show a CAPTCHA or a bot check |

## Signed out in the run's browser

A scheduled run often uses a browser where the user is not signed in, while their own Chrome (Claude in Chrome) is. When a platform shows a login wall in the run's browser:

1. If profile `useChromeWhenSignedOut` is not false (unset means on) and Claude in Chrome is connected (its tools load and `tabs_context_mcp` answers), open a new tab of your own there with `tabs_create_mcp` and load the same page. Never use or close a tab you did not create.
2. If the user is signed in there, carry on in that tab for this platform or lane, say so in one line ("Naukri: signed out in the run browser, switched to your Chrome"), and record `browser: "chrome"` and `browserSwitchReason: "signed_out"` on the lane result and the platform doc. Keep `loginStatus: "ok"`.
3. If Chrome is not connected, or the user is signed out there too, report `login_needed` (`loginStatus: "login_required"`) as before, and say which browsers were checked.
4. The switch changes only the browser. Every gate, the claim rule and the safety rules still apply. Never type a password or code, never solve a CAPTCHA, and never sign in for the user in either browser.

## Sign-ins

Playwright and DevTools open their own browser profile, so the user is not signed in there. When a login wall appears, set the platform to `login_required` in the control panel and ask the user to sign in inside that browser window. Never type passwords or one-time codes. Sessions persist in that profile for later runs.

## Chrome's own site prompt

Claude in Chrome asks before it acts on a site it has not been allowed on: a "New permissions required" prompt in the user's Chrome. That prompt is the user's, so never answer it and never look for a way around it. In a run with nobody at the computer the step cannot go on. For a job, report it with `report-blocker` as `blockedKind` `other`, with a `reason` such as "Chrome asks to allow careers.example.com" (name the host; leave out words like "company site" or "redirected to", which the run check reads as a missed hand-over) and a `nextStep` saying to allow that site in Chrome and then press Try again; carry on with other jobs. For a step that is not a job (a sign-in recheck or a sync check in Chrome), leave the platform as it was and name the site in the run report. The user can choose "Always allow actions on this site" on the prompt, or switch the extension to "Automatically approve", so later runs pass that site; the extension's own guide says it still asks before downloads, sensitive entries and authorizations.

## Never use a fallback to

- solve or skip a CAPTCHA, bot check, or "verify you are human" step
- get around a site the user declined, a refused approval, or a legal restriction on content
- scrape private data, or act on a site in a way its terms forbid
- reach the user's saved passwords, autofill or browsing history

If the only way forward is one of those, mark the job `blocked` with the reason and hand it to the user.

## Setup note for the user

These tools need Node.js on the computer. The plugin starts them with `npx`, which downloads them on first use. If they are missing or fail to start, continue with the main browser and tell the user once.
