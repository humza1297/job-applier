"""Create jobs/<date>_<company>_<role>/ and register it in the tracker.

Usage:
    python tools/new_job_folder.py --company "Acme AI" --role "ML Engineer" [--location ..] [--url ..] [--jd-file jd.txt]
Prints the created folder path.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import jobs_dir, slugify  # noqa: E402
import tracker_db  # noqa: E402


def create(company: str, role: str, location: str = "", url: str = "", jd_text: str = "",
           date: str | None = None) -> Path:
    date = date or dt.date.today().isoformat()
    name = f"{date}_{slugify(company, 30)}_{slugify(role, 40)}"
    folder = jobs_dir() / name
    n = 2
    while folder.exists():
        folder = jobs_dir() / f"{name}-{n}"
        n += 1
    folder.mkdir(parents=True)
    header = f"# {role} — {company}\n\n- Location: {location or 'n/a'}\n- Posting: {url or 'n/a'}\n- Saved: {date}\n\n## Job description (verbatim)\n\n"
    (folder / "jd.md").write_text(header + (jd_text.strip() + "\n" if jd_text else ""), encoding="utf-8")
    tracker_db.upsert(folder.name, company=company, role=role, location=location, url=url, created=date)
    return folder


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--company", required=True)
    ap.add_argument("--role", required=True)
    ap.add_argument("--location", default="")
    ap.add_argument("--url", default="")
    ap.add_argument("--jd-file", help="text file holding the job description")
    a = ap.parse_args()
    jd = Path(a.jd_file).read_text(encoding="utf-8") if a.jd_file else ""
    print(create(a.company, a.role, a.location, a.url, jd))


if __name__ == "__main__":
    main()
