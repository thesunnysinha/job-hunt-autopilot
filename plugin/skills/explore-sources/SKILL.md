---
name: explore-sources
description: Looks for jobs and hiring platforms beyond the saved ones (Google Jobs, company career pages, web crawler on every run; new platforms and web search when keep exploring is on). Use when the user says "keep searching", "find new platforms", "search company sites" or "explore", and inside run-pipeline on every run.
---

# Explore sources

0. The company-site hunt (`run-pipeline`) puts `web_crawler`, `google_jobs` and `company_sites` in the plan's `explore` on every run unless `companySiteHunt` is false, so those run even when `keepExploring` is off. `keepExploring` adds `new_platforms` and `web_search`.
1. Read `profile/main`. If `keepExploring` is not true and the user asked to explore, say it is off and show the settings (the panel's Settings page, Exploring) or ask with AskUserQuestion which sources to turn on, minutes per run and the exploring share; save them to `profile/main` with `ifVersion`.
2. Build the plan with the workflow CLI, passing `company_site_hunt` (`companySiteHunt`, unset means true), `keep_exploring`, `explore_sources` (google_jobs, new_platforms, company_sites, web_search from the `explore*` flags), `budget_minutes` (`runBudgetMinutes`) and `explore_percent`. Use `explore` and `explore_minutes` from the result; an empty `explore` means do nothing.
3. Run the `job-crawler` agent (the `crawl-jobs` skill) when `web_crawler` is in `explore`. Run the `explorer` agent with the minute budget. It is read only.
4. Send `jobs` to the `fit-triager` and then the normal stages; jobs on an unknown external site go through `validate-link` and `create-account` rules as usual (account creation still needs the user's approval).
5. Write each proposed platform as `platforms/{id}` with `discovered: true`, `enabled: false`, `notes` (why) and `loginStatus: unknown`. Never enable it and never sign in: the user turns it on in the panel, and a login is a hand-off.
6. Add one line to the `runs` doc: sources searched, jobs found, platforms proposed, minutes used.

## Browser tabs

Close each tab you open as soon as you are done with it, and only your own. Keep one that waits on the user, and open a new tab for your next job ("Close the tabs you opened" in `browser-fallback`).
