# SmartRecruiters playbook

Hosts: jobs.smartrecruiters.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- Public postings API (no sign-in): `https://api.smartrecruiters.com/v1/companies/<slug>/postings`. `scripts/jobhunt_feeds.py` reads it.
- A job is `https://jobs.smartrecruiters.com/<slug>/<id>`.

## Login
- None for "Easy apply".

## Apply flow
1. Reject the cookie banner (`#onetrust-reject-all-handler`) if shown, then click "I'm interested" (`#st-apply`).
2. The form is inside a shadow root, in steps. Step one, "Personal information": name, email, confirm email, City, phone, Experience, Education, profiles, Resume, message. Use the selector the snapshot gives, for example `#first-name-input >> #first-name-input`.
3. Phone: set the "Country code" combobox (search by country name), then type the national number without the dial code or a leading 0. If the page says "Please provide a valid phone number", return `blocked`.
4. Resume: drop it on `[data-test='resume-upload'] >> div`; confirm the file name shows under the dropzone. Do not upload twice.
5. Lists and suggestions open inside the shadow root and are not in the snapshot: walk the shadow roots to find the row, click its centre, then read the field back.
6. The form scrolls in its own container: use `scrollIntoView()` on the field, not PageUp or PageDown.
7. Footer "Next" goes to the next step. "Preliminary questions" may follow: right to work, sponsorship. Fields are `input#question_<uuid>` or `textarea#question_<uuid>`.
8. Submit: `[data-test='footer-submit']` on the last step, after the `safety` gate.

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| Right to work, sponsorship | profile facts or saved answers | never guess |
| Boxes stating the answers are true, with name and date | none | the user's step: return `blocked` with the page link |

## Known quirks
- Experience is sometimes required ("Please provide at least one work experience entry"): add one from the base resume only.

## Do not
- Tick attestation boxes or type the user's name as a signature.
