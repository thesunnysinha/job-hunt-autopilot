---
name: report-blocker
description: Record why a Codex dry run stopped and what the user needs to do next.
---

# Record a blocked dry run

Tell the user which board and listing were involved, the public link if verified, and what would unblock the dry run. If a run record exists, patch that run with the blocker, failed status, completion time, and `applied: 0` using its current revision. Keep the blocker description free of secrets and personal details. Leave the job's application status and claims as they were. If no run exists or the Site can't be reached, report the blocker in chat.
