# iCIMS playbook

Hosts: *.icims.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- No public feed. Found through `job-crawler` searches.

## Login
- The first page asks for the email and has two required boxes, `#accept_privacy` and `#accept_gdpr`: both are the user's step. A known email signs in through `login.icims.com` with a password; a new email creates an account on the Candidate Profile page. Either way return `blocked` with `needs: "signup"` (or sign-in) and the page link; never type a password, decline a passkey offer.

## Apply flow
1. Wait for the page content, not network idle (it never goes idle).
2. Steps: Candidate Profile, Candidate Questions (`/questions`), EEO, Job Specific Questions. A step marked Completed stays as it is.
3. Upload the resume first (`#PortalProfileFields.Resume_File`, behind "My Computer"): the upload reloads the page and wipes what was typed. Then read what iCIMS parsed and fill the rest. A profile that already has a resume keeps it.
4. Lists are custom: open `#<select id>_icimsDropdown`, type in `input[aria-controls="<select id>_dropdown-results"]`, click the `li` whose id starts `result-selectable_<select id>_`, read `#<select id>_fakeSelected_icimsDropdown`.
5. Each step ends with its own Submit (`#quesp_form_submit_i` on question pages). Run the `safety` gate before the last one. Read the page after each to see whether the next step came or the application went.

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| EEO | none | "Decline to answer" |

## Known quirks
- Slow pages; plain requests are often blocked, so `jobhunt_live.py` returns "unclear" here.

## Do not
- Tick the privacy or GDPR boxes, create the account, or type a password.
