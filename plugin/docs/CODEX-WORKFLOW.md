# Run the shared job hunt on Codex

Use this guide with the matching playbook under `skills/` or `agents/`. The playbook supplies job-hunt rules and record shapes. These instructions select the Codex tools and override host-specific steps. Work in the `plugin` folder of a trusted local checkout; paths here are relative to it. Claude and Codex each have their own dashboard and history.

## Control Panel and gates

- Read and write only the configured private Codex Site. Run `python scripts/jobhunt_site.py list COLLECTION` or `get COLLECTION ID`. Filter and sort listed records locally. Create with `create COLLECTION ID`. Patch with `patch COLLECTION ID REVISION` and pass JSON on stdin. The Site returns a revision. On a conflict, read the current revision and preserve the owner's fields. An atomic claim conflict means do not submit.
- Use `python scripts/codex_gate.py <gate>` and `python scripts/jobhunt_workflow.py <command>` from the plugin folder. Preserve the shared gate inputs and workflow evidence. An invalid input or a gate failure is a stop when the action needs the gate.
- The owner adds queue entries and approves replies. The runner may record outcomes. Keep login secrets and verification codes out of Site records. If a code is needed, point the user to the relevant Gmail message without reading or copying the code.
- Use supported Codex Browser or Chrome controls in a signed-in local session. Read the current UI before acting. Job board playbooks describe the expected UI. Skip old direct apply endpoints and page scripts that bypass the visible form. When a browser cannot upload or follow a popup, use a supported browser surface or hand the item to the user. Keep login, CAPTCHA, payment, and unknown redirects as handoffs.

## Run a hunt

A manual run can submit only when the user asks for a live hunt. A discovery request, pilot, or ambiguous request is a dry run. A scheduled live run additionally needs an active Codex local automation and an owner-selected live mode in the Site. If the Site or browser cannot be verified, stop the relevant run or lane and record the blocker.

Follow the shared order: refresh all enabled platforms, check job-related Gmail, read blocker replies, process the owner's queue, then verified email leads, then discovery on enabled boards. Use `run-pipeline` for the ticket stages and `run-platforms` if subagents are unavailable. Use explicit Codex custom agents from the trusted checkout when delegation is available. Codex role names use underscores where the shared Claude role names use hyphens. Keep shared browser actions serial and read-only preparation parallel where allowed. Start and finish a Site run record.

Before each live submission, pass the fit, answer, and safety gates, check application history and the platform's applied state, and create a persistent claim with `python scripts/jobhunt_site.py claim`. Pass the job's company, role, public listing URL and current run ID on stdin. Only the run that created the claim can proceed. If submission may have happened, keep the claim and verify on the board before any further attempt. Record applied only with observed confirmation and transition evidence. For a clear mismatch or a visible blocker, record the reason and continue within the authorized run.

## Connected tools

- Use Codex Gmail for the inbox. Record the Gmail thread ID as the Site record ID and store the original `messageId`, `fromAddress` and `subject` on the inbox item when proposing a reply. Only send the exact approved plain-text reply to that original message and sender. Set the subject to the original subject prefixed with `Re: ` if it does not already have that prefix. Use the Gmail connector's reply message ID, one recipient, and no attachments or extra recipients. The trusted hook consumes the Site approval before the send. On an uncertain result, verify the sent thread before recording a result. A consumed approval stays consumed.
- Use supported Codex Drive and Sheets tools for the user's configured tracker and documents. Reuse the existing folder and sheet IDs. Write only when the user enabled that integration and granted the needed connector access. If a tool is unavailable, record the missing integration and continue with the Site. Never change Drive sharing.
- Use Codex Scheduled for local recurring runs. Create, inspect, update or pause the task with the available scheduling tool. Store the confirmed task ID and settings in `schedule/main`. A missing task is a blocker. The Site records settings and reports. It cannot launch a desktop browser or alter the Codex task itself.

## The dashboard and plugin

Setup reuses the configured private Site or follows [Codex setup](CODEX.md) to connect a new one. Upgrade the Site by redeploying into the same project with the same D1 binding. Keep the database, refresh the schedule prompt where supported, and update `meta/main` after verification. For plugin updates, use the [release installation instructions](https://github.com/thesunnysinha/job-hunt-autopilot#codex). Never ask for records from the Claude Artifact unless the user requests migration.
