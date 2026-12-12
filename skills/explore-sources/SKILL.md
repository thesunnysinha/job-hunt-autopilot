---
name: explore-sources
description: Looks for jobs and hiring platforms beyond the saved ones (Google Jobs, new platforms, company career pages, web search) when keep exploring is on. Use when the user says "keep searching", "find new platforms", "search company sites" or "explore", and inside run-pipeline when keepExploring is true.
---

# Explore sources

1. Read `profile/main`. If `keepExploring` is not true, say it is off and show the settings (Profile tab, Automation) or ask with AskUserQuestion which sources to turn on, minutes per run and the exploring share; save them to `profile/main` with `ifVersion`.
2. Build the plan with the workflow CLI, passing `keep_exploring`, `explore_sources` (google_jobs, new_platforms, company_sites, web_search from the `explore*` flags), `budget_minutes` (`runBudgetMinutes`) and `explore_percent`. Use `explore` and `explore_minutes` from the result; an empty `explore` means do nothing.
3. Run the `job-crawler` agent (the `crawl-jobs` skill) when `web_crawler` is in `explore`. Run the `explorer` agent with the minute budget. It is read only.
4. Send `jobs` to the `fit-triager` and then the normal stages; jobs on an unknown external site go through `validate-link` and `create-account` rules as usual (account creation still needs the user's approval).
5. Write each proposed platform as `platforms/{id}` with `discovered: true`, `enabled: false`, `notes` (why) and `loginStatus: unknown`. Never enable it and never sign in: the user turns it on in the panel, and a login is a hand-off.
6. Add one line to the `runs` doc: sources searched, jobs found, platforms proposed, minutes used.
