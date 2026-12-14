# Working on this repo

Read this before writing any code here. It applies to people and coding agents alike.

## Before code

1. Write a short plan: the files you will change, and every code path that reads or writes the state you are changing. For a status field, list each status and each place that reads it (scripts, workflow, agents, skills, panel). Changes that touch one of these and miss another are what caused long review loops before.
2. Write the tests for those paths first. Run them and see them fail.
3. Keep the change small: one behaviour per pull request.

## Before review

1. Run `scripts/check.sh`. It runs everything CI runs (lint, `scripts/validate.py`, tests, JavaScript syntax, the Codex site build and worker tests, the plugin manifest check) and stops at the first failure.
2. Review your own diff against the plan: every path in it changed and tested, nothing outside it changed.
3. Fill in the pull request template, including the paths touched and the test for each.

## Review

- At most two review rounds per pull request. If it is still not clean after the second, leave it as a draft and write the blocking finding and why in one line in the pull request, instead of patching again. Rework it later from a new plan.
- Merge only when the review is clean and the checks pass.

## Always

- No personal data in the repo: no names, emails, phone numbers, salaries, employers, years of experience, resumes or panel links, including in tests and examples. Tests use made-up values.
- Skill files (`plugin/skills/*/SKILL.md` and their references) are changed with the skill-creator skill and pass its `quick_validate`.
- Safety rules stay as they are: approval before anything is sent, no CAPTCHA solving, no passwords or codes typed, gates fail closed.
- Add a line to `plugin/CHANGELOG.md` under Unreleased for every visible change.
