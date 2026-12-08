import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

import ats_check
import fit_score
import new_job_folder
import privacy_guard
import render
import tracker
import tracker_db
from common import load_contact, load_yaml, profile_dir, resolve_job


# --------------------------------------------------------------------------- fit score

def req(i, typ, match, evidence="x"):
    return {"id": i, "text": f"req{i}", "type": typ, "match": match, "evidence": evidence}


def test_fit_score_weights_must_double():
    fit = {"requirements": [req(1, "must", "full"), req(2, "nice", "none")]}
    assert fit_score.score(fit)["score"] == pytest.approx(66.7)


def test_fit_score_partial_counts_half_and_gate():
    fit = {"requirements": [req(1, "must", "full"), req(2, "must", "partial")]}
    res = fit_score.score(fit)
    assert res["score"] == 75.0 and not res["passed"]


def test_fit_score_no_evidence_means_none():
    fit = {"requirements": [req(1, "must", "full", evidence="  ")]}
    res = fit_score.score(fit)
    assert res["score"] == 0 and res["missing"][0]["match"] == "none"


def test_fit_score_hard_blocker_fails_even_at_100():
    fit = {"requirements": [req(1, "must", "full")], "blockers": [{"text": "citizenship", "severity": "hard"}]}
    res = fit_score.score(fit)
    assert res["score"] == 100 and not res["passed"]
    assert "HARD: citizenship" in fit_score.to_markdown(res)


def test_fit_score_rejects_bad_match_value():
    with pytest.raises(ValueError):
        fit_score.score({"requirements": [req(1, "must", "yes")]})


# --------------------------------------------------------------------------- tracker db / job folders

def test_new_job_folder_creates_and_registers():
    folder = new_job_folder.create("Acme AI, Inc.", "Senior ML Engineer", "Toronto", "https://x", "JD text",
                                   date="2026-11-26")
    assert folder.name == "2026-11-26_acme-ai-inc_senior-ml-engineer"
    assert "JD text" in (folder / "jd.md").read_text(encoding="utf-8")
    rows = tracker_db.read_rows()
    assert rows[0]["company"] == "Acme AI, Inc." and rows[0]["status"] == "Drafting"
    again = new_job_folder.create("Acme AI, Inc.", "Senior ML Engineer", date="2026-11-26")
    assert again.name.endswith("-2")
    assert resolve_job("acme-ai-inc_senior-ml-engineer-2") == again


def test_applied_checkbox_and_status_stay_consistent():
    tracker_db.upsert("j1", company="A", role="R")
    r = tracker_db.upsert("j1", applied="yes")
    assert r["status"] == "Applied" and r["applied_date"]
    r = tracker_db.upsert("j1", status="Interview")
    assert r["applied"] == "yes"
    r = tracker_db.upsert("j1", applied="", status="Ready")
    assert r["applied_date"] == ""
    with pytest.raises(ValueError):
        tracker_db.upsert("j1", status="Bogus")


# --------------------------------------------------------------------------- privacy guard

def test_privacy_guard_blocks_personal_paths_and_strings():
    needles = ["alex.rivera@example.com", "5550102030"]
    files = {"profile/contact.yaml": "", "README.md": "call 555-010-2030", "tools/x.py": "clean",
             "jobs\\a\\resume.yaml": ""}
    problems = privacy_guard.find_leaks(files, needles)
    assert len(problems) == 3
    assert not any("tools/x.py" in p for p in problems)


def test_privacy_guard_reads_contact(tmp_path):
    (tmp_path / "c.yaml").write_text("name: Alex Rivera\nemail: a@b.com\nphone: 555-010-2030\n"
                                     "linkedin: https://linkedin.com/in/alex-r/\n", encoding="utf-8")
    s = privacy_guard.sensitive_strings(tmp_path / "c.yaml")
    assert "5550102030" in s and "alex-r" in s and "Alex Rivera" in s


# --------------------------------------------------------------------------- render + ats check

def test_example_profile_is_used_and_valid():
    assert profile_dir().name == "profile.example"
    assert load_contact()["name"] == "Alex Rivera"


def test_render_docx_and_ats_check(tmp_path):
    job = new_job_folder.create("Northwind", "ML Engineer", date="2026-11-26")
    data = load_yaml(profile_dir() / "base_resume.yaml")
    render.build_resume(data, load_contact(), 10, 0.6).save(job / "resume.docx")
    import yaml
    (job / "resume.yaml").write_text(yaml.safe_dump(data), encoding="utf-8")
    (job / "jd.json").write_text(json.dumps({
        "title": "ML Engineer", "must_have": ["Python", "PyTorch", "Hugging Face|Transformers", "Kubernetes|k8s"],
        "nice_to_have": ["C++"], "keywords": ["MLflow"]}), encoding="utf-8")
    words = " ".join(["word"] * 170)
    (job / "cover_letter.md").write_text(f"Dear Team,\n\n{words}\n\nBest regards,\nAlex Rivera", encoding="utf-8")

    res = ats_check.check(job)
    checks = {c["check"]: c for c in res["checks"]}
    assert checks["No tables / images / text boxes"]["ok"]
    assert checks["Email in text or linked"]["ok"] and checks["Phone in text"]["ok"]
    assert checks["Summary sentences <= 20 words"]["ok"]
    assert checks["Cover letter 150-200 words"]["ok"]
    assert res["missing_keywords"]["must"] == ["Kubernetes|k8s"]
    assert res["keyword_coverage"]["must"] == 75.0
    assert not checks["PDF rendered"]["ok"]  # no PDF in this unit test → hard fail reported


