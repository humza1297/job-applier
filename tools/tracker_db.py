"""The application tracker's data store: <jobs dir>/applications.csv.

One row per job folder. Used by new_job_folder.py, fit_score.py, jobapplier.py and tracker.py.
Statuses and their meaning come from config.yaml → tracker.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from common import jobs_dir, setting

FIELDS = [
    "id",            # job folder name (unique)
    "created",       # YYYY-MM-DD
    "company",
    "role",
    "location",
    "url",           # job posting URL
    "fit_score",     # 0-100, blank until scored
    "status",        # one of config tracker.statuses
    "applied",       # "yes" / ""
    "applied_date",  # YYYY-MM-DD
    "notes",
]
DEFAULT_STATUSES = ["Drafting", "Ready", "Applied", "Interview", "Offer", "Rejected", "Skipped"]


def statuses() -> list[str]:
    return list(setting("tracker.statuses", DEFAULT_STATUSES))


def post_apply_statuses() -> set[str]:
    return set(setting("tracker.post_apply_statuses", ["Applied", "Interview", "Offer", "Rejected"]))


def csv_path() -> Path:
    return jobs_dir() / "applications.csv"


def read_rows() -> list[dict]:
    path = csv_path()
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return [{k: (r.get(k) or "") for k in FIELDS} for r in csv.DictReader(f)]


def write_rows(rows: list[dict]) -> None:
    path = csv_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in FIELDS})
    tmp.replace(path)


def upsert(row_id: str, **fields) -> dict:
    """Create or update a row. Unknown keys are ignored."""
    rows = read_rows()
    for r in rows:
        if r["id"] == row_id:
            break
    else:
        r = {k: "" for k in FIELDS}
        r.update(id=row_id, created=dt.date.today().isoformat(),
                 status=setting("tracker.initial_status", statuses()[0]))
        rows.append(r)
    for k, v in fields.items():
        if k in FIELDS and k != "id":
            r[k] = "" if v is None else str(v)
    _normalize(r)
    write_rows(rows)
    return r


def _normalize(r: dict) -> None:
    """Keep the Applied checkbox and the status consistent."""
    allowed = statuses()
    if r["status"] and r["status"] not in allowed:
        raise ValueError(f"Unknown status {r['status']!r}; use one of {allowed}")
    post_apply = post_apply_statuses()
    if r["applied"] == "yes":
        if r["status"] not in post_apply:
            r["status"] = setting("tracker.applied_status", "Applied")
        if not r["applied_date"]:
            r["applied_date"] = dt.date.today().isoformat()
    elif r["status"] in post_apply:
        r["applied"] = "yes"
        if not r["applied_date"]:
            r["applied_date"] = dt.date.today().isoformat()
    else:
        r["applied_date"] = ""
