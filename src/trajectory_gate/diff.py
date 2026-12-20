"""Compare a candidate replay against a golden baseline."""

from __future__ import annotations

import json
from typing import Any

from trajectory_gate.models import Finding, ReplayTrace, Severity, Trajectory
from trajectory_gate.taxonomy import (
    LATENCY_REGRESSION,
    OUTPUT_DRIFT,
    TOKEN_REGRESSION,
    TOOL_ARG_DRIFT,
    TOOL_SEQUENCE_DRIFT,
    severity_for,
)


def diff_traces(
    golden: Trajectory,
    candidate: Trajectory,
    golden_trace: ReplayTrace,
    candidate_trace: ReplayTrace,
) -> list[Finding]:
    findings: list[Finding] = []
    invariants = golden.invariants
    tid = golden.id

    if golden_trace.tool_sequence != candidate_trace.tool_sequence:
        findings.append(
            Finding(
                category=TOOL_SEQUENCE_DRIFT,
                severity=severity_for(TOOL_SEQUENCE_DRIFT, invariants),
                message=(
                    "tool sequence drifted from golden: "
                    f"{' -> '.join(golden_trace.tool_sequence) or '(empty)'} => "
                    f"{' -> '.join(candidate_trace.tool_sequence) or '(empty)'}"
                ),
                trajectory_id=tid,
                details={
                    "golden": golden_trace.tool_sequence,
                    "candidate": candidate_trace.tool_sequence,
                },
            )
        )
    elif invariants.match_tool_args:
        for golden_event, candidate_event in zip(golden_trace.events, candidate_trace.events, strict=True):
            if _canonical(golden_event.args) != _canonical(candidate_event.args):
                findings.append(
                    Finding(
                        category=TOOL_ARG_DRIFT,
                        severity=severity_for(TOOL_ARG_DRIFT, invariants),
                        message=f"arguments drifted for tool {golden_event.tool} at step {golden_event.index}",
                        trajectory_id=tid,
                        details={
                            "step": golden_event.index,
                            "tool": golden_event.tool,
                            "golden_args": golden_event.args,
                            "candidate_args": candidate_event.args,
                        },
                    )
                )

    compare_output = invariants.compare_output or invariants.output_equals is not None
    if golden_trace.final_output != candidate_trace.final_output:
        category_severity: Severity = severity_for(OUTPUT_DRIFT, invariants)
        if compare_output:
            category_severity = invariants.severity.get(OUTPUT_DRIFT, "blocking")
        findings.append(
            Finding(
                category=OUTPUT_DRIFT,
                severity=category_severity,
                message="final output drifted from the golden baseline",
                trajectory_id=tid,
                details={
                    "golden_output": golden_trace.final_output,
                    "candidate_output": candidate_trace.final_output,
                },
            )
        )

    findings.extend(_ratio_findings(golden, candidate, golden_trace, candidate_trace))
    return findings


def summarize_diff(golden_trace: ReplayTrace, candidate_trace: ReplayTrace, findings: list[Finding]) -> str:
    if not findings:
        return "no drift"
    parts: list[str] = []
    if golden_trace.tool_sequence != candidate_trace.tool_sequence:
        parts.append("sequence changed")
    if golden_trace.final_output != candidate_trace.final_output:
        parts.append("output changed")
    token_delta = candidate_trace.usage.total_tokens - golden_trace.usage.total_tokens
    latency_delta = candidate_trace.latency_ms - golden_trace.latency_ms
    if token_delta:
        parts.append(f"tokens {token_delta:+d}")
    if latency_delta:
        parts.append(f"latency {latency_delta:+.1f}ms")
    categories = sorted({finding.category for finding in findings})
    if categories:
        parts.append(", ".join(categories))
    return "; ".join(parts) if parts else "findings present"


def _ratio_findings(
    golden: Trajectory,
    candidate: Trajectory,
    golden_trace: ReplayTrace,
    candidate_trace: ReplayTrace,
) -> list[Finding]:
    findings: list[Finding] = []
    invariants = golden.invariants
    golden_tokens = golden_trace.usage.total_tokens
    candidate_tokens = candidate_trace.usage.total_tokens
    if (
        invariants.token_warn_ratio is not None
        and golden_tokens > 0
        and candidate_tokens > golden_tokens * invariants.token_warn_ratio
        and (invariants.max_tokens is None or candidate_tokens <= invariants.max_tokens)
    ):
        findings.append(
            Finding(
                category=TOKEN_REGRESSION,
                severity=severity_for(TOKEN_REGRESSION, invariants),
                message=(
                    f"token usage rose from {golden_tokens} to {candidate_tokens} "
                    f"(warn ratio {invariants.token_warn_ratio})"
                ),
                trajectory_id=golden.id,
                details={
                    "golden_tokens": golden_tokens,
                    "candidate_tokens": candidate_tokens,
                    "ratio": candidate_tokens / golden_tokens,
                },
            )
        )

    golden_latency = golden_trace.latency_ms
    candidate_latency = candidate_trace.latency_ms
    if (
        invariants.latency_warn_ratio is not None
        and golden_latency > 0
        and candidate_latency > golden_latency * invariants.latency_warn_ratio
        and (invariants.max_latency_ms is None or candidate_latency <= invariants.max_latency_ms)
    ):
        findings.append(
            Finding(
                category=LATENCY_REGRESSION,
                severity=severity_for(LATENCY_REGRESSION, invariants),
                message=(
                    f"latency rose from {golden_latency:.1f}ms to {candidate_latency:.1f}ms "
                    f"(warn ratio {invariants.latency_warn_ratio})"
                ),
                trajectory_id=golden.id,
                details={
                    "golden_latency_ms": golden_latency,
                    "candidate_latency_ms": candidate_latency,
                    "ratio": candidate_latency / golden_latency,
                },
            )
        )
    return findings


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)
