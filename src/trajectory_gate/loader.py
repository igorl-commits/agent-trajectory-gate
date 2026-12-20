"""Load trajectory documents from JSON or YAML files and directories."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import yaml

from trajectory_gate.errors import LoadError, SchemaError
from trajectory_gate.models import Trajectory
from trajectory_gate.schema import parse_trajectory

TRAJECTORY_SUFFIXES = {".json", ".yaml", ".yml"}


def load_path(path: str | Path) -> list[Trajectory]:
    target = Path(path)
    if not target.exists():
        raise LoadError(f"path does not exist: {target}")
    if target.is_file():
        return [load_file(target)]
    if target.is_dir():
        return load_directory(target)
    raise LoadError(f"path is neither a file nor a directory: {target}")


def load_directory(directory: str | Path) -> list[Trajectory]:
    root = Path(directory)
    if not root.exists():
        raise LoadError(f"path does not exist: {root}")
    if not root.is_dir():
        raise LoadError(f"not a directory: {root}")
    files = sorted(
        path
        for path in root.rglob("*")
        if path.is_file() and path.suffix.lower() in TRAJECTORY_SUFFIXES
    )
    if not files:
        raise LoadError(f"no trajectory files found in {root}")
    trajectories = [load_file(path) for path in files]
    seen: dict[str, str] = {}
    for trajectory in trajectories:
        previous = seen.get(trajectory.id)
        if previous is not None:
            raise LoadError(
                f"duplicate trajectory id {trajectory.id!r} in {previous} and {trajectory.source_path}"
            )
        seen[trajectory.id] = trajectory.source_path or ""
    return trajectories


def load_file(path: str | Path) -> Trajectory:
    file_path = Path(path)
    try:
        raw_text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LoadError(f"unable to read {file_path}: {exc}") from exc
    data = _parse_document(raw_text, file_path)
    try:
        return parse_trajectory(data, source_path=str(file_path))
    except SchemaError as exc:
        raise LoadError(f"{file_path}: {exc}") from exc


def dump_trajectory(trajectory: Trajectory, path: str | Path) -> Path:
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    payload = trajectory.to_dict()
    suffix = file_path.suffix.lower()
    if suffix == ".json":
        file_path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    elif suffix in {".yaml", ".yml"}:
        file_path.write_text(
            yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
            encoding="utf-8",
        )
    else:
        raise LoadError(f"unsupported trajectory suffix: {file_path.suffix}")
    return file_path


def _parse_document(raw_text: str, file_path: Path) -> Any:
    suffix = file_path.suffix.lower()
    try:
        if suffix == ".json":
            return json.loads(raw_text)
        if suffix in {".yaml", ".yml"}:
            loaded = yaml.safe_load(raw_text)
            if loaded is None:
                raise LoadError(f"{file_path}: empty YAML document")
            return loaded
    except json.JSONDecodeError as exc:
        raise LoadError(f"{file_path}: invalid JSON: {exc}") from exc
    except yaml.YAMLError as exc:
        raise LoadError(f"{file_path}: invalid YAML: {exc}") from exc
    raise LoadError(f"{file_path}: unsupported suffix {file_path.suffix}")
