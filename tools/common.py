"""Shared paths and helpers for the job-applier tools."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import yaml

# Windows consoles default to cp1252; reports contain ✅/… etc.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PROFILE = ROOT / "examples" / "profile.example"


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        out[k] = _deep_merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def settings() -> dict:
    """config.yaml merged with config.local.yaml (personal, git-ignored).

    JOBAPPLIER_CONFIG points at a different base config (used by tests).
    """
    base = Path(os.environ.get("JOBAPPLIER_CONFIG", ROOT / "config.yaml"))
    cfg = load_yaml(base) if base.exists() else {}
    local = base.with_name("config.local.yaml")
    if local.exists():
        cfg = _deep_merge(cfg, load_yaml(local))
    return cfg


def setting(dotted: str, default=None):
    """settings() lookup by dotted path, e.g. setting('gate.threshold', 90)."""
    node = settings()
    for part in dotted.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else ROOT / p


def profile_dir() -> Path:
    """Private profile if it exists, else the fictional example profile.

    Location: JOBAPPLIER_PROFILE env var > config `paths.profile` > ./profile.
    """
    env = os.environ.get("JOBAPPLIER_PROFILE")
    if env:
        return Path(env).resolve()
    private = _path(setting("paths.profile", "profile"))
    return private if (private / "contact.yaml").exists() else EXAMPLE_PROFILE


def jobs_dir() -> Path:
    env = os.environ.get("JOBAPPLIER_JOBS")
    return Path(env).resolve() if env else _path(setting("paths.jobs", "jobs"))


def load_yaml(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def dump_yaml(data: dict, path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True, width=1000)


def load_contact() -> dict:
    return load_yaml(profile_dir() / "contact.yaml")


def slugify(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:max_len].strip("-") or "untitled"


def resolve_job(job: str) -> Path:
    """Accept a full path, a folder name, or a unique substring of one."""
    p = Path(job)
    if p.is_dir():
        return p.resolve()
    base = jobs_dir()
    if (base / job).is_dir():
        return (base / job).resolve()
    matches = [d for d in base.iterdir() if d.is_dir() and job.lower() in d.name.lower()] if base.exists() else []
    if len(matches) == 1:
        return matches[0].resolve()
    if not matches:
        raise SystemExit(f"No job folder matches '{job}' in {base}")
    raise SystemExit(f"'{job}' matches several job folders: {', '.join(m.name for m in matches)}")
