"""Stop personal data from reaching git.

Blocks: any staged path under profile/ or jobs/, and any staged file whose text contains
your email, phone, LinkedIn handle or full name (read from profile/contact.yaml, so this
script itself holds no personal data).

Usage:
    python tools/privacy_guard.py --staged          # pre-commit hook
    python tools/privacy_guard.py --all             # scan every tracked + untracked, non-ignored file
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass
BLOCKED_DIRS = ("profile/", "jobs/")


def sensitive_strings(contact_file: Path) -> list[str]:
    if not contact_file.exists():
        return []
    import yaml
    c = yaml.safe_load(contact_file.read_text(encoding="utf-8")) or {}
    out = []
    for key in ("email", "email_alt", "name"):
        if c.get(key):
            out.append(str(c[key]).strip())
    if c.get("phone"):
        out.append(re.sub(r"\D", "", str(c["phone"])))
    if c.get("linkedin"):
        out.append(str(c["linkedin"]).rstrip("/").split("/")[-1])
    return [s for s in out if len(s) >= 5]


def find_leaks(files: dict[str, str], needles: list[str]) -> list[str]:
    """files: path -> text. Returns human-readable problems."""
    problems = []
    for path, text in files.items():
        norm = path.replace("\\", "/")
        if norm.startswith(BLOCKED_DIRS):
            problems.append(f"{path}: personal folder must not be committed")
            continue
        low = text.lower()
        digits = re.sub(r"\D", "", text)
        for n in needles:
            hit = (n in digits) if n.isdigit() else (n.lower() in low)
            if hit:
                problems.append(f"{path}: contains personal detail ({n[:3]}…)")
    return problems


def _git(*args: str) -> str:
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    if p.returncode != 0:
        # Fail closed: if git can't list files we must not report "OK".
        print(f"privacy_guard: git {' '.join(args)} failed:\n{p.stderr.strip()}", file=sys.stderr)
        sys.exit(2)
    return p.stdout


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--staged", action="store_true")
    g.add_argument("--all", action="store_true")
    a = ap.parse_args()
    if a.staged:
        paths = [p for p in _git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines() if p]
        read = lambda p: _git("show", f":{p}")  # noqa: E731 - staged content
    else:
        paths = [p for p in _git("ls-files", "--cached", "--others", "--exclude-standard").splitlines() if p]
        read = lambda p: (ROOT / p).read_text(encoding="utf-8", errors="ignore")  # noqa: E731
    files = {}
    for p in paths:
        try:
            files[p] = read(p)
        except (OSError, UnicodeDecodeError):
            files[p] = ""
    problems = find_leaks(files, sensitive_strings(ROOT / "profile" / "contact.yaml"))
    if problems:
        print("privacy_guard: blocked — personal data found:\n  " + "\n  ".join(problems), file=sys.stderr)
        sys.exit(1)
    print(f"privacy_guard: OK ({len(files)} files checked)")


if __name__ == "__main__":
    main()
