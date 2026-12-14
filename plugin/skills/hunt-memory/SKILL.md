---
name: hunt-memory
description: Reads and maintains the job hunt memory kept in the control panel (lessons about sites, forms and runs). Use at the start of every run to read it and at the end to append what was learned.
---

# Hunt memory

The panel doc `memory/main` holds `text` (markdown) and `updatedAt`. It is the shared notebook for every run, on any device, and the user can read and edit it in the panel Memory page. It stores lessons, never personal data.

## Read

At the start of each run read `memory/main` and follow it: known site quirks, selectors that work, questions that always appear, jobs not to retry.

## Append

At the end of a run add at most five lines, only for things that would save time or avoid a mistake next run, for example a site step that fails, a form field that is required, a retry that worked, a platform that needs the user.

1. Format each line as `- YYYY-MM-DD: lesson` (one line, at most 280 characters).
2. Run the `memory` gate (`${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py memory`) with `entry` and `current_size`. It refuses emails, phone numbers, tokens, credentials, em dashes and anything that would pass 8000 characters.
3. On "consolidate first", merge older lines into fewer, drop stale ones, keep the user's own edits, then append.
4. Write with `db_write` (use `ifVersion` for the existing doc). Never store passwords, codes, salary figures, email contents or job-seeker facts: those live in the profile.
