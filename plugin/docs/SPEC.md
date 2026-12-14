# Job Hunt Autopilot spec

Job Hunt Autopilot helps job seekers prepare applications using their saved profile and track each application, screening answer, and blocker in a private Control Panel.

## What each host supports

| Host | Control Panel | Run behavior |
| --- | --- | --- |
| Claude desktop | Private Artifact and its database | Runs the existing workflow across enabled boards. It can submit applications during an authorized hunt and reports confirmed outcomes. |
| Codex desktop | Owner-private ChatGPT Site backed by D1 | Runs the shared staged or serial workflow through Codex tools and the Site. A pilot reviews at most one match and stops before submission. A live hunt requires authorization, and only the Site owner can enable live scheduled runs. The user handles the final account-creation step. Gmail replies require an exact, one-use Site approval. |

Both hosts use the same dashboard template and Python validation gates. The user can manage their profile, answers, platforms, and job queue in the panel. Each host records its own runs and application history.

## Workflow requirements

- Read the saved profile and screening answers before preparing an application. Route missing or denied answers to the user.
- Hand off login, passwords, verification codes, CAPTCHAs, and payment requests. Keep credentials and personal data out of the repository.
- Treat confirmation from the job board as evidence of submission. An ambiguous result needs verification before a retry.
- Let the owner create queue entries and approve drafts. Codex runner credentials cover run records and updates allowed by the Site API.
- Keep the Site private. Browser sessions authenticate through ChatGPT Sites. The local runner uses a Site access token and a separate runner key.

## Data and compatibility

Claude and Codex store records separately. Codex supports a one-time import of a versioned Claude snapshot. The import previews counts, preserves IDs and timestamps, and adds missing records. Identical records are skipped and conflicts preserve the destination copy. Imported schedules start disabled, approved drafts return to proposed, and active claims, credentials, and verification codes are excluded.

The Site requires a record revision for updates and uses atomic creation for claims. A stale update returns a conflict so the caller can re-read the record before retrying.

## Verification

- Run the Python tests, the repository validator, and the Site Worker tests described in [Codex setup](CODEX.md).
- Check both the narrow and wide dashboard layouts. Confirm the Claude Artifact still loads through its existing setup flow.
- Before relying on Codex recurring runs, verify a signed-in pilot on an enabled board stops before submission and a scheduled desktop dry run writes its result with the Site tab closed.
- Test the boards and the Gmail, Drive, and Sheets connectors in the local Codex workspace. Verify that application claims and email approvals cannot be reused and that the Site refuses live mode changes from the runner.

See [Architecture](ARCHITECTURE.md), [Decisions](decisions/), and [Lessons](lessons/).
