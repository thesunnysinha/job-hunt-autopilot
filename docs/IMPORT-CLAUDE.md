# Import Claude dashboard data into Codex

Import is optional. Use it if you want to copy existing Claude data into an already connected Codex Site.

In a Claude chat with read access to the Artifact, ask Claude to read the collections in `skills/setup-dashboard/SKILL.md` and write a local JSON snapshot with this shape:

```json
{"version":1,"records":[{"collection":"profile","id":"main","data":{}}]}
```

Export each document's original ID and data. Include all pages. Omit claims, verification codes and credentials. Leave the original Artifact untouched. Open the private Site, choose **Import Claude data**, then select the snapshot. Review the count of new, identical, and conflicting records before choosing **Import new records**. Existing records take precedence. Imported schedules start disabled, and previously approved drafts return to proposed. Keep the snapshot outside version control.
