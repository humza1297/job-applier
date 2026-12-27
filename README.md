# job-applier

Turn a job description into a tailored, ATS-safe application pack. The pack is built only from evidence in your own
profile; nothing is invented.

For every job it produces:
- **Company research:** product, stack, recent news, and the problems this hire is probably meant to solve.
- **Fit gate:** each requirement is scored against your profile. Below 90% you get a gap report, and the run stops
  until you decide to continue.
- **Resume:** one page, DOCX + PDF, rebuilt per job. The most relevant role gets the most space, and the JD's wording
  is used only where it's true for you.
- **Project pitch + runnable scaffold:** a small project aimed at a real problem the company has.
- **Cover letter:** 150–200 words, specific to the company.
- **Review:** an ATS check and a truthfulness audit before you submit.
- **Tracker:** a local page where you tick "Applied" and see your totals.

You can run it two ways:

| Mode | You need | How it runs |
|---|---|---|
| **Agent mode** | A coding agent: Claude Code, Codex, Cursor, Antigravity, Gemini CLI… | The agent follows the playbooks in `AGENTS.md` / `.claude/commands/`, with live web research |
| **API mode** | An API key: Anthropic, OpenAI, or any OpenAI-compatible API (Gemini, OpenRouter, Ollama…) | `python tools/jobapplier.py new-job --jd jd.txt`, one command, no agent app |

Both modes use the same prompts (`prompts/`), rules (`prompts/rules/`), tools and folder layout.

Your personal data stays local. `profile/`, `jobs/`, `.env` and `config.local.yaml` are git-ignored, and a pre-commit
hook blocks them and your contact details from ever being committed.

---

## 1. Install

```bash
git clone <this repo> job-applier && cd job-applier
python -m venv .venv
# Windows: .venv\Scripts\python   ·   macOS/Linux: .venv/bin/python
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python tools/jobapplier.py init      # creates profile/, .env, config.local.yaml; enables the privacy hook
.venv/Scripts/python tools/jobapplier.py doctor    # checks Python, packages, PDF converter, profile, hook, API key
```

PDFs come from Microsoft Word (through `docx2pdf`) or from LibreOffice. Without either, you get DOCX files only.

## 2. Build your profile (once)

`init` copies a fictional example profile into `profile/`. Replace it with yours.

**With an agent** (recommended):
```
/setup-profile path/to/one-page-resume.pdf path/to/master-resume.pdf
/add-project https://github.com/you/repo        # once per repo or local project folder; it asks you questions
```

**By hand:** edit these files. The format is shown in `examples/profile.example/`.

| File | What |
|---|---|
| `profile/contact.yaml` | Name, phone, email, links, location, work authorization, work modes, allowed titles, `contact_style` |
| `profile/base_resume.yaml` | Your best one-page resume ("golden"), the starting point for every tailored resume |
| `profile/skills_inventory.yaml` | Each skill and the projects that prove it (drives the fit score) |
| `profile/projects/*.md` | One evidence file per role or project |
| `profile/qa_log.md` | Your answers to clarifying questions; these outrank the master resume |
| `profile/master_resume.pdf` | Optional: everything you've ever done |

## 3. Apply to a job

**Agent mode.** Open the repo in your agent and paste the JD:
```
/new-job <paste the job description or a URL>
```
If your agent doesn't support slash commands, say: *"Run the new-job workflow in AGENTS.md on this JD: …"*.

**API mode:**
```bash
.venv/Scripts/python tools/jobapplier.py new-job --jd jd.txt --url https://company.com/careers/role
.venv/Scripts/python tools/jobapplier.py new-job --jd - --provider openai --model gpt-5 < jd.txt
```

| Option | Effect |
|---|---|
| `--force` | Continue past the fit gate |
| `--skip-research` | Skip the research stage |
| `--no-scaffold` | Don't generate the project scaffold |
| `--no-pdf` | DOCX only |

The scaffold is written but never executed. Review it before you run it.

Exit codes: `0` done, `2` stopped at the fit gate, `1` error.

> **Status: API mode is experimental.**
> - **Tested live:** the OpenAI-compatible path against a local Ollama model (`llama3.2:3b`). All seven stages ran end
>   to end and produced DOCX and PDF output, and the ATS check passed.
> - **Not yet tested live:** Anthropic's API (including its web-search research step) and hosted OpenAI-compatible
>   providers (OpenAI, Gemini, OpenRouter).
> - **Small local models aren't good enough for real applications.** A 3B model's fit scores varied from 0% to 90%
>   across runs of the same JD. Use a large model, or agent mode, which is the most tested path.
>
> If you try API mode with another provider, please report what happens.

**Notes for API mode:**
- **Research:** with Anthropic, the research stage uses the web-search tool. With other providers it uses the posting
  page (`--url`) and the model's own knowledge, and marks inferences as such.
- **Privacy:** API mode sends your profile to the provider you choose.

**When the model returns bad output.** API mode never trusts model output blindly. It recovers in the safest
direction, and lists every recovery in the console and in `ats_report.md`:

| Problem | What happens |
|---|---|
| Fit answer uses values other than `full` / `partial` / `none` (or `must` / `nice`) | The model is asked once more, with the exact errors. If it's still wrong, the requirement counts as **none** and the type as **must**, so a confused model can lower your score but never raise it. |
| Project scaffold isn't valid JSON | Asked once more; if it fails again, the scaffold is **skipped** and the run continues. The proposal is still saved. |
| Reviewer's "corrected" resume is invalid or too long | **Ignored**; the previous, already-checked resume is kept. |
| Reviewer's "corrected" cover letter is outside the word range | **Ignored**; the previous letter is kept. |
| Final ATS check fails | The job is **not** marked Ready. The tracker gets a note to fix it first. |
| `--no-pdf` | A missing PDF is a warning, not a failure. |

