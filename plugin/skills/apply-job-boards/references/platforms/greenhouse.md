# Greenhouse playbook

Hosts: boards.greenhouse.io, job-boards.greenhouse.io, job-boards.eu.greenhouse.io, and company pages that embed a Greenhouse form.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- Public board API (no sign-in): `https://boards-api.greenhouse.io/v1/boards/<slug>/jobs?content=true`. `scripts/jobhunt_feeds.py` reads it.
- Board page: `https://job-boards.greenhouse.io/<slug>`. A job is `/<slug>/jobs/<id>`.

## Login
- None. A Greenhouse form never needs an account.

## Apply flow
1. The form is on the job page below the description; there is no Apply step to click. Leave "Autofill my application", Dropbox and Google Drive alone.
2. Basics: `#first_name`, `#last_name`, `#email`, `#phone`. Company questions have ids like `#question_<number>`: find each by its label. A required label ends with `*`.
3. Resume: use the button inside `[aria-labelledby='upload-label-resume']`; the hidden `#resume` input may refuse a file. `#cover_letter` is also a file: leave it empty unless required.
4. Many fields that look like text are lists (`role="combobox"`, "Select..."), such as `#country` and `#candidate-location`. See `_choice-fields.md`.
5. Education rows repeat (`#school--0`, `#degree--0`, `#discipline--0`); months are lists, years are number fields.
6. Submit: `button[type='submit']`, "Submit application", after the `safety` gate.
7. Success: the page changes to the employer's confirmation, usually at the job's `/confirmation` address. Wording varies per board, so do not match one phrase.
8. Failure: field errors appear in `#<field>-error` (named by the field's `aria-describedby`). Read them, fix those fields, then try once more.
9. Closed: the job redirects to `/<slug>?error=true`. Record `skipped` with "posting closed". `scripts/jobhunt_live.py` detects this before the page is opened.

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| Country, location | profile | list or typeahead |
| Gender, Hispanic or Latino, veteran, disability | none | "Decline to answer" (`#gender`, `#hispanic_ethnicity`, `#veteran_status`) |
| Work authorization, sponsorship | profile facts or saved answers | never guess |

## Known quirks
- The form still on screen with no error after Submit is "unknown", not success: a send can take seconds. Let the `verifier` decide.

## Do not
- Use autofill, cloud pickers, or any account. Tick a consent or attestation box: that is the user's step (return `blocked` with the page link).
