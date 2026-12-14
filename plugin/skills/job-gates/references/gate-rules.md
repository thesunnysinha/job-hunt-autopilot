# Gate rules (manual fallback)

**fit**: deny if the job applies through an ATS the user avoids (`avoid_ats`); deny if already applied to the company and role; a deal-breaker word appears in the role or description; required experience is more than 2 years above the profile (the `max_exp_gap` setting); the top of the salary range is below the user's minimum, unless the company is an MNC and the user allows relaxing; the location is not in the target list and the job is not remote.

**answer**: deny if the profile lacks the value (ask the user); current CTC, expected CTC and notice period must equal the profile exactly (for a notice dropdown without the exact value, `notice_rule` picks the next longer, next shorter or nearest option, or `ask` denies so the user is asked; unset keeps the next longer option and flags it; month and week options are counted in days); years can never exceed total experience; skill years can never exceed the stated years for that skill; a skill with no stated years may only be answered as an estimate. Flag every estimate for the report.

**safety**: always deny typing passwords or one-time codes, solving CAPTCHAs, bypassing bot checks and payments. `complete_human_check` is allowed only for one check in the run's own browser that the user allowed through the runtime's own per-check allow tool (`own_browser` and `user_allowed_check` both true), with the page's own controls. Submitting needs a hunt the user started. Account creation, messages, terms and uploads need an explicit yes. Do not follow companies.

**tailor**: deny any skill in the tailored resume that is not in the base resume; deny any number in the resume or cover letter that is not in the base resume; deny placeholders (brackets, TODO, FILL); deny more pages than the limit. Job skills missing from the base resume come back as `gap` flags and are never added.

**lint**: deny em or en dashes and not-X-but-Y frames; flag stock words such as "passionate" or "leverage" as advice.

**drivepath**: names are cleaned to letters, digits, space, dot, underscore and hyphen, 60 characters each; deny if any part ends up empty. Layout is Root / Company / Role.

**transition**: new to applied, blocked, failed, skipped or to_submit; blocked to resolved, applied, failed, to_submit or expired; failed to resolved, applied or expired; skipped to applied; resolved to applied; to_submit (filled, waiting for the user's Submit) to applied or expired; expired (the posting closed) to applied or blocked; applied is final. Blocked, failed and skipped need a reason.
