# job-applier

**Read `AGENTS.md` first.** It holds the rules, workflows and code map for every agent, including you.

Claude Code specifics:
- **Slash commands:** `/setup-profile`, `/add-project`, `/new-job`, `/revise` and `/tracker`. They live in
  `.claude/commands/`.
- **Research:** in `/new-job`, run web searches in parallel and keep the user posted with one line per stage.
- **Python:** `.venv\Scripts\python` on Windows. Tests: `.venv\Scripts\python -m pytest -q`.
- **Progress:** `CHECKLIST.md`. Tick items as they land.
