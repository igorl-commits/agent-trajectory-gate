from __future__ import annotations

from pathlib import Path

# Split so this file itself does not contain the excluded vendor tokens.
FORBIDDEN = (
    "anth" + "ropic",
    "cla" + "ude",
)


def test_repository_has_no_excluded_vendor_references(repo_root: Path) -> None:
    skip_names = {"LICENSE"}
    offenders: list[str] = []
    ignored = {".git", ".venv", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache"}
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        if path.name in skip_names:
            continue
        if any(part in ignored for part in path.parts):
            continue
        if path.suffix.lower() not in {".py", ".md", ".yml", ".yaml", ".json", ".toml", ".txt"}:
            continue
        text = path.read_text(encoding="utf-8").lower()
        for needle in FORBIDDEN:
            if needle in text:
                offenders.append(f"{path.relative_to(repo_root)}:{needle}")
    assert offenders == []
