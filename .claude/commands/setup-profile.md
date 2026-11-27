---
description: One-time setup — build profile/ from your resumes and contact details
argument-hint: <path to one-page golden resume> <path to master resume>
---

Set up the private candidate profile from:

$ARGUMENTS

1. If `profile/` doesn't exist, run `python tools/jobapplier.py init` (creates it from the example, enables the
   privacy hook). `profile/` is git-ignored. Copy the two resumes in as `profile/golden_resume.<ext>` and
   `profile/master_resume.<ext>`.
2. Ask for anything missing for `profile/contact.yaml` (see `examples/profile.example/contact.yaml` for the
   fields): phone, email, LinkedIn, GitHub, location, work authorization, accepted work modes, allowed titles.
3. Transcribe the golden one-pager into `profile/base_resume.yaml` (schema in `tools/render.py`) — exact
   wording, dates and numbers. Where the master resume has more detail, keep it for `profile/projects/` and the
   skills inventory, not the base resume.
4. Build `profile/skills_inventory.yaml` from both resumes (format in `prompts/00_project_profiler.md`).
5. Create one `profile/projects/<slug>.md` per role/research project from the resumes.
6. Run `python tools/render.py base` and check the output looks like the golden resume, on one page.
7. Enable the privacy hook: `git config core.hooksPath .githooks`.
8. Suggest which GitHub repos / folders to run `/add-project` on next.
