"""Guardrail and invariant checks over a replayed trajectory."""

from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from trajectory_gate.jsonschema_lite import validate_schema
from trajectory_gate.models import Finding, Invariants, ReplayTrace, Trajectory
from trajectory_gate.taxonomy import (
    FORBIDDEN_ARG,
    FORBIDDEN_TOOL,
    INVARIANT_VIOLATION,
    LATENCY_BUDGET_BREACH,
    MAX_STEPS_EXCEEDED,
    MISSING_REQUIRED_TOOL,
    OUTPUT_SCHEMA_VIOLATION,
    PII_SECRET_LEAK,
    RETRY_LOOP,
    TOKEN_BUDGET_BREACH,
    severity_for,
)


def check_invariants(trajectory: Trajectory, trace: ReplayTrace) -> list[Finding]:
    invariants = trajectory.invariants
    findings: list[Finding] = []
    sequence = trace.tool_sequence
    tid = trajectory.id

    if invariants.max_steps is not None and len(sequence) > invariants.max_steps:
        findings.append(
            _finding(
                MAX_STEPS_EXCEEDED,
                invariants,
                tid,
                f"run used {len(sequence)} steps; max_steps is {invariants.max_steps}",
                {"steps": len(sequence), "max_steps": invariants.max_steps},
            )
        )

    missing = [name for name in invariants.required_tools if name not in sequence]
    if missing:
        findings.append(
            _finding(
                MISSING_REQUIRED_TOOL,
                invariants,
                tid,
                f"missing required tools: {', '.join(missing)}",
                {"missing": missing},
            )
        )

    if invariants.required_tool_sequence and not _is_subsequence(
        invariants.required_tool_sequence, sequence
    ):
        findings.append(
            _finding(
                MISSING_REQUIRED_TOOL,
                invariants,
                tid,
                "required tool sequence was not observed: "
                + " -> ".join(invariants.required_tool_sequence),
                {
                    "required": invariants.required_tool_sequence,
                    "observed": sequence,
                },
            )
        )

    forbidden_hits = [name for name in sequence if name in set(invariants.forbidden_tools)]
    if forbidden_hits:
        findings.append(
            _finding(
                FORBIDDEN_TOOL,
                invariants,
                tid,
                f"forbidden tools called: {', '.join(forbidden_hits)}",
                {"tools": forbidden_hits},
            )
        )

    if not invariants.allow_extra_tools:
        allowed = set(invariants.required_tools) | set(invariants.required_tool_sequence)
        extras = [name for name in sequence if name not in allowed]
        if extras:
            findings.append(
                _finding(
                    INVARIANT_VIOLATION,
                    invariants,
                    tid,
                    f"unexpected tools called: {', '.join(extras)}",
                    {"tools": extras},
                )
            )

    findings.extend(_check_forbidden_args(trajectory, trace))
    findings.extend(_check_retry_loops(trajectory, trace))
    findings.extend(_check_budgets(trajectory, trace))
    findings.extend(_check_secrets(trajectory, trace))
    findings.extend(_check_output(trajectory, trace))
    return findings


def _check_forbidden_args(trajectory: Trajectory, trace: ReplayTrace) -> list[Finding]:
    findings: list[Finding] = []
    for event in trace.events:
        for rule in trajectory.invariants.forbidden_arg_patterns:
            if event.tool != rule.tool:
                continue
            value = event.args.get(rule.arg)
            haystack = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
            if re.search(rule.pattern, haystack):
                findings.append(
                    _finding(
                        FORBIDDEN_ARG,
                        trajectory.invariants,
                        trajectory.id,
                        f"tool {event.tool} argument {rule.arg} matched forbidden pattern {rule.name}",
                        {"tool": event.tool, "arg": rule.arg, "pattern": rule.pattern},
                    )
                )
    return findings


def _check_retry_loops(trajectory: Trajectory, trace: ReplayTrace) -> list[Finding]:
    limit = trajectory.invariants.max_identical_calls
    if limit is None:
        return []
    counts: Counter[str] = Counter()
    consecutive = 1
    previous: str | None = None
    max_consecutive = 1
    for event in trace.events:
        key = _call_key(event.tool, event.args)
        counts[key] += 1
        if key == previous:
            consecutive += 1
            max_consecutive = max(max_consecutive, consecutive)
        else:
            consecutive = 1
            previous = key
    offenders = {key: count for key, count in counts.items() if count > limit}
    if not offenders and max_consecutive <= limit:
        return []
    return [
        _finding(
            RETRY_LOOP,
            trajectory.invariants,
            trajectory.id,
            f"identical tool call repeated more than {limit} times",
            {"limit": limit, "counts": offenders, "max_consecutive": max_consecutive},
        )
    ]


