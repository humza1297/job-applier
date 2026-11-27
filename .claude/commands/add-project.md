---
description: Profile a GitHub repo or a local project folder into profile/projects/ (asks you questions)
argument-hint: <github url | local folder path> [notes]
---

Profile this project for the candidate's evidence base:

$ARGUMENTS

Follow `prompts/00_project_profiler.md` and `prompts/rules/truthfulness.md`.
- GitHub: use `gh repo view`, `gh api` (tree, README, languages, commits by the candidate) or clone into the
  scratchpad (not into this repo). Local folder: read it in place; never copy its files into this repo.
- Ask your questions (≤ 6) in one message and wait for the answers before writing. Record answers in
  `profile/qa_log.md`.
- Write `profile/projects/<slug>.md` and update `profile/skills_inventory.yaml`.
- Finish with a 3-line summary of what was added and which skills gained evidence.
