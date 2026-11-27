---
description: Change an existing application (resume, cover letter or proposal) and re-render/re-check it
argument-hint: <job folder or company> <what to change>
---

Revise an existing application:

$ARGUMENTS

1. Find the job folder (`tools/common.py → resolve_job` accepts a substring like the company name).
2. Make the change in `resume.yaml`, `cover_letter.md` or `project_proposal.md`, keeping
   `prompts/rules/*.md` intact. If the request conflicts with a rule (e.g. a 4th summary sentence, a claim the
   profile can't back), say so and offer the closest compliant option.
3. Re-render what changed (`python tools/render.py resume|cover <job>`) and re-run
   `python tools/ats_check.py <job>`; update `ats_report.md`.
4. If the user's feedback is a general preference ("never use the word 'leveraged'"), also add it to the
   relevant file in `prompts/rules/` so future jobs follow it, and tell the user you did.
