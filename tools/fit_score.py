"""Compute the weighted fit score from the scorer's fit.json and apply the 90% gate.

fit.json (written by the fit-scorer prompt):
{
  "requirements": [
    {"id": 1, "text": "3+ years Python", "type": "must" | "nice",
     "match": "full" | "partial" | "none", "evidence": "acme-docai: ...", "note": "..."}
  ],
  "blockers": [{"text": "Requires Canadian citizenship", "severity": "hard" | "soft"}]
}

Rules: must = weight 2, nice = weight 1. full = 1.0, partial = 0.5, none = 0.
A match with empty evidence counts as none. Score = weighted credit / weighted total * 100.

Usage: python tools/fit_score.py <job> [--threshold 90]
Writes fit_score.json, updates the tracker, prints a markdown table.
Exit code: 0 = pass, 2 = below threshold or hard blocker.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import resolve_job, setting  # noqa: E402
import tracker_db  # noqa: E402

# All from config.yaml → gate
WEIGHT = dict(setting("gate.weights", {"must": 2, "nice": 1}))
CREDIT = {k: float(v) for k, v in setting("gate.credit", {"full": 1.0, "partial": 0.5, "none": 0.0}).items()}
THRESHOLD = float(setting("gate.threshold", 90))


def score(fit: dict, threshold: float = THRESHOLD) -> dict:
    reqs = fit.get("requirements", [])
    if not reqs:
        raise ValueError("fit.json has no requirements")
    total = earned = 0.0
    rows = []
    for r in reqs:
        w = WEIGHT.get(str(r.get("type", "must")).lower(), max(WEIGHT.values()))
        m = str(r.get("match", "none")).lower()
        if m not in CREDIT:
            raise ValueError(f"requirement {r.get('id')}: match must be full/partial/none, got {m!r}")
        if not str(r.get("evidence", "")).strip():
            m = "none"
        c = CREDIT[m]
        total += w
        earned += w * c
        rows.append({**r, "weight": w, "match": m, "credit": c})
    pct = round(earned / total * 100, 1)
    hard = [b for b in fit.get("blockers", []) if str(b.get("severity", "")).lower() == "hard"]
    return {
        "score": pct,
        "threshold": threshold,
        "passed": pct >= threshold and not hard,
        "hard_blockers": hard,
        "soft_blockers": [b for b in fit.get("blockers", []) if b not in hard],
        "matched": [r for r in rows if r["match"] == "full"],
        "partial": [r for r in rows if r["match"] == "partial"],
        "missing": [r for r in rows if r["match"] == "none"],
    }


def to_markdown(res: dict) -> str:
    lines = [f"**Fit score: {res['score']}%** (gate {res['threshold']}%) — "
             + ("PASS" if res["passed"] else "BELOW GATE / BLOCKED"), ""]
    for label, key in (("Matched", "matched"), ("Partial", "partial"), ("Missing", "missing")):
        items = res[key]
        lines.append(f"### {label} ({len(items)})")
        for r in items:
            ev = f" — {r.get('evidence')}" if r.get("evidence") and key != "missing" else ""
            lines.append(f"- [{r.get('type', 'must')}] {r.get('text')}{ev}")
        lines.append("")
    if res["hard_blockers"] or res["soft_blockers"]:
        lines.append("### Blockers")
        for b in res["hard_blockers"]:
            lines.append(f"- HARD: {b.get('text')}")
        for b in res["soft_blockers"]:
            lines.append(f"- soft: {b.get('text')}")
    return "\n".join(lines).rstrip() + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job")
    ap.add_argument("--threshold", type=float, default=THRESHOLD)
    a = ap.parse_args()
    job = resolve_job(a.job)
    fit = json.loads((job / "fit.json").read_text(encoding="utf-8"))
    res = score(fit, a.threshold)
    (job / "fit_score.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    tracker_db.upsert(job.name, fit_score=res["score"])
    print(to_markdown(res))
    sys.exit(0 if res["passed"] else 2)


if __name__ == "__main__":
    main()
