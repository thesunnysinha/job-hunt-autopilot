# BambooHR playbook

Hosts: <company>.bamboohr.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- No feed used. Jobs are `https://<company>.bamboohr.com/careers/<id>`.

## Login
- None.

## Apply flow
1. Click "Apply for This Job"; the form opens on the same page.
2. Stable ids: `#firstName`, `#lastName`, `#email`, `#phone`, `#desiredPay`, `#websiteUrl`, `#linkedinUrl`. Find the rest by label (`FabricTextField-<n>` ids change).
3. Country, state and education are buttons with a native `select` beside them: set the native select by its label and read the value back.
4. Date available: type in the format shown (mm/dd/yyyy).
5. Yes or no and multiple choice: `role="radiogroup"` groups of `input[name^="customQuestionAnswers."]`, found by `legend`.
6. Resume: find the file input behind "Choose File".
7. Submit: `button[type=submit]` "Submit Application", after the `safety` gate.
8. Closed: the job redirects to the company's `/careers` list. Record `skipped` with "posting closed".

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| Desired pay | profile CTC expectation | only what the profile says |

## Known quirks
- A reCAPTCHA may sit above Submit. Never tick or solve it: return `blocked` with the page link.

## Do not
- Type in `#nickname_hpcsaf`: a hidden trap labelled "Please leave this field blank".