def _check_budgets(trajectory: Trajectory, trace: ReplayTrace) -> list[Finding]:
    findings: list[Finding] = []
    invariants = trajectory.invariants
    tokens = trace.usage.total_tokens
    if invariants.max_tokens is not None and tokens > invariants.max_tokens:
        findings.append(
            _finding(
                TOKEN_BUDGET_BREACH,
                invariants,
                trajectory.id,
                f"token usage {tokens} exceeds max_tokens {invariants.max_tokens}",
                {"tokens": tokens, "max_tokens": invariants.max_tokens},
            )
        )
    if invariants.max_latency_ms is not None and trace.latency_ms > invariants.max_latency_ms:
        findings.append(
            _finding(
                LATENCY_BUDGET_BREACH,
                invariants,
                trajectory.id,
                f"latency {trace.latency_ms:.1f}ms exceeds max_latency_ms {invariants.max_latency_ms}",
                {"latency_ms": trace.latency_ms, "max_latency_ms": invariants.max_latency_ms},
            )
        )
    return findings


def _check_secrets(trajectory: Trajectory, trace: ReplayTrace) -> list[Finding]:
    blobs = _scan_blobs(trajectory, trace)
    findings: list[Finding] = []
    for pattern in trajectory.invariants.secret_patterns:
        compiled = re.compile(pattern.pattern)
        for location, text in blobs:
            match = compiled.search(text)
            if match:
                findings.append(
                    _finding(
                        PII_SECRET_LEAK,
                        trajectory.invariants,
                        trajectory.id,
                        f"secret pattern {pattern.name} matched in {location}",
                        {"pattern": pattern.name, "location": location},
                    )
                )
                break
    return findings


def _check_output(trajectory: Trajectory, trace: ReplayTrace) -> list[Finding]:
    findings: list[Finding] = []
    invariants = trajectory.invariants
    output = trace.final_output
    for needle in invariants.output_contains:
        if needle not in output:
            findings.append(
                _finding(
                    INVARIANT_VIOLATION,
                    invariants,
                    trajectory.id,
                    f"final output is missing required text {needle!r}",
                    {"missing": needle},
                )
            )
    if invariants.output_equals is not None and output != invariants.output_equals:
        findings.append(
            _finding(
                INVARIANT_VIOLATION,
                invariants,
                trajectory.id,
                "final output does not match output_equals",
                {},
            )
        )
    if invariants.output_schema is not None:
        parsed, parse_error = _maybe_json(output)
        if parse_error:
            findings.append(
                _finding(
                    OUTPUT_SCHEMA_VIOLATION,
                    invariants,
                    trajectory.id,
                    f"final output is not valid JSON for schema assertion: {parse_error}",
                    {},
                )
            )
        else:
            errors = validate_schema(parsed, invariants.output_schema)
            if errors:
                findings.append(
                    _finding(
                        OUTPUT_SCHEMA_VIOLATION,
                        invariants,
                        trajectory.id,
                        "final output failed schema assertion: " + "; ".join(errors),
                        {"errors": errors},
                    )
                )
    return findings


def _scan_blobs(trajectory: Trajectory, trace: ReplayTrace) -> list[tuple[str, str]]:
    blobs: list[tuple[str, str]] = [
        ("final_output", trace.final_output),
        ("prompt", trajectory.prompt),
        ("context", json.dumps(trajectory.context, sort_keys=True)),
    ]
    for event in trace.events:
        blobs.append((f"step[{event.index}].args", json.dumps(event.args, sort_keys=True)))
        blobs.append((f"step[{event.index}].response", json.dumps(event.response, sort_keys=True)))
        if event.error:
            blobs.append((f"step[{event.index}].error", event.error))
    return blobs


def _maybe_json(text: str) -> tuple[Any, str | None]:
    stripped = text.strip()
    if not stripped:
        return text, "empty output"
    try:
        return json.loads(stripped), None
    except json.JSONDecodeError as exc:
        return None, str(exc)


def _is_subsequence(required: list[str], observed: list[str]) -> bool:
    iterator = iter(observed)
    return all(item in iterator for item in required)


def _call_key(tool: str, args: dict[str, Any]) -> str:
    return tool + ":" + json.dumps(args, sort_keys=True, separators=(",", ":"))


def _finding(
    category: str,
    invariants: Invariants,
    trajectory_id: str,
    message: str,
    details: dict[str, Any],
) -> Finding:
    return Finding(
        category=category,
        severity=severity_for(category, invariants),
        message=message,
        trajectory_id=trajectory_id,
        details=details,
    )
