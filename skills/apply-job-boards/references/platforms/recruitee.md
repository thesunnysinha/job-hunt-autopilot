# Recruitee playbook

Hosts: <company>.recruitee.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- Public offers API (no sign-in): `https://<company>.recruitee.com/api/offers/`. `scripts/jobhunt_feeds.py` reads it.

## Login
- None.

## Apply flow
1. The form is on the Application tab, at `/c/new`. Pages are often in Dutch or German. Decline cookies ("Agree to necessary", or "Weigeren" on Cookiebot).
2. Fields by name, not id: `input[name="candidate.name"]`, `candidate.email`, `candidate.phone` (set the country button, or type the number whole with its + code).
3. Resume: `input[name="candidate.cv"]`. Leave `candidate.photo` and `candidate.coverLetterFile` empty unless required; do not click "Write it here instead".
4. Company questions: yes or no radios `candidate.openQuestionAnswers.<id>.flag`, written answers `candidate.openQuestionAnswers.<id>.content`. Answer in the form's language.
5. Submit: `[data-testid="submit-application-form-button"]` ("Send", "Versturen", "Senden"), after the `safety` gate.
6. Success: an address ending `/applied` with a thank-you message.

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| `candidate.agreements.0.consent` (GDPR) | none | the user's step: return `blocked` with the page link |

## Known quirks
- Required fields carry a * titled "This field is required and can not be left empty".

## Do not
- Tick the consent box.
