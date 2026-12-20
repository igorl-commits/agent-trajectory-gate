from __future__ import annotations

import pytest

from trajectory_gate.errors import ReplayError
from trajectory_gate.replay import replay_trajectory
from trajectory_gate.schema import parse_trajectory
from trajectory_gate.synthetics import golden_trajectory


def test_replay_preserves_recorded_order() -> None:
    trajectory = golden_trajectory("file_edit_verification")
    trace = replay_trajectory(trajectory)
    assert trace.tool_sequence == ["read_file", "apply_patch", "read_file", "run_tests"]
    assert trace.events[1].response == {"applied": True}
    assert trace.final_output == trajectory.final_output


def test_replay_requires_recorded_response() -> None:
    trajectory = parse_trajectory(
        {
            "id": "missing-mock",
            "prompt": "x",
            "steps": [{"name": "lookup", "args": {}}],
            "final_output": "done",
        }
    )
    with pytest.raises(ReplayError, match="no recorded response"):
        replay_trajectory(trajectory)


def test_replay_rejects_out_of_order_index() -> None:
    trajectory = parse_trajectory(
        {
            "id": "order",
            "prompt": "x",
            "steps": [
                {"index": 1, "name": "a", "args": {}, "response": {}},
            ],
            "final_output": "done",
        }
    )
    with pytest.raises(ReplayError, match="out of order"):
        replay_trajectory(trajectory)
