# Contributing

Thanks for helping other job seekers. This plugin is instructions (skills) plus one dashboard page. GitHub Actions builds the installable ZIPs from the tagged commit.

## What to contribute

- **Platform playbooks**: how to search and apply on a job site. Copy `plugin/skills/apply-job-boards/references/platforms/_TEMPLATE.md`, name it after the site (`wellfound.md`), fill every section from a real run.
- **Fixes to existing skills**: wrong clicks, broken selectors, missing edge cases (new dialogs, new question types).
- **Dashboard improvements**: edit `plugin/skills/setup-dashboard/references/dashboard.html`.
- **New skills**: open an issue first so we agree on scope.

## Ground rules (these are enforced in review and by `scripts/validate.py`)

1. **No personal data.** No names, emails, phone numbers, salaries, employers, résumés or artifact links in any file or example. Use neutral placeholders such as `12.5`.
2. **No passwords, ever.** Skills must never type, store or generate passwords or one-time codes, and must never create accounts without handing the password step to the user.
3. **Never fabricate.** Skills answer forms only from the user's saved profile and answers. Unknown means skip or phrase around it, and the report flags estimates.
4. **Do not bypass protections.** No CAPTCHA solving, no bot-check workarounds, no scraping that a site's terms forbid.
5. **Browser tools are for technical limits only.** Never add a way around CAPTCHAs, bot checks or refused approvals.
6. **Submitting an application is authorized only when the user started a hunt.** Sending messages, purchases and account creation need explicit approval.
6. **Skills are instructions for Claude.** Imperative voice, short, specific. Put long detail in `references/`.
7. Keep site-specific selectors and quirks in the platform playbook, not in the shared skills.

## How to test

1. Run `pip install -r requirements.txt`, then `scripts/check.sh`. It runs every check CI runs, in order: `ruff check .` (rules in `ruff.toml`), `python3 scripts/validate.py` (must print `OK`), `python3 -m pytest -q tests`, `node --check` on the JavaScript, the Codex site build and worker tests, and `claude plugin validate --strict .` (skipped when the claude CLI is not installed). It stops at the first failure.
1b. Form changes are checked offline too: `tests/test_form_replay.py` replays saved Naukri, Instahyre and Workday forms through `plugin/scripts/jobhunt_formscan.py replay` (field scan, answer bank and answer gate, no browser). To add a form that went wrong, follow `tests/fixtures/forms/README.md`.
2. Commit your changes, then run `python scripts/package_plugins.py dist/plugins`. Install the Claude ZIP in Claude Desktop or extract the Codex ZIP and add it as a local marketplace.
3. Run `setup-dashboard`, then `run-platforms` on a throwaway search with one platform enabled.
4. In your PR, say which platform and flow you tested and what the report showed. Do not paste screenshots or a panel link that show your own data.

## Publish packages

Push the release tag after the release commit is on `main`. The validation workflow checks the tag against both plugin manifests. When checks pass, it publishes the two ZIPs on GitHub Releases. To inspect a build before tagging, download the `plugin-packages` artifact from the validation run.

## Pull requests

- Follow `AGENTS.md` (plan, tests first, checks, at most two review rounds). Optional: `pre-commit install` lints the Python files in each commit.
- Plan before code: list the places the change touches and every path through them (for example each status a record can be in), and write the tests for those paths first, so they fail before the change and pass after it.
- Run `scripts/check.sh` and review your own diff against that plan before asking for review.
- One change per PR. Fill in the PR template.
- Bump `plugin/CHANGELOG.md` under Unreleased. Add a line under `## [Unreleased]` in `plugin/CHANGELOG.md` for every user or API visible change. Maintainers cut a release with `python3 scripts/release.py <patch|minor|major>`, which bumps `version` in `plugin/.claude-plugin/plugin.json` (the single source of truth; installed copies only update when it changes), dates the changelog section, and prints the commit and tag commands. `scripts/validate.py` fails if the version and changelog disagree.
- Be kind in review. See `CODE_OF_CONDUCT.md`.
