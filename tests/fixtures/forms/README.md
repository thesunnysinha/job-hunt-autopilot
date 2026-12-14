# Saved forms for offline replay

Hand-written pages that copy the structure of real application forms (how labels, chips, listboxes and chat
questions are marked up), not their content. They hold no real person's data: the profile in `profile.json`
is a sample with `@example.com` addresses.

`tests/test_form_replay.py` runs each `*.html` through `plugin/scripts/jobhunt_formscan.py replay` with `profile.json`
and compares the result with `<name>.expected.json`. After an intended change, regenerate the expected files with
`JOBHUNT_UPDATE_GOLDEN=1 python3 -m pytest -q tests/test_form_replay.py` and read the diff before committing.

To add a case from a form that went wrong on a run: save the page as HTML before anything is typed, remove
names, emails, phone numbers, salaries and anything else personal, keep only the form, and add it here.
