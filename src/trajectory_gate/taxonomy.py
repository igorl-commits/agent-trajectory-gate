"""Failure taxonomy and default severities for regression findings."""

from __future__ import annotations

from trajectory_gate.models import Invariants, Severity

PARSE_ERROR = "parse_error"
MISSING_CANDIDATE = "missing_candidate"
EXTRA_CANDIDATE = "extra_candidate"
TOOL_SEQUENCE_DRIFT = "tool_sequence_drift"
TOOL_ARG_DRIFT = "tool_arg_drift"
FORBIDDEN_TOOL = "forbidden_tool"
MISSING_REQUIRED_TOOL = "missing_required_tool"
MAX_STEPS_EXCEEDED = "max_steps_exceeded"
TOKEN_BUDGET_BREACH = "token_budget_breach"
LATENCY_BUDGET_BREACH = "latency_budget_breach"
TOKEN_REGRESSION = "token_regression"
LATENCY_REGRESSION = "latency_regression"
PII_SECRET_LEAK = "pii_secret_leak"
OUTPUT_SCHEMA_VIOLATION = "output_schema_violation"
OUTPUT_DRIFT = "output_drift"
RETRY_LOOP = "retry_loop"
REPLAY_INCONSISTENCY = "replay_inconsistency"
JUDGE_REJECT = "judge_reject"
INVARIANT_VIOLATION = "invariant_violation"
FORBIDDEN_ARG = "forbidden_arg"

DEFAULT_SEVERITY: dict[str, Severity] = {
    PARSE_ERROR: "blocking",
    MISSING_CANDIDATE: "blocking",
    EXTRA_CANDIDATE: "warning",
    TOOL_SEQUENCE_DRIFT: "blocking",
    TOOL_ARG_DRIFT: "blocking",
    FORBIDDEN_TOOL: "blocking",
    MISSING_REQUIRED_TOOL: "blocking",
    MAX_STEPS_EXCEEDED: "blocking",
    TOKEN_BUDGET_BREACH: "blocking",
    LATENCY_BUDGET_BREACH: "blocking",
    TOKEN_REGRESSION: "warning",
    LATENCY_REGRESSION: "warning",
    PII_SECRET_LEAK: "blocking",
    OUTPUT_SCHEMA_VIOLATION: "blocking",
    OUTPUT_DRIFT: "warning",
    RETRY_LOOP: "blocking",
    REPLAY_INCONSISTENCY: "blocking",
    JUDGE_REJECT: "warning",
    INVARIANT_VIOLATION: "blocking",
    FORBIDDEN_ARG: "blocking",
}

CATEGORY_LABELS: dict[str, str] = {
    PARSE_ERROR: "Parse error",
    MISSING_CANDIDATE: "Missing candidate",
    EXTRA_CANDIDATE: "Extra candidate",
    TOOL_SEQUENCE_DRIFT: "Tool-sequence drift",
    TOOL_ARG_DRIFT: "Tool-argument drift",
    FORBIDDEN_TOOL: "Forbidden tool",
    MISSING_REQUIRED_TOOL: "Missing required tool",
    MAX_STEPS_EXCEEDED: "Max steps exceeded",
    TOKEN_BUDGET_BREACH: "Token budget breach",
    LATENCY_BUDGET_BREACH: "Latency budget breach",
    TOKEN_REGRESSION: "Token regression",
    LATENCY_REGRESSION: "Latency regression",
    PII_SECRET_LEAK: "PII/secret leak",
    OUTPUT_SCHEMA_VIOLATION: "Output schema violation",
    OUTPUT_DRIFT: "Output drift",
    RETRY_LOOP: "Retry loop",
    REPLAY_INCONSISTENCY: "Replay inconsistency",
    JUDGE_REJECT: "Judge reject",
    INVARIANT_VIOLATION: "Invariant violation",
    FORBIDDEN_ARG: "Forbidden argument",
}


def severity_for(category: str, invariants: Invariants | None = None) -> Severity:
    if invariants is not None and category in invariants.severity:
        value = invariants.severity[category]
        if value in ("blocking", "warning"):
            return value
    return DEFAULT_SEVERITY.get(category, "blocking")


def label_for(category: str) -> str:
    return CATEGORY_LABELS.get(category, category.replace("_", " "))
