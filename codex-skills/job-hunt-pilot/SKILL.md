---
name: job-hunt-pilot
description: Prepare one real LinkedIn Easy Apply application from the private Codex Control Panel and stop before submitting.
---

# Pilot one application

1. Verify that the project hook is trusted and its tests pass. Use a local desktop chat and the signed-in browser, preferably the existing browser session. Run the Site CLI to read profile/main, platforms, answers, and applied application history. If the Site, profile, or session is missing, report the blocker and end the run. Never handle a password or CAPTCHA.
2. Create a runs record with a unique ID, startedAt, status running, kind pilot, and zero applications. Select one LinkedIn Easy Apply listing matching the saved profile. Check previously applied history and use the shared fit gate. Read the repo's LinkedIn playbook for form details. This pilot ends at the final review screen even if the playbook would proceed.
3. Work through the form using the saved profile and answers. Use scripts/codex_gate.py answer for each screening answer. A denied or missing answer is a handoff. Do not upload a new file in the pilot or click a control that could send an application, create an account, or send mail. If review is unavailable without submitting, stop on the preceding screen.
4. Record the listing URL, outcome and blocker if any in the run record. Complete the run with status done or failed, finishedAt, and applied 0. Leave the form open for the user. In the chat, state precisely where it stopped.
