---
name: crawl-jobs
description: Crawl the public web for jobs with rotating role, keyword and location searches, then triage within the saved rules.
---

# Crawl the public web for jobs with rotating searches

Read `docs/CODEX-WORKFLOW.md` first. Use `skills/crawl-jobs/SKILL.md` as the shared playbook and `scripts/jobhunt_crawl.py` for the query plan and result cleaning. The Codex workflow guide controls storage, permissions, and tool selection.

Keep crawl history in the Site, use public pages only, and apply only within the profile rules. Jobs that quick apply only blocks are saved for the user to review.
