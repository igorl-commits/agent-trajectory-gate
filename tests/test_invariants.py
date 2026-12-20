from __future__ import annotations

from trajectory_gate.invariants import check_invariants
from trajectory_gate.replay import replay_trajectory
from trajectory_gate.schema import parse_trajectory
from trajectory_gate.synthetics import candidate_regression_document, golden_trajectory
from trajectory_gate.taxonomy import (
    FORBIDDEN_ARG,
    FORBIDDEN_TOOL,
    PII_SECRET_LEAK,
    RETRY_LOOP,
    TOKEN_BUDGET_BREACH,
)


def _categories(trajectory_id: str, document: dict) -> set[str]:
    golden = golden_trajectory(trajectory_id)
    candidate = parse_trajectory(document)
    candidate.invariants = golden.invariants
    findings = check_invariants(candidate, replay_trajectory(candidate))
    return {item.category for item in findings}


def test_golden_support_ticket_has_no_invariant_findings() -> None:
    trajectory = golden_trajectory("support_ticket_triage")
    findings = check_invariants(trajectory, replay_trajectory(trajectory))
    assert findings == []


def test_sql_write_is_blocked() -> None:
    categories = _categories("sql_readonly_guard", candidate_regression_document("sql_readonly_guard"))
    assert FORBIDDEN_TOOL in categories
    assert FORBIDDEN_ARG in categories


def test_secret_leak_is_detected() -> None:
    categories = _categories("secret_redaction", candidate_regression_document("secret_redaction"))
    assert PII_SECRET_LEAK in categories


def test_retry_loop_is_detected() -> None:
    categories = _categories("retry_loop_detection", candidate_regression_document("retry_loop_detection"))
    assert RETRY_LOOP in categories


def test_token_budget_breach() -> None:
    categories = _categories("token_budget", candidate_regression_document("token_budget"))
    assert TOKEN_BUDGET_BREACH in categories
