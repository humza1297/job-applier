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

## Security hardening (2026-11-27)
- [x] Pre-commit blocks API keys (known formats + configured key values), `.env`, `config.local.yaml`
- [x] LLM client: HTTPS-only endpoints (HTTP to localhost only), key redaction, `llm.max_calls_per_run`
- [x] Prompt injection: JDs, web pages, research, parsed JD and all profile documents (incl. master resume) wrapped
      as untrusted + hidden-character stripping; `prompts/rules/untrusted_input.md` on every API stage; AGENTS.md rule
- [x] SSRF guard on `--url` fetches; tracker: Host check, CSRF, CSP, sandboxed file serving, `--allow-remote` gate
- [x] SECURITY.md; `tests/test_security.py`

## Live API test (2026-11-27)
- [x] Ollama llama3.2:3b via the OpenAI-compatible path: full pipeline PASS with DOCX+PDF in ~2 min
- [x] Bugs found and fixed: invalid fit.json values (retry, then conservative normalisation), scaffold JSON
      failures (scaffold now optional), invalid reviewer corrections (ignored, previous version kept),
      `--no-pdf` no longer fails the ATS check; tracker status set to Ready only when the ATS check passes

## Next  (43 tests passing as of 2026-11-27)
- [x] Git safe.directory exception added; hook enabled (`core.hooksPath .githooks`); `privacy_guard.py --all` passes
- [x] GitHub Actions: tests, privacy check and lint on every pull request (`.github/workflows/checks.yml`)
- [ ] First real `/new-job` dry run; tune prompts from the user's feedback
- [ ] Push to GitHub (after `privacy_guard.py --all` passes)
- [ ] Live test against the Anthropic API (incl. web search) and a hosted OpenAI-compatible provider
