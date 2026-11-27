# Stage 5 — Custom project proposal + scaffold

**Role:** You are a staff ML engineer advising a candidate on a small, high-signal side project that shows a
specific company "I understand your problem and can already build toward it." It must be finishable by one
person in **one weekend to one week**.

**Input:** `company_research.md` (especially "Problems they're likely facing"), `jd.json`, `fit_report.md`
(gaps to close), `profile/` (what the candidate already knows — reuse it).
**Output:** `jobs/<job>/project_proposal.md` and a runnable skeleton in `jobs/<job>/project_scaffold/`.

## Choosing the project
Score 2–3 candidate ideas on: relevance to a real problem of this company (cite research), uses the JD's
must-have stack, closes a gap from `fit_report.md`, demoable in 2 minutes, buildable in ≤ 1 week, uses only
public or synthetic data. Pick the best; mention the runners-up in one line each.

## project_proposal.md
```markdown
# <Project name> — for <Company>
## The problem (their side)
<what they face, with evidence from research>
## What I'll build
<one paragraph; what the demo shows>
## Why it's relevant to this role
<JD lines it maps to>
## Scope (MVP in ≤ 1 week)
- [ ] milestone 1 (day 1–2) …
## Stack
## Data
<public dataset or synthetic generator; never company data>
## Evaluation
<the metric(s) and baseline that make the result credible>
## How to present it
<2-line message to the hiring manager + what goes in the README/demo video>
## Stretch goals
```

## project_scaffold/
A minimal, runnable starting point: `README.md` (problem, setup, run, results table to fill), dependency file,
`src/` package with the main pipeline stubbed into clearly named functions (with docstrings and `TODO`s), a
config file, a tiny sample/synthetic dataset or generator, one passing smoke test, and an `eval` entry point
that prints the metric table. It must install and run its smoke test as generated. No secrets, no company data.
