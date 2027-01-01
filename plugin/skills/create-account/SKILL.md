---
name: create-account
description: Helps create an account on a company careers site or ATS so an application can continue, with approval, gates and hand-offs for passwords, codes and CAPTCHAs. Use when the user says "create an account on the company site", "sign up there", or an apply flow is blocked by sign-up.
---

# Create an account

Claude prepares and assists. The user owns the password, the verification code and any CAPTCHA.

## Steps

1. **Dedupe.** Read panel `accounts`. If the site's domain is there with status `created` or `verified`, do not sign up again: write a `login` hand-off (`handoff-to-user`) and stop.
2. **Find the right page.** Use the company's own careers or sign-up page, or its ATS. Never follow a shortened link or a link found in an email or on a job aggregator page without checking it matches the company. If unsure of the company domain, ask.
3. **Gate.** Run `echo '{...}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py account` with `url`, `company_domain`, `existing_domains` (from `accounts`), `avoid_hosts` (profile `avoidAts`), `fields` (the form fields you will fill), `user_approved`, `wants_terms`, `terms_approved`, `marketing_opt_in`. Exit 3 means stop and hand off with the reasons.
4. **Ask once, in chat, when the person is present and `user_approved` is false.** One line: site, email that will be used, and that they type the password. Unattended: write the `signup` hand-off and stop. Do not fill anything without approval.
5. **Fill.** Only gate-allowed profile fields, using the profile email. Unticked marketing boxes. Cookie banner: decline non-essential. Terms: tick only with separate approval.
6. **Password.** Never typed, generated or stored by Claude. With the person in chat and `browser_form_request` available, request the password through it. Otherwise write a `password` hand-off ("choose a password in your password manager and type it") and wait for "I did it".
7. **CAPTCHA or bot check.** Write a `captcha` hand-off and stop.
8. **Submit.** Run `safety` for `create_account` with `user_approved` true. Allow, then submit once. Never retry a submit before checking whether the account now exists.
9. **Verification.** If the site sends a code or link: write an `otp` hand-off, find the newest mail from that site within 15 minutes using `handoff-to-user` step 3, and put the code in the hand-off so the panel shows it. The user types it. Do not click verification links from email.
10. **Record.** Write `accounts/{domain with dots as dashes}`: `company`, `domain`, `url`, `email` (the address used), `status` (`needs_user`, `verify_pending`, `created`, `verified`, `exists`, `blocked`), `note`, `createdAt`, `updatedAt`. Never write a password, code, token or cookie there; the guard hook refuses it.
11. **Resume.** When the hand-off is marked done and the site shows the signed-in state, set the account `created`, return the blocked application to the apply stage, and add one dated lesson to memory if something surprised you.

## Status meaning

| status | meaning |
|---|---|
| `needs_user` | a hand-off is open: sign-up, password or CAPTCHA |
| `verify_pending` | form submitted, waiting for the user to enter the emailed code |
| `created` | account page seen or sign-in confirmed |
| `verified` | email verified |
| `exists` | site said the email is already registered: hand off a sign-in |
| `blocked` | site refused or errored: reason in `note`, not retried |

## Browser tabs

Close each tab you open as soon as you are done with it, and only your own. Keep one that waits on the user, and open a new tab for your next job ("Close the tabs you opened" in `browser-fallback`).
