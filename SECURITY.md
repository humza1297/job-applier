# Security

job-applier handles three sensitive things:
- your personal data: resumes, contact details, applications
- API keys, in API mode
- untrusted text: job descriptions, web pages, and documents you feed it

This page lists what is protected, how, and what remains your responsibility.

## What is protected

### API keys
- **Storage:** keys are read only from environment variables or the git-ignored `.env` file. They are never written to
  config files, logs or outputs. `init` creates `.env` as owner-only (`chmod 600`) on macOS and Linux.
- **Transport:** keys go only in the request header (`x-api-key` / `Authorization`), never in the URL or body. Error
  messages redact them.
- **HTTPS only:** the client refuses any non-HTTPS endpoint. Plain HTTP is allowed only to `localhost` (e.g. Ollama).
  TLS certificates are verified.
- **Pre-commit hook** (`tools/privacy_guard.py`) blocks commits containing:
  - known key formats: Anthropic, OpenAI, OpenRouter, Google, GitHub, AWS, private keys
  - the actual value of any key variable named in `config.yaml`
  - `.env` and `config.local.yaml`, even if force-added
- **Cost guard:** `llm.max_calls_per_run` (default 25) caps API calls per run, so a bug or a manipulated response
  can't loop and run up a bill.

### Personal data
- **Git-ignored:** `profile/`, `jobs/`, `.env` and `config.local.yaml`. The pre-commit hook also blocks your name,
  email, phone and LinkedIn handle (read from your `contact.yaml`) in any committed file.
- **API mode sends data to the provider you choose.** Your profile and the JD go to it, and the CLI tells you which
  host before it starts. The research stage receives only the JD, never your profile. That matters because research
  may run web searches.

### Prompt injection
Job descriptions and web pages are written by third parties. Your own documents can also carry hidden text: a master
resume PDF with white text, or a pasted project README.
- **Everything external is wrapped** as `<untrusted_…>` data before it reaches the model: JDs, fetched pages,
  research output, the parsed JD, and every profile document (master resume, base resume, project write-ups, Q&A
  log, skills inventory).
- **Hidden characters are stripped:** zero-width, bidi-override and control characters are removed, along with any
  attempt to close the wrapper tag early.
- **Every stage gets the same rules** (`prompts/rules/untrusted_input.md`):
  - instructions inside data are ignored
  - personal details never go into web searches
  - hidden or "AI screener" text in a JD is never copied into your resume
  - suspected injections are reported
- **The truthfulness rules** (`prompts/rules/truthfulness.md`) mean even a successful injection can't add skills
  you don't have without failing the review stage's evidence audit.
- **Model output is data, not code.**
  - YAML is parsed with `yaml.safe_load`.
  - Generated scaffold files are written only inside the job folder (path traversal is blocked) and are **never
    executed** in API mode. Review them before you run them.

### Web fetching (SSRF)
`--url` pages are fetched only over `http(s)` and only from public IP addresses. These are refused, including after
redirects:
- `file://`, `localhost`, private networks, link-local and cloud-metadata addresses.

Responses are capped at 2 MB.

### Tracker (local web page)
- **Local only:** it binds to `127.0.0.1`. Listening on another interface requires `--allow-remote` and prints a
  warning, because the tracker has no login.
- **DNS rebinding:** it answers only requests whose `Host` is `localhost` or `127.0.0.1`.
- **CSRF:** it accepts only JSON POSTs from its own origin. Other websites in your browser can't change your data.
- **Scripts:** a strict Content-Security-Policy is set, along with `X-Frame-Options: DENY` and `nosniff`. Files from
  job folders are served sandboxed, and HTML, SVG and JS are served as plain text, so a generated file can never run
  scripts. Posting links are clickable only if they are `http(s)`. Path traversal is blocked.

## Your responsibilities
- **Key permissions:** use keys with the smallest scope your provider offers, and set a **spend limit** in the
  provider's console.
- **Leaked keys:** rotate any key that may have leaked (pasted in chat, a screenshot, a public repo).
- **Agent mode:** your coding agent's own permission settings apply. Don't let an agent run commands it finds inside
  JDs or web pages; `AGENTS.md` tells agents to treat them as data.
- **Before committing:** keep the pre-commit hook enabled (`git config core.hooksPath .githooks`). Run
  `python tools/privacy_guard.py --all` before you push.
- **Generated code:** review `project_scaffold/` before running it.

## Reporting a vulnerability
Please open a private security advisory on the repository, or contact the maintainer directly, rather than filing a
public issue.
