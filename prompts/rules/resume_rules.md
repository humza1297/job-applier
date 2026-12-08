# Resume rules

Hard rules — the ATS checker and reviewer fail the resume if any is broken.

## Layout (top to bottom, nothing else)
1. **Name** (from `contact.yaml`).
2. **Title** — one title chosen for this JD (see "Choosing the title").
3. **Contact line** — phone | email | LinkedIn | GitHub, all hyperlinked. `contact.yaml → contact_style`: `labels`
   shows "Email / LinkedIn / GitHub" link labels; `full` (default) shows the address itself so
   every ATS can read it. Comes from `contact.yaml`; never typed into `resume.yaml`.
4. **Professional Summary** — at most **3 sentences**, each **≤ 20 words**. Rendered as one paragraph.
5. **Professional Experience** — the bulk of the page.
6. **Education** — one line per degree: school, degree, date.
7. **Technical Skills** — grouped lines, `Group: item, item, item`.

No Selected Projects section. No photo, no tables, no columns, no icons, no header/footer text.

## Strict one page
The renderer shrinks font/margins in small steps; if it still overflows, **cut content** (least relevant bullets
first, then skill items). Never drop below the renderer's minimum layout by hand.

## Summary
- Sentence 1: who you are for *this* role (title + years + the domain the JD cares about).
- Sentence 2: the strongest proof point that matches the JD's top requirement, with a number.
- Sentence 3: a second proof point or the publication credential, whichever the JD values more.
- Mirror 2–4 of the JD's most important keywords naturally. No buzzword stacking, no "passionate".

## Experience
- Keep reverse-chronological order of roles. Keep every role from the base resume unless space forces a
  cut; if a role is cut, it is the least relevant and oldest.
- **The role most relevant to the JD gets the most space** (typically 4–5 bullets). Others shrink to 1–3.
- Within a role, order bullets by relevance to the JD, not by original order.
- Each bullet: strong past-tense verb → what you built → how (tools the JD names) → measurable result.
  One to two printed lines each. Bold the key metric or technology with `**…**` (one bold span per bullet max).
- Use the JD's exact terms where they truthfully describe the work (e.g. "RAG", "LLM evaluation", "MLOps").
- Dates, company names, role titles and locations are copied exactly from `base_resume.yaml`.

## Skills (also the ATS keyword net)
- **Every application must pass ATS filters.** The Technical Skills section is where JD keywords land:
  - Add **every JD must-have, nice-to-have and keyword the profile supports**, using the JD's exact wording.
  - Group them sensibly (e.g. "LLMs & Agents", "Evaluation & Data", "Cloud & Deployment").
- **A JD keyword the profile does not support** is never added. List it for the candidate as "not added — no
  evidence" so they can decide.
- **No room on the page?** Cut weaker non-JD items first; never cut a supported JD keyword.
- **Order:** the JD's must-have tools first in each group. 4–6 groups max.
- **Evidence:** every skill listed must be evidenced in `skills_inventory.yaml`.

## Word choice
- **Client and production work is "solutions"**, never "demos" or "POCs". Describe what was delivered: built,
  deployed, delivered.
- **Prefer ownership verbs** over role labels. For solo work, write "Independently architected, developed and
  delivered…" rather than "…as the sole engineer".
- **Summary framing for end-to-end work:** "from problem identification through solution development, evaluation
  and deployment".

## Choosing the title
Pick the JD's own title if the candidate's experience truthfully supports it; otherwise the closest from
`contact.yaml → titles_allowed`. Never a seniority level the profile doesn't support (e.g. "Senior", "Lead",
"Staff" only if `titles_allowed` contains it).

## Formatting syntax in `resume.yaml`
`**bold**`, `*italic*`, `[text](https://url)`. Plain bullet text otherwise. Use an en dash (–) in date ranges.
