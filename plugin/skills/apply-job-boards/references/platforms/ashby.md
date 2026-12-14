# Ashby playbook

Hosts: jobs.ashbyhq.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- Public job board API (no sign-in): `https://api.ashbyhq.com/posting-api/job-board/<slug>?includeCompensation=true`. `scripts/jobhunt_feeds.py` reads it.
- A job is `https://jobs.ashbyhq.com/<slug>/<uuid>`; the form is at `.../application`.

## Login
- None.

## Apply flow
1. Open the Application tab (`/application`, form `#job-application-form`).
2. There are two file inputs. The first is "Autofill from resume": leave it. Upload to `#_systemfield_resume`.
3. `#_systemfield_name`, `#_systemfield_email`, `#_systemfield_location` (typeahead, "Start typing..."). Other fields have uuid ids: find each by its label and take the id from the label's `for`. Phone is labelled "Primary Phone Number".
4. Yes or No questions are two buttons after the question's label. Click the one the profile supports and read the page back.
5. Submit: the "Submit Application" button, after the `safety` gate. It can stay disabled: read the page for an empty required field. If it stays disabled, return `blocked` and name the fields the page marks missing.
6. Success: "Your application was successfully submitted".
7. Closed: the job answers 404 with the board page (title "Jobs"). Record `skipped` with "posting closed".

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| Work authorization, sponsorship | profile facts or saved answers | Yes or No buttons |
| Data consent checkbox | none | the user's step: return `blocked` with the page link |

## Known quirks
- The form with no error after Submit is "unknown"; let the `verifier` decide.

## Do not
- Use the autofill input. Tick a consent box.
