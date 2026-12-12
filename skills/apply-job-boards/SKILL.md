---
name: apply-job-boards
description: Applies on Naukri, Foundit, Hirist and Instahyre, including jobs that redirect to the company site. Use when the user says "apply on Naukri", "apply on all platforms", "apply on company site", or "continue the hunt".
---

# Naukri, Foundit, Hirist, Instahyre

This is the playbook used by `run-platforms` for platforms with applyMode `board`. Read the profile and saved answers from the Job Hunt Control Panel database (`profile/main`, `answers`). User must be signed in on each site. Answer questions only from the profile. Never create accounts or type passwords; if a site needs sign-in, ask the user and wait.

## Site playbooks

Before working on a site, check `references/platforms/<site>.md`. If it exists, follow it over the generic steps below. If a site has no playbook, use the generic steps and, at the end of the run, tell the user what you learned so it can be contributed using `references/platforms/_TEMPLATE.md`.

## Naukri

1. Search by keyword and location, sort by date, open the result list. Each card is `.srp-jobtuple-wrapper` with `a.title`, `a.comp-name`, `.locWdth`.
2. On a job page, find the button by exact text with JavaScript (`Apply` or `Apply on company site`), click, wait 3 seconds, then read the URL:
   - contains `multiApplyResp` and `200`: applied
   - `406`: rejected by the employer filter, record as not applied, do not retry with inflated answers
   - `202`: redirected to the company site
3. A chatbot drawer may ask questions one by one. Click the text box, type the profile answer, click Save. Radio options are clicked then Save. Free-text and "years in X" screens often end in 406; that is acceptable.

## Apply on company site

Skip this section entirely when profile `quickApplyOnly` is true (unless the job is in the user's own queue): record the job as `skipped` with "not a quick apply". It also covers boards that say Applied and then redirect: stop at the board's own confirmation and do not follow the redirect.

The built-in browser blocks new tabs. Instead load, in the same tab:
`https://www.naukri.com/cloudgateway-apply/apply-services/v0/apply/saveCompanyApply?id=&file=<naukriJobId>&logstr=jdrestapi`
This lands on the employer page. First run the `link-validator` agent on the redirect chain; only `genuine` or `third_party` may continue, anything else is skipped with the reason. Then complete the form only if it needs no account, no CAPTCHA and no file upload. Fill inputs with the native value setter plus `input`, `change` and `blur` events. Phone fields with a country selector need a real click on the selector, then pick the country. If blocked, hand off to the user with the link and exactly what is needed.

## Other boards

Foundit, Hirist and Instahyre: open the job, use the site's own Apply or Express interest button, answer from the profile. Foundit and Instahyre may be using an old resume; tell the user if so, since uploads need the user or the Chrome extension.

## Rules

- Run the `answer` and `safety` gates from `job-gates` before answering questions or submitting. A deny is final.
- Do not solve CAPTCHAs or bypass bot checks.
- Decline non-essential cookies.
- Salary below the user's floor: skip unless the company is an MNC and the profile allows relaxing.

## Report

Per batch: every application (company, role, platform), every answer given, estimates flagged, rejected (406) jobs, and every blocked company-site form with the reason.
