# Workday playbook

Hosts: *.myworkdayjobs.com, *.myworkdaysite.com.
Source: adapted from AIHawk (feder-cr/Jobs_Applier_AI_Agent_AIHawk, MIT; see THIRD_PARTY_NOTICES.md), rewritten for this plugin's rules. Not yet confirmed on a live run by this plugin: correct anything that proves wrong.

## Search
- No public feed. Find jobs through `job-crawler` searches (`site:myworkdayjobs.com`).

## Login
- Every company is a separate candidate account. A form that needs it returns `blocked` with `needs: "signup"` (or sign-in) and the page link; the orchestrator runs `account-creator` and `handoff-to-user`. Never type a password, never reuse one across companies, never retry a sign-in (Workday locks accounts).
- Leave "Sign in with Google", "Sign in with LinkedIn" and "Autofill with Resume" alone.
- Both forms have a hidden robots-only field `beecatcher` (name `website`): never type in it.

## Apply flow
1. Find controls by `data-automation-id`; numbered ids change.
2. At `/apply`, click `applyManually` ("Apply Manually").
3. After the user is signed in, steps follow in the progress bar: My Information, My Experience, Application Questions, Voluntary Disclosures, Self Identify (some sites), Review. Each ends with `bottom-navigation-next-button` ("Save and Continue"); some sites use `pageFooterNextButton`.
4. My Information: legal name (`legalNameSection_firstName`, `legalNameSection_lastName`), address, phone (`phone-device-type`, country code list, `phone-number`), "How Did You Hear About Us?", "previously worked for".
5. My Experience: upload the resume with `[data-automation-id="file-upload-input-ref"]` and wait for the file name.
6. Application Questions: lists and yes or no, mostly required. Answer only through the `answer` gate.
7. Voluntary Disclosures and Self Identify: pick the "do not wish to answer" option. A required "Terms and Conditions" box is the user's step: return `blocked` with the page link.
8. Review: `bottom-navigation-next-button` labelled "Submit", after the `safety` gate.
9. Success: the address moves to `/jobTasks/completed/application`. Review can stay on screen for a few seconds after the click; only red errors at the top mean not received.
10. Closed: `scripts/jobhunt_live.py` asks the job's JSON (`/wday/cxs/<tenant>/<site>/job/...`); 403 with error code S22 means closed.

## Question types seen
| Question | Where facts come from | Notes |
|---|---|---|
| How did you hear about us | saved answers | list |
| Previously worked here | profile facts | yes or no |

## Known quirks
- The address barely changes between steps; read the progress bar.
- Errors after "Save and Continue" are listed in red at the top: fix each before clicking again.

## Do not
- Create the account, type a password or code, tick the terms box, or type in `beecatcher`.
