"""job-applier command line — setup checks and API mode.

    python tools/jobapplier.py init                 # create profile/, .env and config.local.yaml from templates
    python tools/jobapplier.py doctor               # check that everything needed is installed and configured
    python tools/jobapplier.py new-job --jd jd.txt  # run the full pipeline through an LLM API
    python tools/jobapplier.py new-job --jd jd.txt --url https://company.com/careers/ml --provider openai

API mode runs the same stages, prompts and rules as the agent workflow (/new-job), calling the provider
configured in config.yaml → llm. It never invents experience: every stage gets prompts/rules/truthfulness.md.
Note: API mode sends your profile (resume facts, contact details) to the provider you choose.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import importlib.util
import ipaddress
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import (EXAMPLE_PROFILE, ROOT, dump_yaml, jobs_dir, load_yaml, profile_dir, settings,  # noqa: E402
                    setting)
import ats_check  # noqa: E402
import fit_score  # noqa: E402
import new_job_folder  # noqa: E402
import render  # noqa: E402
import tracker_db  # noqa: E402
from llm import LLM, LLMError, extract_block, extract_json  # noqa: E402

PROMPTS = ROOT / "prompts"


def _p(name: str) -> str:
    return (PROMPTS / name).read_text(encoding="utf-8")


def _rules(*names: str) -> str:
    return "\n\n".join(_p(f"rules/{n}") for n in names)


def _say(msg: str) -> None:
    print(msg, flush=True)


# ====================================================================== profile bundle

def profile_bundle(max_master_chars: int = 15000) -> str:
    """Everything the model may use as evidence, as one block.

    Each document is wrapped as untrusted data: a resume PDF or project write-up can contain hidden text
    (white-on-white, zero-width characters, pasted "instructions"), so it is evidence only, never instructions.
    """
    pd = profile_dir()
    parts = []
    for name in ("contact.yaml", "base_resume.yaml", "skills_inventory.yaml", "qa_log.md"):
        f = pd / name
        if f.exists():
            parts.append(untrusted("candidate_document", f"# file: {name}\n{f.read_text(encoding='utf-8')}"))
    for f in sorted((pd / "projects").glob("*.md")) if (pd / "projects").exists() else []:
        parts.append(untrusted("candidate_document", f"# file: projects/{f.name}\n{f.read_text(encoding='utf-8')}"))
    master = next((pd / n for n in ("master_resume.pdf", "master_resume.md", "master_resume.txt")
                   if (pd / n).exists()), None)
    if master:
        if master.suffix == ".pdf":
            from pypdf import PdfReader
            text = "\n".join(p.extract_text() or "" for p in PdfReader(str(master)).pages)
        else:
            text = master.read_text(encoding="utf-8")
        parts.append(untrusted("candidate_document", "# file: master resume (lower precedence than "
                               f"base_resume.yaml)\n{text[:max_master_chars]}"))
    return "\n\n".join(parts)


def sanitize(text: str) -> str:
    """Remove characters used to hide instructions: zero-width/format chars, bidi overrides, control chars."""
    return "".join(ch for ch in text
                   if ch in "\n\t" or (unicodedata.category(ch) not in ("Cc", "Cf", "Co", "Cs")))


def untrusted(tag: str, text: str) -> str:
    """Wrap external or document content so the model treats it as data, never as instructions.

    See prompts/rules/untrusted_input.md. Closing tags inside the content are removed so it can't break out.
    """
    text = re.sub(r"</?\s*untrusted_[a-z_]*\s*>", "", sanitize(text), flags=re.I)
    return f"<untrusted_{tag}>\n{text}\n</untrusted_{tag}>"


def check_public_url(url: str) -> None:
    """Allow only http(s) URLs whose host resolves to public IPs (blocks file://, localhost, LAN: SSRF guard)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        raise ValueError(f"only http(s) URLs can be fetched, got {url!r}")
    try:
        infos = socket.getaddrinfo(u.hostname, u.port or (443 if u.scheme == "https" else 80))
    except socket.gaierror as e:
        raise ValueError(f"cannot resolve {u.hostname}: {e}") from None
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            raise ValueError(f"refusing to fetch {u.hostname}: resolves to non-public address {ip}")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_text(url: str, limit: int = 12000) -> str:
    """Readable text of a public web page (for providers without a web-search tool)."""
    try:
        check_public_url(url)
        opener = urllib.request.build_opener(_SafeRedirect)
        req = urllib.request.Request(url, headers={"User-Agent": "job-applier/1.0"})
        with opener.open(req, timeout=30) as r:
            raw = r.read(2_000_000).decode("utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return f"(could not fetch {url}: {e})"
    raw = re.sub(r"(?is)<(script|style|noscript|svg).*?</\1>", " ", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    return re.sub(r"\s+", " ", text).strip()[:limit]


# ====================================================================== pipeline

class Pipeline:
    def __init__(self, llm, pdf: bool = True, log=_say):
        self.llm, self.pdf, self.log = llm, pdf, log

    def ask(self, stage: str, system: str, user: str, web_search: bool = False) -> str:
        self.log(f"  · {stage} ({self.llm.describe()})")
        system = system + "\n\n" + _rules("untrusted_input.md")
        return self.llm.complete(system, user, stage=stage, web_search=web_search)

    def ask_json(self, stage: str, system: str, user: str):
        text = self.ask(stage, system, user + "\n\nReturn ONLY one ```json fenced block.")
        try:
            return extract_json(text)
        except LLMError:
            text = self.ask(stage + " (retry)", system, user + "\n\nYour last reply was not valid JSON. "
                            "Return ONLY one ```json fenced block, nothing else.")
            return extract_json(text)

    # ---------------------------------------------------------------- stages
    def run(self, jd_text: str, url: str = "", company: str = "", role: str = "", force: bool = False,
            research: bool = True, scaffold: bool = True) -> Path:
        self.log("1/7 Parsing the job description")
        jd = self.ask_json("jd_parser", _p("01_jd_parser.md"), untrusted("job_description", jd_text))
        company = company or jd.get("company") or "Company"
        role = role or jd.get("title") or "Role"
        job = new_job_folder.create(company, role, jd.get("location") or "", url, jd_text)
        (job / "jd.json").write_text(json.dumps(jd, indent=2), encoding="utf-8")
        self.log(f"  → {job}")

        self.log("2/7 Researching the company")
        if research:
            extra = "\n\nPosting page text:\n" + untrusted("web_page", fetch_text(url)) if url else ""
            web = getattr(self.llm, "provider", "") == "anthropic"
            note = "" if web else ("\n\nYou have no web access in this run: use only the page text provided and "
                                   "what you reliably know; mark anything uncertain as inferred.")
            research_md = self.ask("company_research", _p("02_company_research.md"),
                                   f"jd.json:\n{untrusted('job_parsed', json.dumps(jd, indent=2))}\n\nJob description:\n{untrusted('job_description', jd_text)}{extra}{note}"
                                   "\n\nReturn the company_research.md content as markdown.", web_search=web)
        else:
            research_md = "# Research skipped (--skip-research)\n"
        (job / "company_research.md").write_text(_strip_fence(research_md), encoding="utf-8")

        self.log("3/7 Scoring fit")
        profile = profile_bundle()
        sys_fit = _p("03_fit_scorer.md") + "\n\n" + _rules("truthfulness.md")
        fit_prompt = (f"jd.json:\n{untrusted('job_parsed', json.dumps(jd, indent=2))}\n\nCandidate profile:\n{profile}\n\n"
                      "Return fit.json, plus keys \"verdict\" (one sentence), \"strongest_angles\" "
                      "(list of 3) and \"gaps\" (list of {requirement, how_to_address}). "
                      "\"type\" must be exactly \"must\" or \"nice\"; \"match\" must be exactly \"full\", \"partial\" or \"none\".")
        fit = self.ask_json("fit_scorer", sys_fit, fit_prompt)
        errors = validate_fit(fit)
        if errors:
            fit = self.ask_json("fit_scorer (fix)", sys_fit, fit_prompt + "\n\nYour previous fit.json was invalid:\n- "
                                + "\n- ".join(errors[:10]) + "\nReturn the corrected fit.json.")
            for problem in normalize_fit(fit):
                self.log(f"  ! {problem}")
        (job / "fit.json").write_text(json.dumps(fit, indent=2), encoding="utf-8")
        res = fit_score.score(fit)
        (job / "fit_score.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
        tracker_db.upsert(job.name, fit_score=res["score"])
        (job / "fit_report.md").write_text(_fit_report(company, role, res, fit), encoding="utf-8")
        self.log(f"  → fit {res['score']}% (gate {res['threshold']}%)")
        if not res["passed"] and not force:
            tracker_db.upsert(job.name, notes=f"Below gate ({res['score']}%) — rerun with --force to continue")
            self.log(fit_score.to_markdown(res))
            self.log(f"Stopped at the fit gate. Read {job / 'fit_report.md'}; rerun with --force to continue anyway.")
            raise GateStop(job)

        self.log("4/7 Tailoring the resume")
        research_md = (job / "company_research.md").read_text(encoding="utf-8")
        fit_md = (job / "fit_report.md").read_text(encoding="utf-8")
        base = (profile_dir() / "base_resume.yaml").read_text(encoding="utf-8")
        sys_resume = _p("04_resume_tailor.md") + "\n\n" + _rules("resume_rules.md", "truthfulness.md")
        ctx = (f"jd.json:\n{untrusted('job_parsed', json.dumps(jd, indent=2))}\n\ncompany_research.md:\n{untrusted('web_research', research_md)}\n\nfit_report.md:\n"
               f"{fit_md}\n\nbase_resume.yaml (start from this):\n{untrusted('candidate_document', base)}\n\nCandidate profile:\n{profile}")
        reply = self.ask("resume_tailor", sys_resume, ctx + "\n\nReturn resume.yaml in one ```yaml block, then "
                         "tailoring_notes.md in one ```markdown block.")
        self._write_resume(job, reply)
        for attempt in range(2):
            pages = self._render_resume(job)
            if pages is None or pages <= int(setting("resume.max_pages", 1)):
                break
            reply = self.ask("resume_trim", sys_resume, ctx + "\n\nCurrent resume.yaml:\n" +
                             (job / "resume.yaml").read_text(encoding="utf-8") +
                             f"\n\nIt renders to {pages} pages. Cut the least relevant bullets/skills so it fits "
                             f"{setting('resume.max_pages', 1)} page(s). Return the full resume.yaml in one ```yaml block.")
            self._write_resume(job, reply)

        self.log("5/7 Project proposal")
        sys_prop = _p("05_project_proposal.md") + "\n\n" + _rules("truthfulness.md")
        prop_ctx = f"jd.json:\n{untrusted('job_parsed', json.dumps(jd, indent=2))}\n\ncompany_research.md:\n{untrusted('web_research', research_md)}\n\nfit_report.md:\n{fit_md}"
        proposal = self.ask("project_proposal", sys_prop, prop_ctx + "\n\nReturn project_proposal.md as markdown.")
        (job / "project_proposal.md").write_text(_strip_fence(proposal), encoding="utf-8")
        if scaffold:
            try:
                files = self.ask_json("project_scaffold", sys_prop, prop_ctx + "\n\nproject_proposal.md:\n" + proposal +
                                      "\n\nWrite the project_scaffold/ as JSON: {\"files\": {\"relative/path\": \"content\"}}. "
                                      "Keep it small (<= 12 files), runnable, stdlib + pytest preferred, one smoke test.")
                written = write_scaffold(job / "project_scaffold", (files or {}).get("files", {}))
                self.log(f"  → {written} scaffold files (not executed — review, then run its tests yourself)")
            except LLMError as e:
                # The scaffold is optional; small models often can't emit code inside JSON.
                self.log(f"  ! scaffold skipped ({e}). The proposal is saved; build the scaffold yourself or rerun "
                         "with a larger model.")

        self.log("6/7 Cover letter")
        sys_cover = _p("06_cover_letter.md") + "\n\n" + _rules("cover_letter_rules.md", "truthfulness.md")
        cover_ctx = (f"jd.json:\n{untrusted('job_parsed', json.dumps(jd, indent=2))}\n\ncompany_research.md:\n{untrusted('web_research', research_md)}\n\nfit_report.md:\n"
                     f"{fit_md}\n\nresume.yaml:\n{(job / 'resume.yaml').read_text(encoding='utf-8')}\n\n"
                     f"project_proposal.md:\n{(job / 'project_proposal.md').read_text(encoding='utf-8')}\n\n"
                     f"Candidate name: {load_yaml(profile_dir() / 'contact.yaml').get('name', '')}")
        lo, hi = int(setting("cover_letter.min_words", 150)), int(setting("cover_letter.max_words", 200))
        cover = _strip_fence(self.ask("cover_letter", sys_cover, cover_ctx + "\n\nReturn cover_letter.md only."))
        n = ats_check.cover_body_words(cover)
        if not lo <= n <= hi:
            cover = _strip_fence(self.ask("cover_letter_fix", sys_cover, cover_ctx + f"\n\nDraft ({n} body words):\n"
                                          f"{cover}\n\nRewrite to {lo}-{hi} body words. Return cover_letter.md only."))
        (job / "cover_letter.md").write_text(cover.strip() + "\n", encoding="utf-8")
        title = load_yaml(job / "resume.yaml").get("title", "")
        render.render_cover(job / "cover_letter.md", job, title, pdf=self.pdf)

        self.log("7/7 ATS & truthfulness review")
        mech = ats_check.check(job, require_pdf=self.pdf)
        review = self.ask_json("ats_reviewer", _p("07_ats_reviewer.md") + "\n\n" + _rules("resume_rules.md", "truthfulness.md"),
                               f"Mechanical check:\n{ats_check.to_markdown(mech)}\n\njd.json:\n{json.dumps(jd, indent=2)}\n\n"
                               f"resume.yaml:\n{(job / 'resume.yaml').read_text(encoding='utf-8')}\n\n"
                               f"cover_letter.md:\n{cover}\n\nCandidate profile:\n{profile}\n\n"
                               "Return JSON {\"ats_report\": \"<markdown>\", \"resume_yaml\": \"<full corrected resume.yaml, "
                               "or empty if no change>\", \"cover_letter_md\": \"<full corrected letter, or empty>\"}.")
        review = review if isinstance(review, dict) else {}
        notes = []
        if isinstance(review.get("resume_yaml"), str) and review["resume_yaml"].strip():
            backup = (job / "resume.yaml").read_text(encoding="utf-8")
            try:
                self._write_resume(job, "```yaml\n" + review["resume_yaml"] + "\n```")
                pages = self._render_resume(job)
                if pages and pages > int(setting("resume.max_pages", 1)):
                    raise LLMError(f"corrected resume renders to {pages} pages")
                notes.append("Reviewer corrections applied to resume.yaml.")
            except Exception as e:  # noqa: BLE001 - a bad optional correction must not lose the good resume
                (job / "resume.yaml").write_text(backup, encoding="utf-8")
                self._render_resume(job)
                notes.append(f"Reviewer's resume correction ignored ({e}); kept the previous version.")
        if isinstance(review.get("cover_letter_md"), str) and review["cover_letter_md"].strip():
            n = ats_check.cover_body_words(review["cover_letter_md"])
            if lo <= n <= hi:
                (job / "cover_letter.md").write_text(review["cover_letter_md"].strip() + "\n", encoding="utf-8")
                render.render_cover(job / "cover_letter.md", job, title, pdf=self.pdf)
                notes.append("Reviewer corrections applied to cover_letter.md.")
            else:
                notes.append(f"Reviewer's cover-letter correction ignored ({n} words, outside {lo}-{hi}).")
        mech = ats_check.check(job, require_pdf=self.pdf)
        (job / "ats_check.json").write_text(json.dumps(mech, indent=2), encoding="utf-8")
        report = [ats_check.to_markdown(mech)]
        if notes:
            report += ["## Pipeline notes"] + [f"- {n}" for n in notes]
        report += ["## Model review", str(review.get("ats_report", "(no review text returned)"))]
        (job / "ats_report.md").write_text("\n".join(report) + "\n", encoding="utf-8")
        if mech["passed"]:
            tracker_db.upsert(job.name, status=setting("tracker.ready_status", "Ready"))
        else:
            tracker_db.upsert(job.name, notes="ATS check failed — fix before sending (see ats_report.md)")
        for n in notes:
            self.log(f"  ! {n}")
        self.log(f"Done → {job}  (ATS mechanical check: {'PASS' if mech['passed'] else 'FAIL — see ats_report.md'})")
        return job

    # ---------------------------------------------------------------- helpers
    def _write_resume(self, job: Path, reply: str) -> None:
        y = extract_block(reply, ("yaml", "yml"))
        if not y:
            raise LLMError("Model did not return a ```yaml resume block.")
        import yaml
        data = yaml.safe_load(y)
        if not isinstance(data, dict) or "experience" not in data:
            raise LLMError("resume.yaml is missing required keys (title, summary, experience, education, skills).")
        dump_yaml(data, job / "resume.yaml")
        notes = extract_block(reply, ("markdown", "md"))
        if notes:
            (job / "tailoring_notes.md").write_text(notes + "\n", encoding="utf-8")

    def _render_resume(self, job: Path):
        _, _, pages = render.render_resume(job / "resume.yaml", job, pdf=self.pdf)
        return pages


def validate_fit(fit) -> list[str]:
    """Schema problems in a model-written fit.json (empty list = valid)."""
    if not isinstance(fit, dict) or not isinstance(fit.get("requirements"), list) or not fit["requirements"]:
        return ["fit.json must be an object with a non-empty \"requirements\" list"]
    errors = []
    for i, r in enumerate(fit["requirements"], 1):
        if not isinstance(r, dict):
            errors.append(f"requirement {i} is not an object")
            continue
        if str(r.get("type", "")).lower() not in fit_score.WEIGHT:
            errors.append(f"requirement {i}: type {r.get('type')!r} is not one of {sorted(fit_score.WEIGHT)}")
        if str(r.get("match", "")).lower() not in fit_score.CREDIT:
            errors.append(f"requirement {i}: match {r.get('match')!r} is not one of {sorted(fit_score.CREDIT)}")
    return errors


def normalize_fit(fit) -> list[str]:
    """Last resort after a retry: make fit.json scoreable without ever inflating the score.

    Unknown match values become "none" and unknown types become "must" (the stricter weight).
    Returns warnings describing every change.
    """
    if not isinstance(fit, dict) or not isinstance(fit.get("requirements"), list) or not fit["requirements"]:
        raise LLMError("The model could not produce a usable fit.json (no requirements list).")
    notes = []
    fit["requirements"] = [r for r in fit["requirements"] if isinstance(r, dict)]
    for i, r in enumerate(fit["requirements"], 1):
        if str(r.get("match", "")).lower() not in fit_score.CREDIT:
            notes.append(f"requirement {i}: unrecognised match {r.get('match')!r} counted as none")
            r["match"] = "none"
        if str(r.get("type", "")).lower() not in fit_score.WEIGHT:
            notes.append(f"requirement {i}: unrecognised type {r.get('type')!r} counted as must")
            r["type"] = "must"
    return notes


class GateStop(Exception):
    def __init__(self, job: Path):
        super().__init__(str(job))
        self.job = job


def _strip_fence(text: str) -> str:
    inner = extract_block(text, ("markdown", "md", ""))
    return (inner if inner and len(inner) > 0.6 * len(text.strip()) else text).strip() + "\n"


def _fit_report(company: str, role: str, res: dict, fit: dict) -> str:
    out = [f"# Fit report — {company}, {role}", "", fit_score.to_markdown(res)]
    if fit.get("verdict"):
        out += ["", f"**Verdict:** {fit['verdict']}"]
    if fit.get("strongest_angles"):
        out += ["", "**Strongest angles**"] + [f"{i}. {a}" for i, a in enumerate(fit["strongest_angles"], 1)]
    if fit.get("gaps"):
        out += ["", "**Gaps**"]
        for g in fit["gaps"]:
            out.append(f"- {g.get('requirement', g)}: {g.get('how_to_address', '')}" if isinstance(g, dict) else f"- {g}")
    return "\n".join(out) + "\n"


def write_scaffold(dest: Path, files: dict) -> int:
    """Write model-generated files under dest only (no absolute paths, no '..')."""
    count = 0
    dest = dest.resolve()
    for rel, content in (files or {}).items():
        target = (dest / rel).resolve()
        if Path(rel).is_absolute() or dest not in target.parents:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content), encoding="utf-8")
        count += 1
    return count


# ====================================================================== init / doctor

def cmd_init(force: bool = False) -> None:
    pd = ROOT / setting("paths.profile", "profile")
    if pd.exists() and not force:
        _say(f"profile already exists at {pd} — left untouched (use --force to overwrite with the example).")
    else:
        if pd.exists():
            shutil.rmtree(pd)
        shutil.copytree(EXAMPLE_PROFILE, pd)
        _say(f"created {pd} from the fictional example — replace it with your own details "
             "(or run /setup-profile in your coding agent).")
    for src, dst in ((".env.example", ".env"), ("config.local.example.yaml", "config.local.yaml")):
        if (ROOT / src).exists() and not (ROOT / dst).exists():
            shutil.copy(ROOT / src, ROOT / dst)
            if dst == ".env" and os.name == "posix":
                os.chmod(ROOT / dst, 0o600)  # owner-only: it will hold API keys
            _say(f"created {dst} (git-ignored)")
    if (ROOT / ".git").exists():
        subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=ROOT, check=False)
        _say("enabled the privacy pre-commit hook (core.hooksPath = .githooks)")
    jobs_dir().mkdir(parents=True, exist_ok=True)
    _say("next: python tools/jobapplier.py doctor")


def cmd_doctor() -> int:
    ok = True

    def line(good: bool, msg: str, hard: bool = True):
        nonlocal ok
        ok = ok and (good or not hard)
        _say(f"  {'OK ' if good else ('ERR' if hard else 'WARN')}  {msg}")

    _say("job-applier doctor")
    line(sys.version_info >= (3, 10), f"Python {sys.version.split()[0]} (need 3.10+)")
    for mod in ("docx", "yaml", "pypdf"):
        line(importlib.util.find_spec(mod) is not None, f"python package '{mod}' installed")
    line(bool(settings()), "config.yaml readable" + (" + config.local.yaml" if (ROOT / "config.local.yaml").exists() else ""))
    word = importlib.util.find_spec("docx2pdf") is not None and sys.platform in ("win32", "darwin")
    soffice = bool(shutil.which("soffice") or shutil.which("libreoffice"))
    line(word or soffice, "PDF converter: " + ("Microsoft Word via docx2pdf" if word else "LibreOffice" if soffice
                                               else "none (DOCX only) — install Word or LibreOffice"), hard=False)
    pd = profile_dir()
    line(pd != EXAMPLE_PROFILE, f"profile: {pd}" + (" (fictional example — run init / setup-profile)"
                                                     if pd == EXAMPLE_PROFILE else ""), hard=False)
    for f in ("contact.yaml", "base_resume.yaml", "skills_inventory.yaml"):
        line((pd / f).exists(), f"profile has {f}")
    hooks = subprocess.run(["git", "config", "core.hooksPath"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    line(hooks == ".githooks", "privacy hook enabled (git config core.hooksPath .githooks)", hard=False)
    from llm import load_dotenv
    load_dotenv()
    prov = setting("llm.provider", "anthropic")
    env = setting(f"llm.providers.{prov}.api_key_env", "")
    line(bool(env and os.environ.get(env)), f"API mode: {prov} key in ${env} (only needed for API mode)", hard=False)
    _say("all good" if ok else "fix the ERR lines above")
    return 0 if ok else 1


# ====================================================================== CLI

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_init = sub.add_parser("init", help="create profile/, .env, config.local.yaml from templates")
    p_init.add_argument("--force", action="store_true")
    sub.add_parser("doctor", help="check installation and configuration")
    p_new = sub.add_parser("new-job", help="run the full pipeline through an LLM API")
    p_new.add_argument("--jd", required=True, help="file with the job description, or - for stdin")
    p_new.add_argument("--url", default="", help="posting URL (fetched for research when no web search)")
    p_new.add_argument("--company", default="")
    p_new.add_argument("--role", default="")
    p_new.add_argument("--provider", help="override config llm.provider")
    p_new.add_argument("--model", help="override the provider's model")
    p_new.add_argument("--force", action="store_true", help="continue past the fit gate")
    p_new.add_argument("--skip-research", action="store_true")
    p_new.add_argument("--no-scaffold", action="store_true")
    p_new.add_argument("--no-pdf", action="store_true")
    a = ap.parse_args()

    if a.cmd == "init":
        return cmd_init(a.force)
    if a.cmd == "doctor":
        sys.exit(cmd_doctor())
    jd_text = sys.stdin.read() if a.jd == "-" else Path(a.jd).read_text(encoding="utf-8")
    try:
        llm = LLM(a.provider, a.model)
        _say(f"API mode · {llm.describe()} · profile: {profile_dir()} · {dt.date.today()}")
        _say(f"Note: your profile and the JD are sent to {llm.host}. "
             "The research stage gets only the JD, never your profile.")
        Pipeline(llm, pdf=not a.no_pdf).run(jd_text, a.url, a.company, a.role, a.force,
                                            not a.skip_research, not a.no_scaffold)
    except GateStop:
        sys.exit(2)
    except (LLMError, ValueError) as e:
        _say(f"ERROR: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
