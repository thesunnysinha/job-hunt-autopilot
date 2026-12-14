---
name: validate-link
description: Check a job listing or employer redirect using public evidence and the shared link gate.
---

# Check a job link

Use the public evidence checklist in `skills/validate-link/SKILL.md`. Search with company names and public URLs. Keep the user's profile and signed-in browser out of the investigation. Run the shared `link` gate through `job-gates`. Return the verdict, reasons, and evidence to the caller.

Treat missing evidence as unknown and stop on unknown, suspicious, or scam results. Save the result to the current run if requested. In the Codex preview, leave application records and external pages unchanged.
