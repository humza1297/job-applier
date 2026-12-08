"""Mechanical ATS checks on a job folder's rendered resume and cover letter.

Reads jd.json (keywords from the JD parser), resume.yaml, resume.docx/.pdf, cover_letter.md.
Checks: one page, text is extractable, contact details are in the body text, standard
headings, summary rules (<= 3 sentences, <= 20 words each), no tables/images/header text,
JD keyword coverage, cover letter length (150-200 words).

Keywords in jd.json may list aliases with "|", e.g. "Hugging Face|HuggingFace|Transformers".

Usage: python tools/ats_check.py <job>
Writes ats_check.json, prints a markdown report. Exit 1 if any hard check fails.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import load_contact, load_yaml, resolve_job, setting  # noqa: E402

# All from config.yaml → resume / cover_letter
HEADINGS = list(setting("resume.headings", ["summary", "experience", "education", "skills"]))
SUMMARY_MAX_SENTENCES = int(setting("resume.summary_max_sentences", 3))
SUMMARY_MAX_WORDS = int(setting("resume.summary_max_words", 20))
MAX_PAGES = int(setting("resume.max_pages", 1))
COVER_MIN, COVER_MAX = int(setting("cover_letter.min_words", 150)), int(setting("cover_letter.max_words", 200))
BANNED_WORDS = [w.lower() for w in setting("resume.banned_words", ["demo", "poc"])]


def normalize(text: str) -> str:
    text = text.lower().replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text)


def has_keyword(text_norm: str, keyword: str) -> bool:
    for alias in keyword.split("|"):
        a = normalize(alias.strip())
        if not a:
            continue
        # word-ish boundary so "R" doesn't match everything, but "C++"/"Node.js" still work
        pattern = r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])"
        if re.search(pattern, text_norm):
            return True
    return False


def word_count(s: str) -> int:
    # "1,000" and "$18.68" count as one word each
    return len(re.findall(r"[A-Za-z0-9](?:[A-Za-z0-9'’+.#/-]|,(?=\d))*", s))


def cover_body_words(md: str) -> int:
    paras = [p.strip() for p in re.split(r"\n\s*\n", md.strip()) if p.strip()]
    if paras and re.match(r"^(dear|hello|hi|to whom)", paras[0], re.I) and word_count(paras[0]) <= 8:
        paras = paras[1:]
    if paras and word_count(paras[-1]) <= 6:
        paras = paras[:-1]
    return sum(word_count(p) for p in paras)


def docx_text_and_flags(path: Path) -> tuple[str, dict]:
    from docx import Document
    d = Document(str(path))
    text = "\n".join(p.text for p in d.paragraphs)
    xml = d.element.xml
    hyper = " ".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))
    header_text = " ".join(p.text for s in d.sections for p in list(s.header.paragraphs) + list(s.footer.paragraphs)).strip()
    links = [r.target_ref for r in d.part.rels.values() if r.reltype.endswith("/hyperlink")]
    flags = {"tables": len(d.tables), "images": xml.count("<pic:pic"), "text_boxes": xml.count("<w:txbxContent"),
             "header_footer_text": bool(header_text), "links": links}
    return text + "\n" + hyper, flags


def pdf_text(path: Path) -> tuple[str, int]:
    from pypdf import PdfReader
    r = PdfReader(str(path))
    return "\n".join(p.extract_text() or "" for p in r.pages), len(r.pages)


def check(job: Path, require_pdf: bool = True) -> dict:
    results: list[dict] = []

    def add(name, ok, detail="", hard=True):
        results.append({"check": name, "ok": bool(ok), "detail": detail, "hard": hard})

    jd = json.loads((job / "jd.json").read_text(encoding="utf-8")) if (job / "jd.json").exists() else {}
    resume = load_yaml(job / "resume.yaml") if (job / "resume.yaml").exists() else {}
    contact = load_contact()

    # --- resume text
    text = ""
    links: list[str] = []
    if (job / "resume.pdf").exists():
        text, pages = pdf_text(job / "resume.pdf")
        add("Page limit" if MAX_PAGES != 1 else "One page", pages <= MAX_PAGES, f"{pages} page(s)")
        add("PDF text is extractable", len(text.strip()) > 500, f"{len(text.strip())} chars")
    else:
        add("PDF rendered", False, "resume.pdf missing" + ("" if require_pdf else " (--no-pdf)"), hard=require_pdf)
    if (job / "resume.docx").exists():
        dtext, flags = docx_text_and_flags(job / "resume.docx")
        text = text or dtext
        links = flags.pop("links")
        add("No tables / images / text boxes", not (flags["tables"] or flags["images"] or flags["text_boxes"]),
            json.dumps(flags))
        add("Contact info in body, not header/footer", not flags["header_footer_text"])
    tn = normalize(text)

    if contact.get("email"):
        visible = contact["email"].lower() in tn
        linked = f"mailto:{contact['email']}".lower() in (l.lower() for l in links)
        add("Email in text or linked", visible or linked, "visible" if visible else "link only")
        if linked and not visible:
            add("Email address visible (some ATS ignore link targets)", False,
                "contact_style: labels — the address is only behind the 'Email' link", hard=False)
    if contact.get("phone"):
        digits = re.sub(r"\D", "", contact["phone"])
        add("Phone in text", digits in re.sub(r"\D", "", text))
    for h in HEADINGS:
        add(f"Heading: {h}", h in tn)

    # --- summary rules
    summary = resume.get("summary", [])
    add(f"Summary <= {SUMMARY_MAX_SENTENCES} sentences", 0 < len(summary) <= SUMMARY_MAX_SENTENCES, f"{len(summary)} sentence(s)")
    long = [f"{word_count(s)}w: {s[:50]}…" for s in summary if word_count(s) > SUMMARY_MAX_WORDS]
    add(f"Summary sentences <= {SUMMARY_MAX_WORDS} words", not long, "; ".join(long))

    # --- title
    if jd.get("title") and resume.get("title"):
        add("Resume title set", True, f"resume: {resume['title']} / JD: {jd['title']}", hard=False)

    # --- keywords
    must = jd.get("must_have", [])
    nice = jd.get("nice_to_have", [])
    extra = jd.get("keywords", [])
    kw = {"must": {k: has_keyword(tn, k) for k in must},
          "nice": {k: has_keyword(tn, k) for k in nice},
          "keywords": {k: has_keyword(tn, k) for k in extra}}

    def pct(d):
        return round(100 * sum(d.values()) / len(d), 1) if d else None

    cov = {k: pct(v) for k, v in kw.items()}
    if must:
        add("Must-have keyword coverage >= 80%", cov["must"] >= 80, f"{cov['must']}%", hard=False)

    # --- skills section as the ATS keyword net (prompts/rules/resume_rules.md)
    skills_text = normalize(" ".join(
        f"{s.get('group', '')} {s['items'] if isinstance(s.get('items'), str) else ', '.join(s.get('items') or [])}"
        for s in resume.get("skills", []) if isinstance(s, dict)))
    education_text = normalize(" ".join(f"{e.get('school', '')} {e.get('degree', '')}"
                                        for e in resume.get("education", []) if isinstance(e, dict)))
    in_body_not_skills = [k for k in must + nice + extra if has_keyword(tn, k) and not has_keyword(skills_text, k)
                          and not has_keyword(education_text, k)]          # degree keywords belong in Education
    if resume.get("skills"):
        add("JD keywords also listed in Technical Skills", not in_body_not_skills,
            ("add to Skills: " + ", ".join(in_body_not_skills)) if in_body_not_skills else "", hard=False)

    # --- word choice (prompts/rules/resume_rules.md → Word choice)
    banned = [w for w in BANNED_WORDS if re.search(rf"(?<![a-z]){w}s?(?![a-z])", tn)]
    add("No 'demo'/'POC' wording", not banned, ", ".join(banned), hard=False)

    # --- cover letter
    if (job / "cover_letter.md").exists():
        n = cover_body_words((job / "cover_letter.md").read_text(encoding="utf-8"))
        add(f"Cover letter {COVER_MIN}-{COVER_MAX} words", COVER_MIN <= n <= COVER_MAX, f"{n} words")

    return {
        "passed": all(r["ok"] for r in results if r["hard"]),
        "checks": results,
        "keyword_coverage": cov,
        "missing_keywords": {k: [w for w, ok in v.items() if not ok] for k, v in kw.items()},
        "skills_section_missing": in_body_not_skills,
    }


def to_markdown(res: dict) -> str:
    out = [f"**ATS mechanical check: {'PASS' if res['passed'] else 'FAIL'}**", "", "| Check | Result | Detail |",
           "|---|---|---|"]
    for r in res["checks"]:
        mark = "✅" if r["ok"] else ("❌" if r["hard"] else "⚠️")
        out.append(f"| {r['check']} | {mark} | {r['detail']} |")
    cov = res["keyword_coverage"]
    out += ["", f"Keyword coverage — must-have: {cov['must']}% · nice-to-have: {cov['nice']}% · other: {cov['keywords']}%"]
    for k, missing in res["missing_keywords"].items():
        if missing:
            out.append(f"- Missing ({k}): {', '.join(missing)} → add to Skills if the profile supports it, "
                       "otherwise tell the candidate (not added — no evidence)")
    if res.get("skills_section_missing"):
        out.append(f"- In the resume but not in Technical Skills: {', '.join(res['skills_section_missing'])}")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job")
    a = ap.parse_args()
    job = resolve_job(a.job)
    res = check(job)
    (job / "ats_check.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(to_markdown(res))
    sys.exit(0 if res["passed"] else 1)


if __name__ == "__main__":
    main()
