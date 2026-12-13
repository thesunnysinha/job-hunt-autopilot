# Third-party notices

Parts of Job Hunt Autopilot are adapted from the MIT-licensed projects below. Nothing was copied verbatim except where noted; each file that uses one of them names its source at the top.

| Project | Copyright | Used in |
|---|---|---|
| [AIHawk](https://github.com/feder-cr/Jobs_Applier_AI_Agent_AIHawk) | Copyright (c) 2026 feder-cr | `scripts/jobhunt_live.py` (closed-job signals per ATS), `skills/apply-job-boards/references/platforms/*.md` (ATS form notes) |
| [career-ops](https://github.com/career-ops-hq/career-ops) | Copyright (c) 2026 Santiago Fernández de Valderrama | `scripts/jobhunt_feeds.py` (public ATS endpoints and response shapes), `scripts/jobhunt_posting.py` (hidden-text and instruction patterns) |
| [ai-job-search](https://github.com/MadsLorentzen/ai-job-search) | Copyright its authors (MIT, as stated in career-ops' port) | `scripts/jobhunt_posting.py`, through career-ops' `posting-guard.mjs` |
| [Auto_job_applier_linkedIn](https://github.com/GodsScion/Auto_job_applier_linkedIn) | Copyright (c) 2024-2026 Sai Vignesh Golla | `scripts/jobhunt/questions.py` (copied from `runAiBot.py`: the whole-word matcher and the total-experience and skill-qualifier term lists; the total-versus-skill test there is our own, built from its idea; licence text kept in the file) |
| [JobApplyAgent](https://github.com/shankswhite/JobApplyAgent) | Copyright (c) 2026 Levon Zhao (auto-fill engine, JobApplyAgent fork); Copyright (c) 2026 Santiago Fernández de Valderrama (career-ops upstream) | `scripts/jobhunt_answers.py` (answer matching), `skills/apply-job-boards/references/extract-fields.js` (form field reader) |

Each project is distributed under the MIT License:

```
MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
