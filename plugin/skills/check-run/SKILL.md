---
name: check-run
description: Checks, independently, that a hunt run really did everything it should and records pass, warn or fail on the run. Use at the end of every run-pipeline run, or when the user says "did the run work", "check the last run", "why was nothing sent" or "run health".
---

# Check the run at the end

Every run ends here, scheduled or manual, even a run that stopped early. A run that says `done` is not proof it worked: a run can last seconds and leave no log, and approved replies can sit unsent for a day with only a note.

## Steps

1. Start the `run-checker` agent with the panel slug, the run id and `final: true` when it is the run's own last step (a run still marked running then fails `run_complete` and is closed as `aborted`, because it stopped before writing its end; the panel warns about it and says when it saved nothing), and `unfinished` with the reason when the runner knows the run did not finish (that closes it as `aborted` with the same warning even when recording already marked it done). A run stopped on purpose is marked `skipped` first, and a run that wrote no `runs` doc is not checked. It reads the panel, the scheduled task and Drive link sharing (read only), then runs `scripts/jobhunt_runcheck.py check`.
2. The checks, each pass, warn or fail:
   - `run_complete`: finished, plausible length, not stuck running.
   - `queue_first` and `queue_closed`: every queued link added before the run (pending, or sent back with `routeTo`) was taken, or carries this run's reason for waiting; none is left in progress. A link routed to a platform that is signed in is not listed for the user.
   - `lane_ran`, `lane_times`, `lane_failed`, `lane_totals`, `mode_matches`: every enabled, logged-in platform has a lane with times, totals add up, and the recorded mode matches the real overlap of lane times.
   - `sync_ran`, `sync_fresh`: sync ran this run and every platform was checked after the run started.
   - `mail_checked`, `reply_sent`: mail was read, and every approved reply was sent or has a recorded reason. A reply approved before this run and still unsent is a `fail`.
   - `applied_verified`, `tracker_logged`: applied jobs have verifier evidence and a tracker row.
   - `tailoring_recorded`: with `tailorResume` `needed` or `always`, every job this run applied to says `tailor: {decision, why}`, a `tailored` one has its saved file (`resumeFile`), and `always` has no `not_needed`. Otherwise `fail`. A snapshot without a profile is a finding too.
   - `applied_recorded`: the run and lane `applied` totals are not higher than the applications carrying this run id.
   - `referral_contacts`: information only, never changes the status. Referrals are on (`referralMode` not `off`) and `contactsSaved` is 0, so the user is told to add the people who can refer them.
   - `explore_ran`: the crawler ran when it is on.
   - `schedule_alive`: the scheduled task exists, is enabled and has a next run.
3. The agent writes `check` on the run doc. A `fail` on a `done` run sets its status to `needs_attention`.
4. The final report leads with the check: status, then each fail and warn with its fix. Items for the user come first and say the exact action (for a private resume link: in Drive set it to "Anyone with the link: Viewer").

## Rules

- Read only except the run's own `check` field and its status: `needs_attention` for a failed `done` run, `done` again after a clean recheck, or `aborted` (with its reason) for a run that did not finish. A run stopped on purpose is marked `skipped` by its own runner, never by the check.
- Never change Drive sharing, send mail, or approve anything to clear a finding.
- A missing record is a finding. Do not infer a pass.
- When the same fail appears on two runs in a row, say so, and add one line to hunt memory through the memory gate.
