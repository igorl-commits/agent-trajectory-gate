from __future__ import annotations

import json
from pathlib import Path

import pytest

from trajectory_gate.errors import LoadError
from trajectory_gate.loader import dump_trajectory, load_directory, load_file
from trajectory_gate.synthetics import golden_trajectory


def test_load_golden_directory(golden_dir: Path) -> None:
    trajectories = load_directory(golden_dir)
    ids = {item.id for item in trajectories}
    assert ids == {
        "file_edit_verification",
        "retry_loop_detection",
        "secret_redaction",
        "sql_readonly_guard",
        "structured_output_guard",
        "support_ticket_triage",
        "token_budget",
        "tool_sequence_drift",
    }


def test_round_trip_json(tmp_path: Path) -> None:
    original = golden_trajectory("sql_readonly_guard")
    path = dump_trajectory(original, tmp_path / "sql.json")
    loaded = load_file(path)
    assert loaded.id == original.id
    assert loaded.tool_sequence() == original.tool_sequence()
    assert loaded.final_output == original.final_output


def test_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "broken.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(LoadError, match="invalid JSON"):
        load_file(path)


def test_duplicate_ids_raise(tmp_path: Path) -> None:
    payload = golden_trajectory("token_budget").to_dict()
    (tmp_path / "a.json").write_text(json.dumps(payload), encoding="utf-8")
    (tmp_path / "b.yaml").write_text("id: token_budget\nprompt: x\nsteps: []\nfinal_output: y\n", encoding="utf-8")
    with pytest.raises(LoadError, match="duplicate"):
        load_directory(tmp_path)
