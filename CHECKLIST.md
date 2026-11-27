# Build checklist

Tick `[x]` only when an item is on disk and its tests pass. Resume from the first unchecked item.

## Built (2026-11-26)
- [x] Repo scaffold, `.gitignore` (profile/, jobs/), venv, `requirements.txt`
- [x] Privacy: `.githooks/pre-commit` → `tools/privacy_guard.py` (blocks profile/, jobs/, contact strings; fails closed)
- [x] Stage prompts `prompts/00–07` + `prompts/rules/` (truthfulness, resume, cover letter)
- [x] Tools: `render.py` (DOCX→PDF via Word, auto-fit to one page), `ats_check.py`, `fit_score.py`,
      `new_job_folder.py`, `tracker_db.py`, `tracker.py` + `tracker.html`
- [x] Slash commands: `/setup-profile`, `/add-project`, `/new-job`, `/revise`, `/tracker`
- [x] README, CLAUDE.md, fictional `examples/profile.example/`
- [x] Tests (`tests/test_tools.py`)

## Universal setup + API mode (2026-11-27)
- [x] `config.yaml` (+ git-ignored `config.local.yaml`): gate, resume limits, render, tracker (title, statuses,
      cards, linked files, port), paths, LLM providers. Tools read it via `common.setting()`.
- [x] Tracker page fully config-driven (title, statuses, summary cards, gate colouring); folders auto-register from jd.md
- [x] API mode: `tools/llm.py` (Anthropic incl. web search, OpenAI-compatible, mock) + `tools/jobapplier.py`
      (`init`, `doctor`, `new-job`); offline tests with MockLLM
- [x] Docs: README (both modes), AGENTS.md (any agent), CLAUDE.md → AGENTS.md, `.env.example`, `config.local.example.yaml`

## Next  (24 tests passing as of 2026-11-27)
- [x] Git safe.directory exception added; hook enabled (`core.hooksPath .githooks`); `privacy_guard.py --all` passes
- [ ] First real `/new-job` dry run; tune prompts from the user's feedback
- [ ] Push to GitHub (after `privacy_guard.py --all` passes)
- [ ] First real API-mode run with a key; tune prompts for non-agent models
