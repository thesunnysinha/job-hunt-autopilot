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
| File upload needed (resume) | Playwright MCP (`browser_file_upload`), with a file the user named |
| New tab or popup blocked | Playwright MCP, which handles tabs |
| Form or button silently does nothing | Chrome DevTools MCP: read console messages and network requests to find the error, then fix the input |
| Page content not readable or selectors unclear | Chrome DevTools MCP snapshot or Playwright snapshot |
| Site refuses one browser (403, blank page) | Another available browser, as long as the site did not show a CAPTCHA or a bot check |

## Sign-ins

Playwright and DevTools open their own browser profile, so the user is not signed in there. When a login wall appears, set the platform to `login_required` in the control panel and ask the user to sign in inside that browser window. Never type passwords or one-time codes. Sessions persist in that profile for later runs.

## Never use a fallback to

- solve or skip a CAPTCHA, bot check, or "verify you are human" step
- get around a site the user declined, a refused approval, or a legal restriction on content
- scrape private data, or act on a site in a way its terms forbid
- reach the user's saved passwords, autofill or browsing history

If the only way forward is one of those, mark the job `blocked` with the reason and hand it to the user.

## Setup note for the user

These tools need Node.js on the computer. The plugin starts them with `npx`, which downloads them on first use. If they are missing or fail to start, continue with the main browser and tell the user once.
