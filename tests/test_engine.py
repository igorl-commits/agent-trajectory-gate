from __future__ import annotations

from pathlib import Path

from trajectory_gate.engine import evaluate_directories, evaluate_pair
from trajectory_gate.loader import load_file
from trajectory_gate.report import render_markdown
from trajectory_gate.taxonomy import TOOL_SEQUENCE_DRIFT


def test_passing_suite_exits_zero_with_soft_warnings(
    golden_dir: Path, candidate_dir: Path
) -> None:
    result = evaluate_directories(golden_dir, candidate_dir)
    assert result.exit_code == 0
    assert result.blocking_count == 0
    assert result.warning_count == 2
    statuses = {item.trajectory_id: item.status for item in result.results}
    assert statuses["token_budget"] == "warn"
    assert statuses["structured_output_guard"] == "warn"
    assert statuses["support_ticket_triage"] == "pass"


def test_regression_suite_exits_nonzero(golden_dir: Path, regression_dir: Path) -> None:
    result = evaluate_directories(golden_dir, regression_dir)
    assert result.exit_code == 1
    assert result.blocking_count == 6
    failed = {item.trajectory_id for item in result.results if item.status == "fail"}
    assert failed == {
        "retry_loop_detection",
        "secret_redaction",
        "sql_readonly_guard",
        "structured_output_guard",
        "token_budget",
        "tool_sequence_drift",
    }


def test_fail_on_warning_blocks_soft_suite(golden_dir: Path, candidate_dir: Path) -> None:
    result = evaluate_directories(golden_dir, candidate_dir, fail_on_warning=True)
    assert result.exit_code == 1


def test_sequence_drift_pair(golden_dir: Path, regression_dir: Path) -> None:
    golden = load_file(golden_dir / "tool_sequence_drift.yaml")
    candidate = load_file(regression_dir / "tool_sequence_drift.yaml")
    result = evaluate_pair(golden, candidate)
    assert result.status == "fail"
    assert any(item.category == TOOL_SEQUENCE_DRIFT for item in result.findings)


def test_markdown_report_contains_table(golden_dir: Path, regression_dir: Path) -> None:
    result = evaluate_directories(golden_dir, regression_dir)
    markdown = render_markdown(result)
    assert "| Trajectory | Status |" in markdown
    assert "FAIL" in markdown
    assert "pii_secret_leak" in markdown
    assert "Tokens Δ" in markdown
