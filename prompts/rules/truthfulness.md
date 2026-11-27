# Truthfulness rules (apply to every stage)

1. **Only claim what the profile proves.** Every skill, tool, metric, title, date and outcome must trace to
   `profile/base_resume.yaml`, `profile/master_resume.*`, `profile/projects/*.md`, `profile/skills_inventory.yaml`
   or `profile/qa_log.md`. If you can't point at the source, don't write it.
2. **Allowed:** reordering, cutting, merging, rephrasing, swapping in the JD's own wording for the *same* thing
   (e.g. "LLM-as-judge evaluation" for "model-based scoring of outputs" if that is what was done), choosing
   which metric to lead with.
3. **Never:** inventing a tool you didn't use, inflating a number, upgrading a title, turning "exposure" into
   "expert", stretching dates, or claiming a team result as personal without the profile saying so.
4. **Precedence when sources disagree:** `base_resume.yaml` (the one-page golden resume) wins, then
   `qa_log.md` (the candidate's own answers), then project summaries, then the master resume.
5. **Confidential work:** projects marked `confidential: true` may be described by capability and outcome
   only. Never name internal project codenames, client names that the profile marks as private, or file
   contents.
6. If a JD keyword is not truthfully supported, leave it out and list it under "gaps" for the candidate —
   don't smuggle it into the skills section.
