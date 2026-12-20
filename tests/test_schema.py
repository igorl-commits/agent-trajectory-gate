from __future__ import annotations

import pytest

from trajectory_gate.errors import SchemaError
from trajectory_gate.jsonschema_lite import validate_schema
from trajectory_gate.schema import parse_trajectory
from trajectory_gate.synthetics import GOLDEN_DOCUMENTS


def test_parse_support_ticket_golden() -> None:
    trajectory = parse_trajectory(GOLDEN_DOCUMENTS["support_ticket_triage"])
    assert trajectory.id == "support_ticket_triage"
    assert trajectory.tool_sequence() == [
        "fetch_ticket",
        "lookup_customer",
        "classify_intent",
        "draft_reply",
    ]
    assert trajectory.usage.total_tokens == 600
    assert trajectory.invariants.max_steps == 6


def test_parse_accepts_tool_alias_and_computes_total_tokens() -> None:
    trajectory = parse_trajectory(
        {
            "id": "alias",
            "prompt": "do work",
            "steps": [{"tool": "ping", "arguments": {"n": 1}, "result": {"ok": True}}],
            "final_output": "pong",
            "usage": {"prompt_tokens": 3, "completion_tokens": 2},
        }
    )
    assert trajectory.steps[0].name == "ping"
    assert trajectory.steps[0].args == {"n": 1}
    assert trajectory.usage.total_tokens == 5


def test_parse_rejects_missing_id() -> None:
    with pytest.raises(SchemaError, match="id"):
        parse_trajectory({"prompt": "x", "steps": [], "final_output": "y"})


def test_jsonschema_lite_object_required_and_enum() -> None:
    schema = {
        "type": "object",
        "required": ["priority"],
        "properties": {"priority": {"type": "string", "enum": ["low", "high"]}},
        "additionalProperties": False,
    }
    assert validate_schema({"priority": "high"}, schema) == []
    errors = validate_schema({"priority": "urgent", "extra": 1}, schema)
    assert any("enum" in item for item in errors)
    assert any("unexpected property" in item for item in errors)
