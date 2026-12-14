---
name: job-hunt-pilot
description: Find and review one matching job on a board the user enabled. Prepare the application only as far as the site allows without submission.
---

# Pilot one application

1. Verify the project hook is trusted and the Site CLI is authenticated. From the plugin folder of the local checkout, read the Site profile, enabled platforms, saved answers, and application history. If any prerequisite is missing, report it through `report-blocker`.
2. Use the board the user selected for this run. Otherwise use an enabled board from the Site, preferring one with a verified login. If no board is enabled, ask which board to add. Support LinkedIn, Naukri, Foundit, Hirist, and Instahyre using their saved search settings. LinkedIn is optional.
3. Create a running pilot record using the Site CLI. Find one open listing on that board that matches the saved profile and has no previous applied record. Use the shared fit gate through `job-gates`. Use `skills/apply-linkedin/SKILL.md` or `skills/apply-job-boards/SKILL.md` for page details only. The dry-run rules below take precedence over every apply or redirect instruction there.
4. Read the listing and its screening questions when they can be opened safely. Validate any external link through `validate-link`. Use the shared answer gate for each proposed screening answer. If a button could send an application, express interest, transmit an answer, or create an account, leave it for the user. Some boards submit on the first Apply click. If the next step is ambiguous, report the listing and any prepared answers in chat and stop before that click. Keep passwords, codes, payment, uploads, and CAPTCHA steps with the user.
5. Finish the Site run record with the board, listing URL, outcome, blocker if any, and `applied: 0`. Use `report-blocker` for blocked runs. Tell the user exactly where you stopped.
