---
name: record-answers
description: Saves new screening facts so the same question is answered next time. Writes questions the hunt could not answer as pending answers for the user, and saves what the user tells you as stated answers. Use when an answer gate denies for a missing fact, when a form or recruiter asks something new, or when the user says "remember this answer", "my answer is", or replies to a question the hunt asked.
---

# Answer gaps

Forms keep asking the same things. A question the profile cannot answer is asked once, and the user's answer is kept for every later run.

## When the hunt hits a gap

0. First look in the user's resume, then their LinkedIn profile, as `references/source-facts.md` says. An answer found there is saved to `answers` with `foundIn` (`resume` or `linkedin`) and `pending: false`, and is not asked. Only what is still missing is asked.
1. A question the `answer` gate denies for a missing fact, or that `answer-preparer` returns as `unanswered`, becomes one `answers/{id}` doc: `question` (the form's wording, short), `answer: ""`, `pending: true`, `source: "stated"`, `kind` (`years`, `money`, `notice`, `choice`, `text`, `essay`), `options` when the form showed choices, `askedAt`, and `jobs` (the `company|role` keys that asked it). Id: a slug of the question so the same question is one doc; years for a skill are always `years-<skill>` with a `skill` field, so "years in Python", "Python programming experience" and "how long have you used Python" are one question. `jobhunt_answers.py gaps` builds these docs and the job's `waitingOn` list.
2. Before writing, search existing `answers` for the same or a near-identical question (`jobhunt_answers.py match` does this by shared words and `aliases`). If one is pending, add the job key to its `jobs`; if one is answered, use it and do not ask again.
   A written-answer question (`needs: "draft"`) gets `kind: "essay"`, and `answer-preparer` adds a `draft` with `draftFrom` through `jobhunt_answers.py drafts`. The draft is not an answer: it is used only after the user approves it on the panel, which moves it into `answer` and sets `pending: false`.
3. The job is left as `blocked` with "needs your answer: <question>" (via `report-blocker`) and `waitingOn: [answer ids]`. At the start of every run, `jobhunt_answers.py ready` with `{answers, applications}` lists the blocked jobs whose answers have all been given since; set each back to the queue for this run. Its `profile_patch` (for example `yearRounding` from the rounding question) is merged into `profile/main`. Each item in its `reask` is empty or was answered in a form the hunt cannot use (a years answer like "4+" or "2-3", or a rounding answer other than nearest, up or down): merge its `merge` into the answer named by its `id` so the user is asked again, or its jobs stay blocked.
4. The run report lists pending questions once each, with how many jobs wait on it. The panel Answers tab shows them first as "Waiting for your answer".

## When the user answers

The user may answer in the panel (the Answers tab sets `pending: false`) or in chat.

1. In chat, save exactly what the user said: set `answer` to their words or value, `pending: false`, `source: "stated"`, `updated`. For a number (years, CTC, notice days) save the number. Never widen it: "45 days notice" is not "can join in 30".
2. If the answer is a profile field (`noticeDays`, CTC fields, `totalExp`, `aiExp`, locations), tell the user which field it matches and update `profile/main` only if they say so.
3. Read the doc back after writing. Say in one line what was saved.
4. When the user says an answer also covers a question worded differently ("same as the office question"), add that wording to the answer's `aliases` list (at most 20) instead of saving a second answer, so the answer bank matches it next time.
5. Jobs waiting on that answer go back to the next run: into each such application merge only `reason`, "Reply saved, this job is retried on the next run". Leave `status` and `waitingOn` as they are (a write that restates `status` without the blocker fields is refused), so the next run finds the job and retries it.

## Rules

- Never write an answer the user did not give. An estimate stays `source: "estimate"` and is flagged.
- Never save passwords, codes, ID numbers or bank details as answers.
- Self-identification questions (gender, race, veteran, disability) are answered only from what the user said. If they say they prefer not to answer these, save `self_identification: "decline"` in `profile.facts`; the answer bank then picks the form's decline option.
- A whole-number years field when the real figure has decimals follows profile `yearRounding` (`nearest`, `up`, `down`). When the user answers the rounding question, save it to `profile/main.yearRounding` with a merge update, not as an answer.
- Notice period dropdowns without the exact value follow profile `noticeOptionRule` (`longer`, `shorter`, `nearest`, `ask`), which only the user sets. While it is `unset`, the gate keeps the next longer option and the report says the rule is not set.
