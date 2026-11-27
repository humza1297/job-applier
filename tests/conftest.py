import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Every test uses a temp jobs/ folder and the fictional example profile — never real data."""
    monkeypatch.setenv("JOBAPPLIER_JOBS", str(tmp_path / "jobs"))
    monkeypatch.setenv("JOBAPPLIER_PROFILE", str(ROOT / "examples" / "profile.example"))
    return tmp_path
