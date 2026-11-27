"""Stop personal data and secrets from reaching git.

Blocks:
- any staged path under profile/ or jobs/, and .env / config.local.yaml (even if force-added)
- any file containing your email, phone, LinkedIn handle or full name (read from profile/contact.yaml,
  so this script itself holds no personal data)
- any file containing an API key or private key: well-known key formats, plus the actual values of the
  API-key environment variables named in config.yaml (from your environment or .env)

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
BLOCKED_FILES = (".env", "config.local.yaml")
SECRET_PATTERNS = {
    "Anthropic API key": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "OpenRouter API key": r"sk-or-v1-[A-Za-z0-9]{20,}",
    "OpenAI API key": r"sk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{32,}",
    "Google API key": r"AIza[0-9A-Za-z_\-]{35}",
    "GitHub token": r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{30,}",
    "AWS access key": r"\bAKIA[0-9A-Z]{16}\b",
    "private key": r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----",
}


def configured_key_values() -> list[str]:
    """Actual values of the API-key env vars named in config (environment or .env)."""
    import os
    names = set()
    try:
        import yaml
        cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8")) or {}
        local = ROOT / "config.local.yaml"
        if local.exists():
            lcfg = yaml.safe_load(local.read_text(encoding="utf-8")) or {}
            for p in ((lcfg.get("llm") or {}).get("providers") or {}).values():
                names.add((p or {}).get("api_key_env"))
        for p in ((cfg.get("llm") or {}).get("providers") or {}).values():
            names.add((p or {}).get("api_key_env"))
    except Exception:  # noqa: BLE001 - never let config errors disable the guard
        pass
    env = dict(os.environ)
    dotenv = ROOT / ".env"
    if dotenv.exists():
        for line in dotenv.read_text(encoding="utf-8", errors="ignore").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return [env[n] for n in names if n and len(env.get(n, "")) >= 12]


def find_secrets(files: dict[str, str], key_values: list[str]) -> list[str]:
    problems = []
    for path, text in files.items():
        for label, pat in SECRET_PATTERNS.items():
            if re.search(pat, text):
                problems.append(f"{path}: looks like it contains a {label}")
        for v in key_values:
            if v in text:
                problems.append(f"{path}: contains the value of a configured API key")
    return problems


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
        if norm.split("/")[-1] in BLOCKED_FILES:
            problems.append(f"{path}: holds secrets/personal settings and must not be committed")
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
    problems += find_secrets(files, configured_key_values())
    if problems:
        print("privacy_guard: blocked — personal data or secrets found:\n  " + "\n  ".join(problems), file=sys.stderr)
        sys.exit(1)
    print(f"privacy_guard: OK ({len(files)} files checked)")


if __name__ == "__main__":
    main()
