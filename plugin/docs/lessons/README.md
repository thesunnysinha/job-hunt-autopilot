# Lessons

## Test hosted authentication from the real runner

The Site deployed successfully and rejected anonymous requests. An authenticated request from Python's default HTTP client still failed at the hosting edge. The same request worked with curl. The runner now uses curl and passes credentials through stdin. Verify the deployed read and write path with the actual runner before relying on a scheduled job.

## Check the empty dashboard at panel width

The first dashboard preview looked different in a narrow desktop panel. The horizontal navigation hid sections off-screen, and zero-value cards pushed setup out of view. A section picker and setup shortcuts made the first run easier to find. Check the populated view too, since that's where charts, filters, and run history matter.

## A passing test suite leaves room for real workflow checks

The local tests covered authorization, imports, revision conflicts, and duplicate claims. They did not prove that a scheduled desktop task can use a signed-in job board. Keep the signed-in pilot and the scheduled dry run visible in the release checklist.
