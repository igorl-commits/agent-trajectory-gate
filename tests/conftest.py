from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo_root() -> Path:
    return ROOT


@pytest.fixture
def golden_dir(repo_root: Path) -> Path:
    return repo_root / "fixtures" / "golden"


@pytest.fixture
def candidate_dir(repo_root: Path) -> Path:
    return repo_root / "fixtures" / "candidate"


@pytest.fixture
def regression_dir(repo_root: Path) -> Path:
    return repo_root / "fixtures" / "candidate-regressions"