def test_render_markup_and_plain():
    assert render.plain("Cut cost **12x** via [MLflow](https://x)") == "Cut cost 12x via MLflow"


def test_keyword_boundaries():
    t = ats_check.normalize("Python, C++ and Node.js; Rust")
    assert ats_check.has_keyword(t, "C++") and ats_check.has_keyword(t, "node.js")
    assert not ats_check.has_keyword(t, "R")
    assert not ats_check.has_keyword(ats_check.normalize("pythonic"), "python")


def test_summary_rule_flags_long_sentence(tmp_path):
    job = new_job_folder.create("X", "Y", date="2026-11-26")
    (job / "resume.yaml").write_text("summary:\n  - " + " ".join(["w"] * 21) + "\n", encoding="utf-8")
    checks = {c["check"]: c for c in ats_check.check(job)["checks"]}
    assert not checks["Summary sentences <= 20 words"]["ok"]


# --------------------------------------------------------------------------- tracker server

@pytest.fixture
def server():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), tracker.Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _get(url):
    with urllib.request.urlopen(url) as r:
        return r.status, r.read()


def _post(url, data):
    rq = urllib.request.Request(url, data=json.dumps(data).encode(), method="POST",
                                headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_tracker_api_roundtrip(server):
    job = new_job_folder.create("Acme", "MLE", date="2026-11-26")
    (job / "resume.pdf").write_bytes(b"%PDF-fake")
    # a folder created by hand (not in the CSV) is picked up automatically
    (job.parent / "2026-11-20_globex_ai-engineer").mkdir()

    code, body = _get(server + "/api/applications")
    data = json.loads(body)
    assert code == 200 and len(data["rows"]) == 2
    acme = next(r for r in data["rows"] if r["company"] == "Acme")
    assert [f["name"] for f in acme["files"]] == ["resume.pdf", "jd.md"]

    code, row = _post(server + f"/api/applications/{job.name}", {"applied": True, "id": "hacked"})
    assert code == 200 and row["applied"] == "yes" and row["status"] == "Applied" and row["id"] == job.name
    code, row = _post(server + f"/api/applications/{job.name}", {"applied": False})
    assert row["status"] == "Ready" and row["applied"] == ""
    code, err = _post(server + f"/api/applications/{job.name}", {"status": "Nope"})
    assert code == 400
    code, _ = _post(server + "/api/applications/unknown", {"notes": "x"})
    assert code == 404

    assert _get(server + f"/files/{job.name}/resume.pdf")[1] == b"%PDF-fake"
    with pytest.raises(urllib.error.HTTPError):
        _get(server + "/files/../../README.md")
    assert b"Application Tracker" in _get(server + "/")[1]


def test_labels_contact_style_links_without_visible_address(tmp_path):
    contact = {**load_contact(), "contact_style": "labels"}
    data = load_yaml(profile_dir() / "base_resume.yaml")
    path = tmp_path / "r.docx"
    render.build_resume(data, contact, 10, 0.6).save(path)
    text, flags = ats_check.docx_text_and_flags(path)
    assert "Email | LinkedIn | GitHub" in text.splitlines()[2]
    assert contact["email"] not in text
    assert f"mailto:{contact['email']}" in flags["links"]
    assert contact["linkedin"] in flags["links"] and contact["github"] in flags["links"]
    assert any(l.startswith("tel:+1") for l in flags["links"])


def test_skills_net_and_banned_words(tmp_path):
    job = new_job_folder.create("Acme", "MLE", date="2026-12-08")
    resume = {"summary": ["Built things."], "skills": [{"group": "ML", "items": "PyTorch"}],
              "experience": [{"company": "X", "role": "Y", "bullets": ["Used Docker for client demos and a POC."]}]}
    import yaml
    (job / "resume.yaml").write_text(yaml.safe_dump(resume), encoding="utf-8")
    render.build_resume(resume, load_contact(), 10, 0.6).save(job / "resume.docx")
    (job / "jd.json").write_text(json.dumps({"must_have": ["PyTorch", "Docker"], "keywords": ["Kubernetes"]}),
                                 encoding="utf-8")
    res = ats_check.check(job, require_pdf=False)
    checks = {c["check"]: c for c in res["checks"]}
    assert res["skills_section_missing"] == ["Docker"]                 # in a bullet, not in Skills
    assert not checks["No 'demo'/'POC' wording"]["ok"]
    assert "demo" in checks["No 'demo'/'POC' wording"]["detail"] and "poc" in checks["No 'demo'/'POC' wording"]["detail"]


def test_word_count_treats_numbers_as_one_word():
    assert ats_check.word_count("cut cost from $18.68 to $0.61 per 1,000 pages") == 9
    assert ats_check.word_count("one,two") == 2
