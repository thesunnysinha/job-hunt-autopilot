---
name: tailor-resume
description: Tailor a resume to a job in Codex using only facts in the user's base resume.
---

# Tailor a resume

Read the user's base resume and the job description. Use the fact and gap rules in `skills/tailor-resume/SKILL.md`. Apply `humanize-text`, run the shared `lint` and `tailor` gates through `job-gates`, and fix any denied text before returning a draft. If the resume or a fact is missing, ask the user. Return the draft and the gaps. Leave uploads and external writes to the user.
