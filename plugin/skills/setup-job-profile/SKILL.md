---
name: setup-job-profile
description: One-time setup of a job seeker's profile before applying. Use when the user says "set up my job profile", "fill in my profile", "configure job search", or when any apply skill finds no job-profile.md.
---

# Set up the job profile

Save the interview result to the Job Hunt Control Panel database as `profile/main` (run `setup-dashboard` first if no dashboard exists). Every apply skill reads it. It is the only source of screening-form answers. The user can also edit it in the panel: facts on the Profile page, how the hunt runs on the Settings page. Keep a copy as `job-profile.md` in the connected folder only if the user asks.

## Steps

1. Read `profile/main` from the dashboard. If it has data, show a short summary and ask what to change. Do not overwrite silently. After a plugin update, ask only about fields the profile lacks that a new feature needs; never repeat answered questions.
1b. First-run settings: if the session notes list Job Hunt Autopilot first-run settings from the plugin options, run `echo '{"profile": <profile/main or {}>}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_userconfig.py seed`. Write its `set` fields into `profile/main` (read first, `ifVersion`), skip the interview questions they answer, and say in one line which answers came from the plugin options. Fields under `kept` already have a panel value, which wins. Tell the user about any `invalid` option in one line. Without the notes (other hosts, or no options set), ask as usual.
2. If no folder is connected, ask the user to connect one (Add folder in the Claude desktop app), then continue.
3. Interview in at most two rounds using AskUserQuestion, then free text for numbers. Collect:
   - Name, email, phone, current city, LinkedIn URL, portfolio/GitHub
   - Target roles (3 to 6 titles) and search keywords
   - Locations: home city, other cities, remote, abroad with visa sponsorship (yes/no)
   - Total experience in years, plus years per skill that forms commonly ask about (Python, Java, cloud, AI, etc.)
   - Current CTC (fixed and variable separately), expected CTC, minimum acceptable CTC, and whether MNCs may be relaxed
   - Notice period in days, whether negotiable, "can join immediately" answer
   - Work authorization, willingness to relocate, hybrid/on-site comfort
   - Resume file name to use per role family
   - Deal-breakers (night shifts, US shifts, staffing agencies, unpaid trials)
3a. Ask once: apply only with each platform's own quick, easy or one-click apply (never on a company site), or also on company sites. Save as `quickApplyOnly`. Every run also searches the web and company career pages and, unless `quickApplyOnly` is true, applies on company sites; save `companySiteHunt: true` unless the user says to stay on saved platforms only.
3b. Ask once with AskUserQuestion: only the saved platforms (default), or also keep exploring (Google Jobs, new platforms, company career pages, web search; pick which), and how many minutes one run may take (0 = no limit) and what share goes to exploring. Save as `keepExploring`, `explore*`, `runBudgetMinutes`, `explorePercent`.
4. Write `profile/main` using the field list in `references/profile-template.md` (fields as strings). Save facts the user states as `stated` documents in `answers` where a form is likely to ask them. Never fill a field the user did not give; leave it empty.
5. Tell the user the one rule that protects them: forms are answered only from this file. For any `unknown` item the apply skills skip the job or phrase around the gap honestly, and list it in the report.
6. Run `setup-schedule` now: ask how often and for how long it should run, create the scheduled task and confirm it. Setup is not done until a schedule exists or the user chose to run only on request. Then offer to run one pass now with `run-pipeline`.

## Rules

- Do not infer salary, experience or skills from a resume. Ask. What the resume and the user's LinkedIn profile state in words (degrees, employers and titles, years written next to a skill) is saved as `resumeFacts` and `linkedinFacts` (`record-answers/references/source-facts.md`) and used before asking; nothing is worked out from dates.
- Never store passwords, government IDs or card numbers.
