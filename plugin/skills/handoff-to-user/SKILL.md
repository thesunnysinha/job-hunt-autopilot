---
name: handoff-to-user
description: Hands a step to the user when a site needs sign-up, sign-in, a password, a verification code or a CAPTCHA, and relays the code from Gmail onto the panel. Use whenever an apply flow is blocked by an account or verification step.
---

# Hand-offs

Claude never types passwords or verification codes and never solves CAPTCHAs. When a step needs them, stop on that job, make it easy for the user, and move on. Human checks (CAPTCHAs) follow `references/human-checks.md`: fewer of them through pacing and data, no waiting on one, another route to the same job when there is one, and one list for the user to clear them together.

1. Write `handoffs/{id}` in the panel: `kind` (`signup`, `login`, `otp`, `captcha`, `password`, `other`), `company`, `role`, `url` (the exact page, https), `note` (one plain sentence on what the user must do), `status: "open"`, `createdAt`. Dedupe by url.
2. Set the matching `applications` doc to `blocked` with the same reason, a `blockedKind` (the hand-off's kind) and `nextStep` (what the user must do), in one write, so the job is not retried until the user clears the hand-off. The guard refuses a `blocked` or `failed` write that lacks any of the three.
3. For a verification code, call the `gmail-handler` agent in `code` mode; it does this: when the user says they started the sign-up, or a hand-off of kind `otp` is open, search Gmail for the newest message from that company within the last 15 minutes with `search_threads` (`newer_than:1d` plus the company or site name), read it with `get_thread`, and extract the code or link. Put the code in the hand-off's `code` field so it shows on the panel. Do not type it into the site. Safety actions `type_otp` and `type_password` are always denied.
4. For a missing company-site account the `account-creator` agent (skill `create-account`) prepares the sign-up and writes these hand-offs. Account creation also needs the user's explicit approval (`create_account`). Opening the sign-up page and stopping is always allowed.
5. When the user presses "I did it", the panel sets `status: "done"` and clears `code`. On the next run, resume that job. Delete any `code` older than 30 minutes.
6. Never read mail for any purpose other than the code or link for the hand-off in front of you.