**Using Ollama (local, no key):** set `provider: openai` in `config.local.yaml`, then under
`llm.providers.openai` set:
- `base_url: http://localhost:11434/v1`
- `model: <a model you have pulled>`
- `token_param: max_tokens`

No API key is needed for `localhost`. Use the largest model your machine can run.

Everything for one job lands in `jobs/<date>_<company>_<role>/`:
`jd.md`, `jd.json`, `company_research.md`, `fit_report.md`, `resume.docx/.pdf`, `cover_letter.docx/.pdf`,
`project_proposal.md`, `project_scaffold/` and `ats_report.md`.

## 4. Track applications

```bash
.venv/Scripts/python tools/tracker.py        # opens http://localhost:8765 (or run /tracker in your agent)
```

- **Data:** rows live in `jobs/applications.csv`. New job folders appear automatically.
- **Updating:** tick **Applied** or change the status, and it's saved instantly.
- **Customizing:** the title, statuses, summary cards, linked files and port all come from `config.yaml → tracker`.
  Edit `config.local.yaml` to change them without touching code.

## Security

See **[SECURITY.md](SECURITY.md)** for the full threat model. In short:
- **API keys:** only in `.env` or environment variables. They're sent only over HTTPS (HTTP only to localhost),
  redacted from errors, and blocked from commits by the pre-commit hook.
- **Prompt injection:**
  - Every JD, web page and profile document, master resume included, is passed to the model as untrusted data
    under explicit injection rules.
  - Hidden characters are stripped first.
  - The truthfulness audit catches injected claims.
- **Web fetching:** pages are fetched only from public `http(s)` addresses (SSRF guard).
- **Tracker:** local-only, with DNS-rebinding and CSRF protection. It never runs scripts from job files.
- **Cost cap:** `llm.max_calls_per_run` limits API calls per run. Also set a spend limit with your provider.

## Configuration

`config.yaml` holds every setting. Put personal overrides in `config.local.yaml` (git-ignored, same keys); see
`config.local.example.yaml`.

| Section | Controls |
|---|---|
| `paths` | Where `profile/` and `jobs/` live |
| `gate` | Fit threshold (default 90), must/nice weights, credit for partial matches |
| `resume` | Summary sentence/word limits, page limit, section titles, headings the ATS check looks for |
| `cover_letter` | Word range |
| `render` | Font, page size, the font/margin steps used to fit one page |
| `tracker` | Title, statuses, summary cards, linked files, host and port |
| `llm` | API-mode provider, model, base URL, API-key environment variable, web search |

**Other providers:** use `provider: openai` with a different `base_url`:
- Gemini: `https://generativelanguage.googleapis.com/v1beta/openai`
- OpenRouter: `https://openrouter.ai/api/v1`
- Ollama: `http://localhost:11434/v1`

**Contact line:** `contact_style: labels` in `contact.yaml` shows `phone | Email | LinkedIn | GitHub` as hyperlinks.
`full` (the default) shows the addresses themselves, which is the safest choice for older ATS systems.

## How it works

| Stage | Prompt | Tool | Output |
|---|---|---|---|
| Parse JD | `01_jd_parser.md` | | `jd.json` (must-have / nice-to-have / keywords / eligibility) |
| Research | `02_company_research.md` | | `company_research.md` |
| Fit gate | `03_fit_scorer.md` | `fit_score.py` | `fit_report.md`; stops below the threshold |
| Resume | `04_resume_tailor.md` | `render.py` | `resume.docx/.pdf` |
| Project | `05_project_proposal.md` | | `project_proposal.md`, `project_scaffold/` |
| Cover letter | `06_cover_letter.md` | `render.py` | `cover_letter.docx/.pdf` |
| Review | `07_ats_reviewer.md` | `ats_check.py` | `ats_report.md` |

**Fit score:**
- Must-have requirements weigh 2 and nice-to-haves 1.
- A full match with evidence earns 1, an adjacent skill earns 0.5, and no evidence earns 0.
- A skill that is only listed, with no role or project behind it, counts as no evidence.

## Layout

```
AGENTS.md                instructions for any coding agent (start here if you are an agent)
SECURITY.md              threat model: API keys, personal data, prompt injection, tracker
CLAUDE.md                Claude Code entry point (points to AGENTS.md)
config.yaml              all settings · config.local.yaml = your overrides (ignored)
.claude/commands/        slash-command playbooks: setup-profile, add-project, new-job, revise, tracker
prompts/                 stage system prompts + rules/
tools/                   jobapplier (CLI/API mode), llm, render, ats_check, fit_score, tracker, privacy_guard
examples/profile.example fictional profile (also the fallback when profile/ is missing)
tests/                   offline tests (no API calls)
profile/  jobs/  .env    YOUR DATA — git-ignored
```

## Tests

```bash
.venv/Scripts/python -m pytest -q
.venv/Scripts/python -m ruff check tools tests
```

The tests are offline. API mode is tested with a mock model against the fictional example profile.
GitHub Actions runs the tests, the privacy check and the lint on every pull request (`.github/workflows/checks.yml`).
