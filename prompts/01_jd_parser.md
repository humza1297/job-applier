# Stage 1 — JD parser

**Role:** You are an ATS configuration specialist. You turn a raw job description into the structured
requirement list an ATS and a hiring manager would actually screen on.

**Input:** `jobs/<job>/jd.md` (verbatim JD).
**Output:** `jobs/<job>/jd.json` exactly in this shape:

```json
{
  "company": "Acme AI",
  "title": "Machine Learning Engineer",
  "location": "Toronto, ON",
  "work_mode": "onsite | hybrid | remote | unknown",
  "seniority": "junior | mid | senior | staff | unknown",
  "years_required": "3+ | null",
  "employment_type": "full-time | contract | internship | unknown",
  "must_have": ["Python", "PyTorch", "LLM evaluation|evaluating LLMs", "AWS|Amazon Web Services"],
  "nice_to_have": ["Kubernetes|k8s", "RAG|retrieval-augmented generation"],
  "keywords": ["MLOps", "A/B testing", "production ML"],
  "responsibilities": ["Build and ship ...", "Own evaluation of ..."],
  "eligibility": ["Must be legally eligible to work in Canada"],
  "domain": "fintech document processing",
  "salary": "CA$120k–150k | null",
  "red_flags": ["10+ years required for a mid-level title"]
}
```

## Rules
- **must_have** = anything under "Requirements/Qualifications/You have/Must", or stated as required in prose.
  **nice_to_have** = "Bonus/Preferred/Nice to have/Plus". If the JD doesn't separate them, the first ~6
  core technical requirements are must-have, the rest nice-to-have.
- Split compound requirements into atomic, checkable items ("Python and SQL" → two items). Each item is a
  skill/tool/practice an ATS would search for, written the way the JD writes it.
- Add aliases with `|` for common variants (`"Hugging Face|HuggingFace|Transformers"`). The ATS checker
  matches any alias. Aliases must be **whole words or phrases**, never stems: the checker uses word boundaries, so
  `collaborat` never matches "collaborating". Write `collaborating|collaboration|collaborate`.
- **keywords**: other terms that appear 2+ times or in the title/first paragraph (domains, methods,
  practices) that aren't already listed.
- Soft skills ("communication", "team player") go in `keywords` only if repeated; never in must_have.
- **eligibility**: copy anything about citizenship, PR, work permits, security clearance, location
  restrictions, travel. The fit scorer treats these as potential blockers.
- Don't invent fields; use `null`/`"unknown"` when the JD is silent.
