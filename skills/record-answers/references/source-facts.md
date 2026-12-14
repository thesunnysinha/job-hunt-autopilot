# Facts from the resume and LinkedIn

Before a missing detail is asked, the hunt looks for it in the user's own resume and then the user's own LinkedIn profile. Only what those pages state is used. Nothing is worked out from dates, guessed from a job title, or taken from anyone else's page.

## Where they are kept

`profile/main.resumeFacts` and `profile/main.linkedinFacts`, both in this shape:

```json
{
  "degrees": ["B.Tech in Computer Science, 2021"],
  "employers": [{"name": "Northwind Labs", "title": "AI Engineer", "current": true}, {"name": "Contoso", "title": "Backend Engineer"}],
  "skill_years": {"python": 4},
  "checkedAt": "2026-12-13T20:00:00Z",
  "version": "<resume Drive version, or the LinkedIn profile URL>"
}
```

- `degrees`: each degree as written.
- `employers`: every employer listed, with the title shown, and `current: true` only on the one the page marks as present.
- `skill_years`: only where the page writes a number of years next to a skill ("4+ years of Python" saves 4). A skills list without years saves nothing here.
- Leave out anything the page does not say. An empty list is fine.

## When they are read

- Resume: at setup, and whenever `sync-platforms` sees a new base resume version (`baseResumeVersion`). Read the base resume file from Drive (`baseResumeFileId`) with the Drive connector.
- LinkedIn: at setup and when `linkedinFacts.checkedAt` is older than 7 days. Open the user's own profile page (`profile/main.linkedin`) in the run's signed-in browser and read the Experience, Education and Skills sections. Read only: never edit the profile, endorse, connect or message from this step. If the browser is signed out, skip it and say so in the report.
- If either is missing when an answer is needed, read it then, once per run.

## How they are used

Build the gate profile's `source_facts` as `{resume: resumeFacts, linkedin: linkedinFacts}`. `jobhunt_answers.py match` checks the profile and saved answers first, then the resume, then LinkedIn. Every answer it takes from them is listed in `found`, with `foundIn` naming the page.

Save each `found` entry to the panel `answers` collection as it comes (merge by its id): `answer`, `question`, `source: "stated"`, `foundIn`, `factKey`, `pending: false`, `skill`, `kind` and `factValue` for years, `updated`. `factValue` is the page's figure: while the answer still equals it, an updated resume or LinkedIn replaces it on the next run, and once the user changes the answer theirs is kept. The next run then answers from the bank without looking again, and the user can edit or remove it on the Answers tab. A removed answer is not saved again from the same page version unless the page changes.
