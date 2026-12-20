"""Fixture helper for recording synthetic or hand-built golden trajectories."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from trajectory_gate.errors import SchemaError
from trajectory_gate.loader import dump_trajectory
from trajectory_gate.models import Trajectory
from trajectory_gate.schema import parse_trajectory
from trajectory_gate.synthetics import GOLDEN_DOCUMENTS, candidate_pass_document, golden_trajectory, list_synthetics


def record_from_document(document: dict[str, Any], out_path: str | Path) -> Path:
    trajectory = parse_trajectory(document)
    return dump_trajectory(trajectory, out_path)


def record_synthetic(trajectory_id: str, out_dir: str | Path, *, suffix: str = ".yaml") -> Path:
    trajectory = golden_trajectory(trajectory_id)
    destination = Path(out_dir)
    if destination.suffix.lower() in {".json", ".yaml", ".yml"}:
        path = destination
    else:
        path = destination / f"{trajectory_id}{suffix}"
    return dump_trajectory(trajectory, path)


def write_demo_suite(root: str | Path) -> dict[str, list[Path]]:
    base = Path(root)
    written: dict[str, list[Path]] = {"golden": [], "candidate": [], "candidate-regressions": []}
    from trajectory_gate.synthetics import candidate_regression_document

    for trajectory_id in list_synthetics():
        written["golden"].append(
            dump_trajectory(golden_trajectory(trajectory_id), base / "golden" / f"{trajectory_id}.yaml")
        )
        written["candidate"].append(
            dump_trajectory(
                parse_trajectory(candidate_pass_document(trajectory_id)),
                base / "candidate" / f"{trajectory_id}.yaml",
            )
        )
        written["candidate-regressions"].append(
            dump_trajectory(
                parse_trajectory(candidate_regression_document(trajectory_id)),
                base / "candidate-regressions" / f"{trajectory_id}.yaml",
            )
        )
    return written


def build_trajectory(
    *,
    trajectory_id: str,
    prompt: str,
    steps: list[dict[str, Any]],
    final_output: str,
    name: str | None = None,
    context: dict[str, Any] | None = None,
    usage: dict[str, int] | None = None,
    latency_ms: float = 0.0,
    invariants: dict[str, Any] | None = None,
) -> Trajectory:
    document = {
        "id": trajectory_id,
        "name": name or trajectory_id,
        "prompt": prompt,
        "context": context or {},
        "steps": steps,
        "final_output": final_output,
        "usage": usage or {},
        "latency_ms": latency_ms,
        "invariants": invariants or {},
    }
    return parse_trajectory(document)


def parse_step_spec(spec: str) -> dict[str, Any]:
    """Parse `tool::{json args}::{json response}` used by the record CLI."""
    parts = spec.split("::")
    if len(parts) != 3:
        raise SchemaError("step spec must be tool::{json args}::{json response}")
    name, raw_args, raw_response = parts
    try:
        args = json.loads(raw_args)
        response = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        raise SchemaError(f"invalid JSON in step spec: {exc}") from exc
    if not isinstance(args, dict):
        raise SchemaError("step args must be a JSON object")
    return {"name": name, "args": args, "response": response}


# Re-export for CLI listing without importing synthetics internals everywhere.
SYNTHETIC_IDS = tuple(sorted(GOLDEN_DOCUMENTS))
PASS_BUILDER = candidate_pass_document
