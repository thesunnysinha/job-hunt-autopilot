---
name: job-gates
description: Runs the typed gates that decide whether to apply, whether an answer is allowed, whether an action is safe, and whether a status change is valid. Use before applying to a job, before entering a screening answer, before a sensitive action, and before writing an application status.
user-invocable: false
---

# Gates

Seven typed checks written with Pydantic live in `${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py`. Each reads JSON on stdin and prints a Decision: `{allow, reasons, flags}`. Exit code 0 = allow, 3 = deny, 2 = invalid input. Invalid input counts as deny. Never override a deny; follow the reason (skip, ask the user, or hand off).

Run with: `echo '<json>' | python3 ${CLAUDE_PLUGIN_ROOT}/scripts/jobhunt_gates.py <gate>`. Python 3.10+ and `pip install pydantic` are needed. If they are missing, tell the user once and apply the same rules by hand from `references/gate-rules.md`.

## When to call which gate

| Gate | Call it | Input |
|---|---|---|
| `fit` | before opening Apply on a job | `profile`, `job`, `applied` (list of `company|role` keys in lowercase from the panel), optional `applied_listings` (listing ids already applied to, with the job's `listing_id` from `jobhunt_match.py`; the same listing is always denied, and a second opening with the same title is allowed only for a user-queued job with a new listing id, with a flag), optional `user_queued` and `profile.quick_apply_only` (from `quickApplyOnly`; with it on, the job's `apply_mode` must be `quick`, `easy` or `one_click`, otherwise it is denied) (true for jobs from the panel queue: location, experience and pay become `flags`, hard denies stay) |
| `answer` | before typing any screening answer | `profile`, `proposal` (question, kind, topic, skill, value, source) |
| `safety` | before submit, account creation, messages, uploads, terms, follow, or anything near passwords and CAPTCHAs | `action` (adds `leave_platform`, `edit_platform_profile` with `field` and `auto_fix_profiles`), `hunt_authorized`, `user_approved`, `quick_apply_only`, `user_queued`; for `upload_file` also `file_version`, `approved_version` and `tailor_allowed`: a panel approval covers only the resume version the user allowed; `base_version` is `profile.baseResumeVersion.version` and `file_kind` is `resume` or `cover_letter`; `always_allowed` is true only when profile `alwaysAllow.<action>` is set, which only the user's Always allow button on the panel writes, and it counts for `upload_file` (only a resume made from the current base resume, never a cover letter, never with `tailor_allowed` false) and `follow_company`, never for sends, accounts, terms or hard stops |
| `tailor` | before saving a tailored resume or cover letter | `base_resume_text`, `tailored_resume_text`, skills lists, `cover_letter_text`, `pages`, `max_pages` |
| `lint` | after humanizing any text | `text` |
| `drivepath` | before creating Drive folders or files | `root`, `company`, `role`, `candidate` |
| `transition` | before writing an application status to the panel | `current`, `new`, `reason`; for `blocked` or `failed` also `company`, `role`, `kind`, `url`, `next_step`, `quick_apply_only`, `user_queued` |
| `referral` | before moving a `referrals` job record to a new state (see `referrals`) | `current`, `new`, `outcome`, `given_by`, `user_said`, `live_verdict`, `followups_done`, `all_declined`, `close_risk`, `asked_count` |
| `referral_send` | before sending an approved referral email or LinkedIn message | `kind`, `channel`, `draft_status`, `approved_body`, `send_body`, `saved_address`, `to`, `cc`, `sent_kinds`, `job_state`, `is_referrer`, `hours_since_last`, `followup_hours`, `max_followups`, `connection`, `sent_today`, `daily_cap` |
| `outreach_send` | before sending an approved connection request, LinkedIn message or email to a recruiter found through a hiring post (see `jobhunt_outreach.py`) | `kind` (`connect`, `message`, `email`), `draft_status`, `approved_body`, `approved_kind` and `approved_to` (the outreach doc's `approvedBody`, `approvedKind` and `approvedTo`, which only the panel writes: the text, the kind and the address or profile the user approved), `send_body`, `to`, `cc`, `saved_profile`, `saved_address`, `address_source` (`post` or `profile`), `source_text` (the text the address was read from), `sent_kinds`, `already_contacted`, `mailbox_used` (email: another outreach record already wrote to this address), `connection`, `sent_today`, `daily_cap` |

## Building the inputs

- `profile`: map the panel's `profile/main` fields. `total_exp` and the CTC fields are numbers in LPA. Put per-skill years into `skill_years` (lowercase keys) from `jobhunt_answers.py match` output `skill_years`, which already joins the profile, saved answers and years written in the resume or LinkedIn. Copy deal-breakers and locations as lists. Map `aiExp` to `ai_exp` (leave it out when unset). Map `yearRounding` to `year_rounding` (`exact` when unset). Map `noticeOptionRule` to `notice_rule` (`longer`, `shorter`, `nearest` or `ask`; leave it out when unset or `unset`). Saved `answers` with a non-empty `answer` and `pending` not true go into `facts`.
- `source` on an answer is `stated` only if the number comes from the profile or a saved stated answer. Any judgment call is `estimate`; the gate flags it so the report says so.
- `hunt_authorized` is true only when the user started or scheduled the hunt. `user_approved` is true only for an explicit yes in chat.
- Save a denied job as `skipped` with the gate's reason, so it is not re-checked next run.

## Limits

The gates enforce rules only when this skill is followed. They are not a sandbox. The safety gate always denies typing passwords or codes, solving CAPTCHAs and bypassing bot checks, even with approval. The one exception is `complete_human_check`, for a single check the user allowed through the runtime's own allow tool (see `handoff-to-user/references/human-checks.md`).
