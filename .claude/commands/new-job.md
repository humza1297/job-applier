---
description: Tailor a full application pack (research, fit gate, resume, project pitch, cover letter) for one job description
argument-hint: <paste the job description, or a URL, or a path to a .txt/.md file>
---

Run the application pipeline for this job. Input:

$ARGUMENTS

Use `.venv\Scripts\python` (or `.venv/bin/python`) for every tool. Follow each stage's prompt file exactly; read
`prompts/rules/truthfulness.md` once at the start. Keep the user posted with one short line per stage.

1. **Intake.** If the input is a URL, fetch the posting; if a path, read it. Identify company, role, location
   and posting URL. Run `python tools/new_job_folder.py --company "<company>" --role "<role>" --location "<loc>"
   --url "<url>"`, then paste the JD verbatim under "Job description" in the new folder's `jd.md`.
2. **Parse** → `prompts/01_jd_parser.md` → `jd.json`.
3. **Research** → `prompts/02_company_research.md` → `company_research.md` (use web search; run searches in
   parallel).
4. **Fit gate** → `prompts/03_fit_scorer.md` → `fit.json`, `python tools/fit_score.py <job>`, `fit_report.md`.
   **If the score is below 90% or there's a hard blocker, STOP here.** Show the score, a side-by-side of what
   the JD requires vs what the profile has, and the blockers. Ask whether to continue or mark the job Skipped.
5. **Resume** → `prompts/04_resume_tailor.md` → `resume.yaml`, render, `tailoring_notes.md`.
6. **Project pitch** → `prompts/05_project_proposal.md` → `project_proposal.md` + `project_scaffold/`
   (run the scaffold's smoke test once).
7. **Cover letter** → `prompts/06_cover_letter.md` → `cover_letter.md`, render.
8. **Review** → `prompts/07_ats_reviewer.md` → fix until clean → `ats_report.md`; tracker status `Ready`.
9. **Finish** with: fit score, title used, anchor role, top 3 keywords placed, gaps honestly omitted, the
   project idea in one line, and links to `resume.pdf`, `cover_letter.pdf`, `project_proposal.md`. Remind the
   user to tick "Applied" in the tracker (`python tools/tracker.py`) once they submit.
