---
name: humanize-text
description: Rewrites cover letters, resume wording and free-text application answers so they sound like a person, without changing any fact. Use on every piece of writing the job-hunt agents produce before the gates run.
user-invocable: false
---

# Humanize text

Change wording only. Never add, drop or alter a fact, number, date, title, employer or skill. Keep the writer's own voice if the profile has a writing sample.

## Fix these

- Contrast frames: "not just X, but Y", "it's not about X, it's about Y". State Y.
- Staged openers: "In today's fast-paced world", "I am writing to express my interest". Start with the role and one real reason.
- One-line closers that summarize ("Together, we can achieve great things"). End on the plain ask.
- Forced triads and padded lists. Keep two or four items if that is what is true.
- Dashes used as punctuation. Use a period, comma or colon. No em dashes, no en dashes in prose.
- Inflated claims and sales language: "passionate", "proven track record", "cutting-edge", "world-class", "game-changing", "results-driven". Replace with the concrete fact from the resume or cut it.
- Stock words: delve, leverage, tapestry, testament, seamless, robust (unless it names a real technical property), synergy, spearhead, realm, landscape.
- Bold labels and headings inside a short letter or answer. Plain sentences.
- Filler: "I believe", "I would like to", "very", "really", "truly". Cut.

## Keep

Specifics from the resume, the company's own words about the role, short sentences mixed with longer ones, first person, contractions where natural for the writer.

## Check

After rewriting, run the `lint` gate: `echo '{"text":"..."}' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py lint`. A deny (dashes, contrast frames) means rewrite and rerun. Flags (stock words) are advice: fix unless the word names a real thing. Then the `tailor` or `answer` gate runs on the final text and has the last word on facts.
