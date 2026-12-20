from __future__ import annotations

from pathlib import Path

from trajectory_gate.loader import load_directory
from trajectory_gate.record import parse_step_spec, write_demo_suite
from trajectory_gate.synthetics import list_synthetics


def test_parse_step_spec() -> None:
    step = parse_step_spec('lookup::{"id":"1"}::{"ok":true}')
    assert step["name"] == "lookup"
    assert step["args"] == {"id": "1"}
    assert step["response"] == {"ok": True}


def test_write_demo_suite(tmp_path: Path) -> None:
    written = write_demo_suite(tmp_path)
    assert len(written["golden"]) == len(list_synthetics())
    goldens = load_directory(tmp_path / "golden")
    assert {item.id for item in goldens} == set(list_synthetics())
