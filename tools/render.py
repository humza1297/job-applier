"""Render resume.yaml / cover_letter.md to ATS-safe DOCX and PDF.

Usage:
    python tools/render.py resume <job>         # jobs/<job>/resume.yaml  -> resume.docx + resume.pdf
    python tools/render.py cover  <job>         # jobs/<job>/cover_letter.md -> cover_letter.docx + .pdf
    python tools/render.py base                 # profile/base_resume.yaml -> profile/out/
    python tools/render.py resume path/to/resume.yaml --out somewhere/

The resume must fit on config resume.max_pages (default 1). The renderer tries progressively tighter font sizes and
margins; if it still overflows it exits with code 3 so the content can be cut.

resume.yaml schema (contact details come from profile/contact.yaml):
    title: Machine Learning Engineer
    summary: [sentence 1, sentence 2, sentence 3]      # max 3, each <= 20 words
    experience:
      - {company, role, location, dates, bullets: ["text with **bold** and [links](https://..)"]}
    education:
      - {school, degree, date}
    skills:
      - {group: Languages, items: "Python, SQL"}
Markdown in text: **bold**, *italic*, [text](url).
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import shutil
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

sys.path.insert(0, str(Path(__file__).parent))
from common import load_contact, load_yaml, profile_dir, resolve_job, setting  # noqa: E402

# All from config.yaml → render / resume
FONT = setting("render.font", "Cambria")
PAGE_W_IN = float(setting("render.page_width_in", 8.5))
PAGE_H_IN = float(setting("render.page_height_in", 11))
MAX_PAGES = int(setting("resume.max_pages", 1))
TITLES = {"summary": "Professional Summary", "experience": "Professional Experience", "education": "Education",
          "skills": "Technical Skills", **(setting("resume.section_titles", {}) or {})}
# (body font pt, margin in) tried in order until the resume fits
FIT_STEPS = [tuple(s) for s in setting("render.fit_steps", [[10.5, 0.6], [10.0, 0.6], [10.0, 0.5], [9.5, 0.5], [9.5, 0.45], [9.0, 0.45]])]
INLINE = re.compile(r"\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|\*(.+?)\*")


# --------------------------------------------------------------------------- docx helpers

def _add_hyperlink(paragraph, text: str, url: str, size: float, bold=False, italic=False, underline=True):
    part = paragraph.part
    r_id = part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    for tag, val in (("w:rFonts", None), ("w:sz", str(int(size * 2))), ("w:u", "single" if underline else "none")):
        el = OxmlElement(tag)
        if tag == "w:rFonts":
            el.set(qn("w:ascii"), FONT)
            el.set(qn("w:hAnsi"), FONT)
        else:
            el.set(qn("w:val"), val)
        rpr.append(el)
    if bold:
        rpr.append(OxmlElement("w:b"))
    if italic:
        rpr.append(OxmlElement("w:i"))
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    run.append(t)
    link.append(run)
    paragraph._p.append(link)


def _run(paragraph, text, size, bold=False, italic=False, small_caps=False):
    r = paragraph.add_run(text)
    r.font.name = FONT
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.italic = italic
    r.font.small_caps = small_caps
    r.font.color.rgb = RGBColor(0, 0, 0)
    return r


def rich(paragraph, text: str, size: float, bold=False, italic=False):
    """Write text with **bold**, *italic* and [link](url) markup."""
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            _run(paragraph, text[pos:m.start()], size, bold, italic)
        if m.group(1) is not None:
            _run(paragraph, m.group(1), size, True, italic)
        elif m.group(2) is not None:
            _add_hyperlink(paragraph, m.group(2), m.group(3), size, bold, italic)
        else:
            _run(paragraph, m.group(4), size, bold, True)
        pos = m.end()
    if pos < len(text):
        _run(paragraph, text[pos:], size, bold, italic)


def plain(text: str) -> str:
    return INLINE.sub(lambda m: m.group(1) or m.group(2) or m.group(4) or "", text)


def _fmt(p, before=0, after=0, line=1.0):
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line


def _bottom_border(p):
    ppr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", "000000")):
        bottom.set(qn(k), v)
    bdr.append(bottom)
    ppr.append(bdr)


def _new_doc(margin: float):
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = Inches(PAGE_W_IN), Inches(PAGE_H_IN)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(margin))
    st = doc.styles["Normal"]
    st.font.name = FONT
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    return doc


def _header(doc, contact: dict, title: str, size: float):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _fmt(p)
    _run(p, contact["name"], size + 11, bold=True, small_caps=True)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _fmt(p)
    _run(p, title, size + 0.5)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _fmt(p, after=2)
    # contact_style "labels": 437-... | Email | LinkedIn | GitHub, each a hyperlink (like the golden one-pager).
    # contact_style "full" (default): the address/URL itself is the visible text (safest for every ATS).
    labels = contact.get("contact_style", "full") == "labels"
    items = []  # (visible text, url or None, underline)
    if contact.get("phone"):
        digits = re.sub(r"\D", "", contact["phone"])
        tel = f"tel:+{digits if len(digits) > 10 else '1' + digits}"
        items.append((contact["phone"], tel if labels else None, False))
    if contact.get("email"):
        items.append(("Email" if labels else contact["email"], f"mailto:{contact['email']}", True))
    for key, label in (("linkedin", "LinkedIn"), ("github", "GitHub"), ("website", "Website")):
        if contact.get(key):
            url = contact[key] if contact[key].startswith("http") else "https://" + contact[key]
            text = label if labels else re.sub(r"^https?://(www\.)?", "", url).rstrip("/")
            items.append((text, url, True))
    for i, (text, url, underline) in enumerate(items):
        if i:
            _run(p, " | ", size)
        if url:
            _add_hyperlink(p, text, url, size, underline=underline)
        else:
            _run(p, text, size)


def _section(doc, title: str, size: float):
    p = doc.add_paragraph()
    _fmt(p, before=5, after=2)
    _run(p, title, size + 1.5, small_caps=True)
    _bottom_border(p)


def _two_col(doc, left_parts, right: str, size: float, text_w: float, right_italic=False, indent=0.12):
    p = doc.add_paragraph()
    _fmt(p)
    p.paragraph_format.left_indent = Inches(indent)
    p.paragraph_format.tab_stops.add_tab_stop(Inches(text_w - 0.01), WD_TAB_ALIGNMENT.RIGHT)
    for text, bold, italic in left_parts:
        rich(p, text, size, bold, italic)
    _run(p, "\t" + right, size, italic=right_italic)
    return p


def _bullet(doc, text: str, size: float):
    p = doc.add_paragraph()
    _fmt(p)
    pf = p.paragraph_format
    pf.left_indent = Inches(0.38)
    pf.first_line_indent = Inches(-0.14)
    _run(p, "• ", size)  # plain bullet character: parses cleanly in every ATS
    rich(p, text, size)


# --------------------------------------------------------------------------- resume

def build_resume(data: dict, contact: dict, size: float, margin: float):
    doc = _new_doc(margin)
    text_w = PAGE_W_IN - 2 * margin
    _header(doc, contact, data.get("title", "Machine Learning Engineer"), size)

    if data.get("summary"):
        _section(doc, TITLES["summary"], size)
        p = doc.add_paragraph()
        _fmt(p)
        rich(p, " ".join(s.strip() for s in data["summary"]), size)

    if data.get("experience"):
        _section(doc, TITLES["experience"], size)
        for job in data["experience"]:
            _two_col(doc, [(job["company"], True, False)], job.get("dates", ""), size, text_w)
            _two_col(doc, [(job["role"], False, True)], job.get("location", ""), size, text_w, right_italic=True)
            for b in job.get("bullets", []):
                _bullet(doc, b, size)

    if data.get("education"):
        _section(doc, TITLES["education"], size)
        for ed in data["education"]:
            parts = [(ed["school"], True, False)]
            if ed.get("degree"):
                parts.append((", ", False, False))
                parts.append((ed["degree"], False, True))
            _two_col(doc, parts, ed.get("date", ""), size, text_w)

    if data.get("skills"):
        _section(doc, TITLES["skills"], size)
        for s in data["skills"]:
            p = doc.add_paragraph()
            _fmt(p)
            p.paragraph_format.left_indent = Inches(0.12)
            _run(p, f"{s['group']}: ", size, bold=True)
            rich(p, s["items"] if isinstance(s["items"], str) else ", ".join(s["items"]), size)
    return doc


# --------------------------------------------------------------------------- cover letter

def build_cover(body_md: str, contact: dict, title: str, size: float, margin: float):
    doc = _new_doc(margin)
    _header(doc, contact, title, size)
    p = doc.add_paragraph()
    _fmt(p, before=14, after=10)
    _run(p, dt.date.today().strftime("%B %d, %Y").replace(" 0", " "), size + 0.5)
    for para in [b.strip() for b in re.split(r"\n\s*\n", body_md.strip()) if b.strip()]:
        p = doc.add_paragraph()
        _fmt(p, after=8, line=1.1)
        lines = para.splitlines()
        for i, line in enumerate(lines):
            rich(p, line.strip(), size + 0.5)
            if i < len(lines) - 1:
                p.add_run().add_break()
    return doc


# --------------------------------------------------------------------------- pdf

def to_pdf(docx_path: Path) -> Path | None:
    pdf = docx_path.with_suffix(".pdf")
    try:
        from docx2pdf import convert  # needs Microsoft Word (Windows/macOS)
        import contextlib, io
        with contextlib.redirect_stderr(io.StringIO()):
            convert(str(docx_path), str(pdf))
        if pdf.exists():
            return pdf
    except Exception as e:  # noqa: BLE001
        print(f"  Word conversion unavailable ({type(e).__name__}); trying LibreOffice", file=sys.stderr)
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(docx_path.parent),
                        str(docx_path)], capture_output=True, check=False)
        if pdf.exists():
            return pdf
    print("  WARNING: no PDF converter found (install Word or LibreOffice). DOCX only.", file=sys.stderr)
    return None


def page_count(pdf: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(pdf)).pages)


# --------------------------------------------------------------------------- CLI

def render_resume(yaml_path: Path, out_dir: Path, pdf: bool = True) -> tuple[Path, Path | None, int | None]:
    data, contact = load_yaml(yaml_path), load_contact()
    out_dir.mkdir(parents=True, exist_ok=True)
    docx_path = out_dir / "resume.docx"
    pages = None
    pdf_path = None
    steps = FIT_STEPS if pdf else FIT_STEPS[:1]
    for size, margin in steps:
        build_resume(data, contact, size, margin).save(docx_path)
        if not pdf:
            break
        pdf_path = to_pdf(docx_path)
        if pdf_path is None:
            break
        pages = page_count(pdf_path)
        if pages <= MAX_PAGES:
            print(f"  fits at {size}pt, {margin}in margins")
            break
    return docx_path, pdf_path, pages


def render_cover(md_path: Path, out_dir: Path, title: str, pdf: bool = True) -> tuple[Path, Path | None]:
    contact = load_contact()
    docx_path = out_dir / "cover_letter.docx"
    build_cover(md_path.read_text(encoding="utf-8"), contact, title, float(setting("render.cover_font_pt", 10.5)),
                float(setting("render.cover_margin_in", 0.9))).save(docx_path)
    return docx_path, (to_pdf(docx_path) if pdf else None)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["resume", "cover", "base"])
    ap.add_argument("target", nargs="?", help="job folder (name, substring or path) or a .yaml/.md file")
    ap.add_argument("--out", help="output folder (default: next to the source)")
    ap.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()

    if a.kind == "base":
        src = profile_dir() / "base_resume.yaml"
        out = Path(a.out) if a.out else profile_dir() / "out"
        kind = "resume"
    else:
        if not a.target:
            ap.error("target is required")
        t = Path(a.target)
        if t.is_file():
            src = t
        else:
            src = resolve_job(a.target) / ("resume.yaml" if a.kind == "resume" else "cover_letter.md")
        out = Path(a.out) if a.out else src.parent
        kind = a.kind

    if kind == "resume":
        docx_path, pdf_path, pages = render_resume(src, out, pdf=not a.no_pdf)
        print(f"wrote {docx_path}" + (f"\nwrote {pdf_path} ({pages} page{'s' if pages != 1 else ''})" if pdf_path else ""))
        if pages and pages > MAX_PAGES:
            print("ERROR: resume is longer than resume.max_pages even at the tightest layout. Cut bullets or skills.",
                  file=sys.stderr)
            sys.exit(3)
    else:
        title = "Machine Learning Engineer"
        ry = src.parent / "resume.yaml"
        if ry.exists():
            title = load_yaml(ry).get("title", title)
        docx_path, pdf_path = render_cover(src, out, title, pdf=not a.no_pdf)
        print(f"wrote {docx_path}" + (f"\nwrote {pdf_path}" if pdf_path else ""))


if __name__ == "__main__":
    main()
