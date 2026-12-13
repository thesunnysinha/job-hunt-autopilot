# Lever playbook

Hosts: jobs.lever.co, jobs.eu.lever.co.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- Public postings API (no sign-in): `https://api.lever.co/v0/postings/<slug>?mode=json` (EU: `api.eu.lever.co`). `scripts/jobhunt_feeds.py` reads it.
- A job is `https://jobs.lever.co/<slug>/<uuid>`; the form is at `/<slug>/<uuid>/apply`.

## Login
- None.

## Apply flow
1. Open the `/apply` address. One page, heading "Submit your application".
2. Upload the resume first: `#resume-upload-input` (`input[name="resume"]`). Lever may prefill fields from it, so read the page again and correct anything that differs from the profile.
3. Fields: `name`, `email`, `phone`, `location`, `org` (current company). Company questions follow, often named `cards[...]`. Required labels end with ✱.
4. Location `#location-input` is a typeahead: type, then pick a suggestion (`#location-0`, ...). A shortened value like "Bengaluru, IND" is fine.
5. Submit: `#btn-submit`, "Submit application", after the `safety` gate.
6. Success: the address ends in `/thanks` with "Application submitted!", or the company redirects to its own site with `LeverAppId=` in the address. The "Success!" after the resume upload is the upload, not the application.
7. Closed: a 404 page, "Sorry, we couldn't find anything here". Record `skipped` with "posting closed".

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| Current company | profile | `org` |
| LinkedIn, GitHub, portfolio | profile | leave empty if not in profile |

## Known quirks
- Some forms raise an hCaptcha on submit. Never tick or solve it: return `blocked` with the page link so the user finishes it.

## Do not
- Solve a CAPTCHA, tick a consent box, or invent an answer.
