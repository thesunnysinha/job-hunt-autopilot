# Workable playbook

Hosts: apply.workable.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- Public widget API (no sign-in): `https://apply.workable.com/api/v1/widget/accounts/<slug>?details=true`. `scripts/jobhunt_feeds.py` reads it.
- A job is `https://apply.workable.com/<slug>/j/<shortcode>/`; the form is at `.../apply`.

## Login
- None.

## Apply flow
1. The form loads a moment after the page; read it again if it looks empty. A cookie banner (`div[aria-label='Cookie Consent']`) may cover it: click "Decline all" by its text.
2. Basics: `#firstname`, `#lastname`, `#email`, `#input_phone` (pick the country in the button before it, then type the national number). Some forms add `#address`, `#city`, `#postcode`, `#country`.
3. Resume: under the "Resume" heading. Read that section's inputs to find the generated id; `#description_input_<id>` accepted the file where `#input_files_input_<id>` did not. Leave "Autofill application" and "Import resume from" alone.
4. "Experience" and "Education" with "+ Add" are usually optional: leave them empty unless required.
5. Company questions are named `CA_<n>` or `QA_<n>`. "Select an option…" fields are typeaheads. Radios: click `div[role="radio"]:has(input[name="QA_<n>"][value="true"])` for Yes, `[value="false"]` for No, then read back.
6. Submit: `form > button[type='submit']`, after the `safety` gate.
7. Closed: the job redirects to `apply.workable.com/oops`. Record `skipped` with "posting closed".

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| Work Authorization (list) | profile facts or saved answers | options depend on the job's country |
| `gdpr` consent checkbox | none | the user's step: return `blocked` with the page link |

## Known quirks
- A Cloudflare "verify you are human" box can sit above Submit, and the button stays on "Submitting…". Never tick it: return `blocked` with the page link.

## Do not
- Tick the consent box or any bot check.
