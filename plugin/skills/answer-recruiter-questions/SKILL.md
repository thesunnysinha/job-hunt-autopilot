---
name: answer-recruiter-questions
description: Finds recruiter questions and questionnaires waiting on the user's existing applications (Cutshort, Naukri and any platform that has them) and answers the ones the profile and saved answers cover. Use on every hunt run inside each platform lane, or when the user says "answer recruiter questions", "clear pending questionnaires" or "any questions from recruiters".
---

# Recruiter questions on existing applications

Recruiters often send screening questions after an application: Cutshort and Naukri both hold them until the candidate answers, and unanswered ones stall the application. Every run clears what the profile can answer. Turn it off with profile `answerRecruiterQuestions: false` (unset means on).

## Where

Run it inside the platform lane, after the queue and before discovery, for every enabled, logged-in platform whose panel doc has `recruiterQuestions` not false. Cutshort and Naukri default to on; other platforms are on once a run found questions there.

1. Open the platform's `questionsUrl` if the panel has one. Otherwise find the page from the site's own menu: the list of your applications or applies where a recruiter question, questionnaire or "answer to continue" waits (on Cutshort the applications that show questions from the recruiter; on Naukri the recruiter actions and pending questionnaires in the applies section). Save the page as `questionsUrl` on the platform doc, and the steps in the site playbook (`apply-job-boards/references/platforms/<site>.md`) when they are new.
2. Read the list. Skip items already answered, closed or expired. Note company, role, the question set and any deadline.

## Answer

1. For each item, send the questions to `answer-preparer` (the `answer` gate, `humanize-text` and `lint` for free text). Answer only from `profile/main` and saved `answers`. Never guess. Open-ended questions (projects, hardest problem, why this company) get a draft from the resume, LinkedIn and profile for the user to approve, as "Written answers" in `answer-preparer` says; an approved draft is a saved answer from then on.
2. If every required question passed the gate, fill them, run the `safety` gate for `submit_application` with `hunt_authorized` true, submit once, and read the page back for the sent or answered state.
3. If any required question has no saved answer, do not submit a partial set. Follow `record-answers`: write the question as a pending answer for the user (with a draft for written answers) and leave the item for the next run; it is submitted once every required answer is approved. A question that asks for a document, a call slot, a test link, a password, a code or a CAPTCHA is the user's: write a hand-off through `handoff-to-user` with the page link.
4. Never message the recruiter beyond the questions asked, never accept terms or attest anything for the user, never change the application itself.

## Record

- Write the result on the matching `applications/{id}` doc: `recruiterQuestions: {status: answered|waiting_on_you|handed_off, answeredAt, questions: N, pending: [question]}` (read first, pass `ifVersion`). Create the application doc if the panel has none for that job, with `status: "applied"`, `source: "platform"`, `tailor: {decision: "not_possible", why: "applied before this run; the resume sent is not known"}` and no `runId`.
- Return `{platform, found, answered, waiting_on_you, handed_off, items: [{company, role, status}]}` so the orchestrator adds `questionnaires: {found, answered, waitingOnYou}` to the `runs` doc and puts the waiting items in the report.

## Rules

- Answers come only from the profile and saved answers; estimates are flagged in the report.
- One failing item never stops the lane.
- No CAPTCHA, password or code is ever typed or solved.

## Browser tabs

Close each tab you open as soon as you are done with it, and only your own. Keep one that waits on the user, and open a new tab for your next job ("Close the tabs you opened" in `browser-fallback`).
