# Job Applier — Plan (draft for review)

A coding-agent-native toolkit (Claude Code, Codex, Cursor, Antigravity…) with an optional API mode that turns a job description into a tailored, ATS-safe application pack.
You give inputs; Claude Code does the work. The repo is public-ready: all personal data is git-ignored.

## 1. How it works

```
/setup-profile   →  ingest master resume + current resume + contact info   (once)
/add-project     →  summarize a GitHub repo or local folder, ask you questions (once per project)
/new-job         →  paste a JD → research → fit gate → resume, cover letter, project pitch
/revise          →  change something in an existing job folder ("shorter summary", "push RAG work")
```

`/new-job` pipeline, each stage driven by its own system prompt in `prompts/`:

| # | Stage | Output |
|---|-------|--------|
| 1 | **JD parser** — company, title, must-have vs nice-to-have skills, keywords, seniority, location/visa | `jd.md`, `jd.json` |
| 2 | **Company research** (web) — product, stack, recent news, engineering blog, likely problems for this role | `company_research.md` |
| 3 | **Fit scorer** — matches each requirement to evidence in your profile | `fit_report.md` |
| — | **Gate:** score < 90% → show matched / missing / partial skills and **stop and ask** before continuing | |
| 4 | **Resume tailor** → structured `resume.yaml` → rendered | `resume.docx`, `resume.pdf` |
| 5 | **Project proposal** — their problem, your mini-project (scope, stack, milestones, demo plan) + runnable skeleton | `project_proposal.md`, `project_scaffold/` |
| 6 | **Cover letter** — uses the research and the project pitch, not generic filler | `cover_letter.docx`, `cover_letter.pdf` |
| 7 | **ATS reviewer** — final QA: keyword coverage, parseability, formatting rules, truthfulness check | `ats_report.md` |

### Fit score (the 90% gate)
- Each JD requirement gets a weight: must-have = 2, nice-to-have = 1.
- Match = 1.0 if your profile has **evidence** (a job, project, or repo that shows it), 0.5 if adjacent (e.g. TensorFlow when they ask PyTorch), 0 if none.
- Score = weighted matches / weighted total. A skill with no evidence never counts, even if it's listed in your skills section.
- Hard blockers (required clearance, years of experience far above yours, location/visa) are flagged separately regardless of score.

### Truthfulness rule
The tailor may reorder, reframe, and mirror JD wording **only** for things you have done. It never invents skills, titles, dates, or metrics. The ATS reviewer re-checks every bullet against the profile.

## 2. Resume rules (encoded in `prompts/rules/resume_rules.md`)

1. **Name** at top.
2. **Title** beneath it, picked to match the JD (Machine Learning Engineer, AI Engineer, …).
3. **Contact line:** email · phone · GitHub · LinkedIn.
4. **Summary:** max 3 lines, each line ≤ 20 words.
5. **Experience — the bulk of the page.** The role that best matches the JD gets the most bullets and detail; less relevant roles shrink to 1–3 bullets. Bullets are quantified and use the JD's own keywords where truthful.
6. **Education:** 1–2 lines.
7. **Skills:** only what this JD cares about, grouped; irrelevant tech is cut.
8. ATS-safe format: single column, no tables/text boxes/images, contact info in the body (not the header), standard section headings, standard fonts.

9. **Strict one page.** No Selected Projects section.

**Base ("golden") resume:** the one-pager is the starting point and the most up-to-date source of facts. The master resume and project summaries are an evidence pool the tailor can pull extra detail from. Where they disagree, the one-pager wins.

**Cover letter:** 150–200 words, direct and technical: the hook is specific to the company → 1–2 proof points with numbers → why this team → close.

## Decisions log (2026-11-26)
- Agent-native (any coding agent via AGENTS.md) plus API mode (`tools/jobapplier.py`, 2026-11-27); all settings in `config.yaml`; below 90% → report gaps and ask; project = proposal + scaffold; DOCX + PDF (PDF via Microsoft Word).
- Location, work authorization and accepted work modes live in `profile/contact.yaml`. Jobs needing an eligibility the candidate lacks (e.g. citizenship, PR, security clearance) are flagged as blockers.
- Title under the name is picked per JD, only from titles the experience supports (see `prompts/rules/resume_rules.md`).

## 3. Repo layout

```
Job Applier Automation/
├── CLAUDE.md                  # how Claude Code should run this repo
├── README.md                  # public setup guide
├── PLAN.md
├── .gitignore                 # ignores profile/ and jobs/
├── .claude/commands/          # setup-profile, add-project, new-job, revise
├── prompts/                   # one system prompt per stage + rules/
├── templates/                 # resume & cover letter DOCX styles
├── tools/                     # Python helpers
│   ├── render.py              # resume.yaml → DOCX → PDF
│   ├── ats_check.py           # keyword coverage + parseability check on the output file
│   ├── fit_score.py           # computes the weighted score from the scorer's JSON
│   ├── new_job_folder.py      # creates jobs/<date>_<company>_<role>/
│   └── tracker.py + tracker.html  # local application tracker page
├── examples/profile.example/  # fictional person, so others can try the repo
├── tests/
│
├── profile/                   # PRIVATE (git-ignored)
│   ├── contact.yaml
│   ├── master_resume.*        # your original file
│   ├── reference_resume.*     # your current resume (style reference)
│   ├── projects/<slug>.md     # one summary per repo/folder: what, your role, stack, results
│   ├── skills_inventory.yaml  # skill → evidence list (feeds the fit score)
│   └── qa_log.md              # your answers to my questions about each project
└── jobs/                      # PRIVATE (git-ignored)
    ├── applications.csv       # tracker: date, company, role, score, status
    └── 2026-11-26_acme_ml-engineer/
        ├── jd.md  company_research.md  fit_report.md  ats_report.md
        ├── resume.docx/.pdf  cover_letter.docx/.pdf
        └── project_proposal.md  project_scaffold/
```

## 4. Application tracker page
- `python tools/tracker.py` opens a local page at `http://localhost:8765`. It's a small server, so the data never leaves your machine.
- The data lives in `jobs/applications.csv` (git-ignored). `/new-job` adds a row automatically, and the page shows it on refresh.
- Top of the page: totals (prepared, applied, interviewing, offers, rejected), applications this week, and average fit score.
- Table: date · company · role · fit % · **Applied ✓ checkbox** · status dropdown (Prepared → Applied → Interview → Offer / Rejected) · links to that job's resume, cover letter and proposal. Ticks and status changes save straight to the CSV.
- Filter by status and sort by any column.

## 5. Keeping your data off GitHub
- `profile/` and `jobs/` are in `.gitignore`.
- A pre-commit hook blocks any commit that touches those folders or contains your email or phone number.
- `examples/profile.example/` shows others the expected format with fake data.

## 6. Build order
1. Scaffold repo, `.gitignore`, pre-commit hook, `git init`.
2. Write the system prompts and resume rules.
3. Python helpers: render (DOCX + PDF), ATS check, fit score, folder creation. Tests.
4. Slash commands wiring the stages together, plus the tracker page.
5. `/setup-profile` with your master + current resume.
6. `/add-project` for each GitHub repo and local folder (I'll ask you questions per project).
7. Dry run `/new-job` on one real JD; you review and we tune the prompts.
8. README + example profile, ready to push.

PDF conversion uses Microsoft Word via `docx2pdf` if installed, otherwise LibreOffice.
