# Architecture

```
skills (instructions)  <->  Claude + signed-in browser  <->  job sites
        |
        v
Control Panel artifact (page + private database)
```

- **Skills** tell Claude what to do. `run-platforms` is the loop; `apply-linkedin` and `apply-job-boards` are playbooks; per-site quirks live in `skills/apply-job-boards/references/platforms/`.
- **Control Panel** is one hand-built page published as a private artifact with a database. Claude writes statuses and applications; the user edits platforms, answers and profile in the page. The page is the source of truth; skills never read personal facts from files in the repo.
- **Config pointer**: `job-hunt-config.md` in the user's connected folder holds the panel id. It is user data and is git-ignored.

## Database collections

| Collection | Key fields |
|---|---|
| `platforms/{id}` | name, searchUrl (`{keywords}`, `{location}`), loginUrl, enabled, loginStatus (`ok`, `login_required`, `failed`, `unknown`), lastChecked, lastError, applyMode (`easy`, `board`, `manual`), order, notes |
| `applications/{id}` | company, role, platform, status (`applied`, `blocked`, `failed`, `skipped`, `resolved`), date, reason, link |
| `answers/{id}` | question, answer, source (`stated`, `estimate`), updated |
| `profile/main` | contact, targets, experience, CTC fields, notice days, deal-breakers |

Changing a field means updating the dashboard page, `setup-dashboard`, `run-platforms` and this table together.

## Pipeline

Orchestrator `run-pipeline` drives six agents over per-job Tickets: discover, triage, prepare, apply, verify, record. `jobhunt_workflow.advance` refuses to leave a stage without its evidence (fit allow, checked answers, safety allow plus submit, confirmation). Triage and prepare run in parallel; browser stages are serial because one logged-in browser is shared. Stage is stored on the panel so runs resume.

## Tailoring, Drive and Sheet

The tailor stage runs `resume-tailor`, `cover-letter-writer` and `drive-organizer` in order. The `tailor` gate lets the resume reorder and emphasize base content only. The `drivepath` gate fixes names to Job Hunt / Company / Role. The Drive connector can create and read but not edit file contents, so live sheet rows need the Google Sheets connector; without it `sheet-tracker` saves a dated snapshot. The panel remains the source of truth.

## Retry loop

Each ticket has `attempts` and `max_retries`. A refused advance returns the reasons and the incremented attempts; success resets attempts. Exhausted retries drop the ticket, except at the record stage, which ends done so an applied job stays applied.

## Code layout

```
scripts/
  jobhunt_gates.py, jobhunt_workflow.py   stable entry points (thin)
  ensure-deps.sh                          SessionStart hook
  jobhunt/
    common.py      Strict, Decision, deny
    models.py      Profile, Job
    gates/         one module per gate + registry in __init__.py
    workflow.py    Ticket, Evidence, advance, plan
    cli.py         exit codes and JSON in/out
    bootstrap.py   finds pydantic in the plugin data folder
```

Add a gate: create `gates/<name>.py` with an input model and a function returning `Decision`, register it in `gates/__init__.py`, add tests, add the rule to `skills/job-gates/references/gate-rules.md`.

## Gates

`scripts/jobhunt_gates.py` holds four Pydantic gates (fit, answer, safety, transition) that decide before Claude acts. Inputs are strict (`extra=forbid`), invalid input is a deny, and rules are tested in `tests/test_gates.py`. They run when skills follow `job-gates`; they do not sandbox the browser. Changing a rule means updating the code, the tests and `skills/job-gates/references/gate-rules.md` together.

## Bundled MCP servers

`.mcp.json` starts Playwright MCP and Chrome DevTools MCP with `npx` at pinned versions. They run on the user's computer in a separate browser profile. Bump the pins deliberately and note it in the changelog.

## Safety model

Claude never types passwords or OTPs, never solves CAPTCHAs, never creates accounts on its own, and answers forms only from saved facts. A login wall sets the platform to `login_required` and the run moves on.
