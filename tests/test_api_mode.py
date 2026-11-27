"""API mode, config and tracker config — all offline (MockLLM, fictional example profile)."""
import json

import pytest
import yaml

import common
import jobapplier
import tracker
import tracker_db
from common import load_yaml, profile_dir
from llm import LLMError, MockLLM, extract_json

COVER = "Dear Northwind Hiring Team,\n\n" + " ".join(["word"] * 170) + "\n\nBest regards,\nAlex Rivera"


def responder(fit_match="full"):
    base = (profile_dir() / "base_resume.yaml").read_text(encoding="utf-8")

    def respond(stage, system, user):
        if stage.startswith("jd_parser"):
            return '```json\n' + json.dumps({"company": "Northwind", "title": "ML Engineer", "location": "Toronto",
                                             "must_have": ["Python", "PyTorch"], "nice_to_have": ["AWS"],
                                             "keywords": []}) + '\n```'
        if stage == "company_research":
            return "# Northwind — research\n\nThey build document AI."
        if stage.startswith("fit_scorer"):
            reqs = [{"id": i, "text": t, "type": ty, "match": fit_match, "evidence": "northwind-docai"}
                    for i, (t, ty) in enumerate([("Python", "must"), ("PyTorch", "must"), ("AWS", "nice")], 1)]
            return "```json\n" + json.dumps({"requirements": reqs, "blockers": [], "verdict": "Strong.",
                                             "strongest_angles": ["a", "b", "c"], "gaps": []}) + "\n```"
        if stage.startswith("resume"):
            return f"```yaml\n{base}\n```\n\n```markdown\nAnchor: Northwind.\n```"
        if stage == "project_proposal":
            return "# DocBench — for Northwind\n\nA small benchmark."
        if stage.startswith("project_scaffold"):
            return '```json\n{"files": {"README.md": "# DocBench", "src/main.py": "print(1)", "../escape.txt": "x"}}\n```'
        if stage.startswith("cover_letter"):
            return COVER
        if stage.startswith("ats_reviewer"):
            return '```json\n{"ats_report": "## Review\\nAll traced.", "resume_yaml": "", "cover_letter_md": ""}\n```'
        raise AssertionError(f"unexpected stage {stage}")
    return respond


def test_full_api_pipeline_offline():
    llm = MockLLM(responder())
    logs = []
    job = jobapplier.Pipeline(llm, pdf=False, log=logs.append).run("We need an ML engineer…", url="")
    for f in ("jd.json", "company_research.md", "fit.json", "fit_report.md", "resume.yaml", "resume.docx",
              "tailoring_notes.md", "project_proposal.md", "cover_letter.md", "cover_letter.docx", "ats_report.md"):
        assert (job / f).exists(), f
    assert (job / "project_scaffold" / "src" / "main.py").exists()
    assert not (job / "escape.txt").exists()                       # path traversal blocked
    assert "All traced." in (job / "ats_report.md").read_text(encoding="utf-8")
    row = next(r for r in tracker_db.read_rows() if r["id"] == job.name)
    assert row["status"] == "Ready" and row["fit_score"] == "100.0" and row["company"] == "Northwind"
    stages = [s for s, _ in llm.calls]
    assert stages[:3] == ["jd_parser", "company_research", "fit_scorer"]


def test_api_pipeline_stops_at_gate():
    llm = MockLLM(responder(fit_match="partial"))
    with pytest.raises(jobapplier.GateStop) as e:
        jobapplier.Pipeline(llm, pdf=False, log=lambda m: None).run("JD")
    job = e.value.job
    assert (job / "fit_report.md").exists() and not (job / "resume.yaml").exists()
    assert "resume_tailor" not in [s for s, _ in llm.calls]


def test_truthfulness_rules_sent_to_generators():
    seen = {}
    base = responder()

    def spy(stage, system, user):
        seen[stage] = system
        return base(stage, system, user)
    jobapplier.Pipeline(MockLLM(spy), pdf=False, log=lambda m: None).run("JD")
    for stage in ("fit_scorer", "resume_tailor", "cover_letter", "ats_reviewer"):
        assert "Truthfulness rules" in seen[stage], stage


def test_extract_json_variants():
    assert extract_json('blah ```json\n{"a": 1}\n``` blah') == {"a": 1}
    assert extract_json('here {"b": 2} done') == {"b": 2}
    with pytest.raises(LLMError):
        extract_json("no json here")


def test_profile_bundle_has_evidence_but_example_only():
    text = jobapplier.profile_bundle()
    assert "base_resume.yaml" in text and "projects/northwind-docai.md" in text


def test_config_local_overrides(tmp_path, monkeypatch):
    base = tmp_path / "config.yaml"
    base.write_text(yaml.safe_dump({"gate": {"threshold": 90}, "tracker": {"title": "T", "port": 1}}), encoding="utf-8")
    (tmp_path / "config.local.yaml").write_text(yaml.safe_dump({"tracker": {"port": 9999}}), encoding="utf-8")
    monkeypatch.setenv("JOBAPPLIER_CONFIG", str(base))
    assert common.setting("tracker.port") == 9999
    assert common.setting("tracker.title") == "T"
    assert common.setting("gate.threshold") == 90
    assert common.setting("missing.key", "dflt") == "dflt"


def test_tracker_statuses_and_cards_come_from_config(tmp_path, monkeypatch):
    cfg = load_yaml(common.ROOT / "config.yaml")
    cfg["tracker"]["statuses"] = ["Todo", "Sent", "Won"]
    cfg["tracker"]["post_apply_statuses"] = ["Sent", "Won"]
    cfg["tracker"]["applied_status"] = "Sent"
    cfg["tracker"]["initial_status"] = "Todo"
    cfg["tracker"]["title"] = "My Hunt"
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    monkeypatch.setenv("JOBAPPLIER_CONFIG", str(path))
    r = tracker_db.upsert("x", company="A")
    assert r["status"] == "Todo"
    assert tracker_db.upsert("x", applied="yes")["status"] == "Sent"
    ui = tracker.ui_config()
    assert ui["title"] == "My Hunt" and ui["statuses"] == ["Todo", "Sent", "Won"] and ui["stat_cards"]


def test_tracker_reads_identity_from_jd_header(tmp_path):
    d = tmp_path / "2026-01-02_x_y"
    d.mkdir()
    (d / "jd.md").write_text("# Data Scientist — Globex Corp\n\ntext", encoding="utf-8")
    assert tracker._identity_from_folder(d) == {"role": "Data Scientist", "company": "Globex Corp"}


def test_invalid_fit_is_retried_then_normalized_conservatively():
    base = responder()
    attempts = []

    def flaky(stage, system, user):
        if stage.startswith("fit_scorer"):
            attempts.append(stage)
            reqs = [{"id": 1, "text": "Python", "type": "required", "match": "strong", "evidence": "x"},
                    {"id": 2, "text": "AWS", "type": "nice", "match": "full", "evidence": "x"}]
            return "```json\n" + json.dumps({"requirements": reqs}) + "\n```"
        return base(stage, system, user)
    logs = []
    with pytest.raises(jobapplier.GateStop) as e:
        jobapplier.Pipeline(MockLLM(flaky), pdf=False, log=logs.append).run("JD")
    assert attempts == ["fit_scorer", "fit_scorer (fix)"]
    fit = json.loads((e.value.job / "fit.json").read_text(encoding="utf-8"))
    assert fit["requirements"][0]["match"] == "none" and fit["requirements"][0]["type"] == "must"
    assert any("counted as none" in m for m in logs)
