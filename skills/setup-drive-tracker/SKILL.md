---
name: setup-drive-tracker
description: One-time setup of the Google Drive folder and Google Sheet tracker for applications and tailored resumes. Use when the user says "track jobs in a sheet", "save resumes to Drive", "set up the tracker", or when run-pipeline finds no tracker ids.
---

# Drive and Sheet tracker setup

1. Check the Google Drive connector is available. If not, tell the user to connect it and stop; the rest of the hunt works without it (`tailorResume` and `trackerEnabled` stay false).
2. Ask which Drive folder name to use (default `Job Hunt`). Create it with `create_file` (mime `application/vnd.google-apps.folder`) unless one with that title already exists under My Drive; reuse it.
3. Create the tracker sheet inside that folder with `create_file`, `contentMimeType` `text/csv`, `textContent` set to the header row `Key,Date,Company,Role,Platform,Status,Link,Resume file,Cover letter file,Drive folder,Notes`, title `Job Applications`. Drive converts it to a Google Sheet. Read it back to confirm.
4. Ask for the base resume: a Drive file id or link, or upload it to the folder with `create_file` (keep PDF or DOCX unconverted). Ask the page limit and preferred output format.
5. Check whether Google Sheets editing tools exist in this session. Record the result as `trackerMode`: `sheets` if they do, `snapshot` if not. If not, tell the user once that live row updates need the Google Sheets connector turned on, and that until then each run saves a dated snapshot sheet.
6. Save to the control panel `profile/main` (read first, write with `ifVersion`): `driveRootId`, `trackerSheetId`, `baseResumeFileId`, `resumeMaxPages`, `resumeFormat`, `trackerEnabled` true, `tailorResume` (ask: always, only when the job needs it, or never), `baseResumeVersion` (`{version, name, fileId, checkedAt}`, version is the Drive `md5Checksum`, or `modifiedTime` for a Google Doc; uploads without asking are allowed only when the user presses Allow uploads of this resume on the panel, which saves `uploadApproval` for that version), `maxRetries` (default 3, allowed 1 to 10).

Never trash, share or move existing files. Link the folder and sheet by title in the reply.
