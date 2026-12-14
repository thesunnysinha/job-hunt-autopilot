# Decisions

## 001. Share the dashboard template across hosts

Claude continues to use its Artifact. Codex builds the same dashboard template with a Site adapter and D1 storage. Layout fixes benefit both hosts, while installation, authentication, browser behavior, and scheduling stay with the platform that runs them.

## 002. Import records without syncing the two panels

The Codex Site can import a versioned snapshot from Claude. Imports add missing records and leave destination edits alone. Workflow state that could trigger a duplicate application or email is excluded or reset during import. Each panel remains the source of truth for its own run history.

## 003. Ship Codex as a dry-run preview

The release review found that the mail guard checked the approved body without binding it to the recipient or original message. The runner could also write the schedule mode that the workflow treated as owner consent. Version 0.21.0 limits Codex to dry runs. The Site rejects live schedule modes, and the Codex mail guard blocks sends, forwards, and replies. Claude keeps its existing workflow.
