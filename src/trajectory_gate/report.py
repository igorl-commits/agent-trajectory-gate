"""Render gate results as text, JSON, or a PR-ready Markdown table."""

from __future__ import annotations

import json
from typing import Any

from trajectory_gate.models import GateResult, TrajectoryResult
from trajectory_gate.taxonomy import label_for


def render_report(result: GateResult, fmt: str) -> str:
    normalized = fmt.lower()
    if normalized == "json":
        return json.dumps(result.to_dict(), indent=2, sort_keys=False) + "\n"
    if normalized in {"markdown", "md"}:
        return render_markdown(result)
    if normalized in {"text", "txt"}:
        return render_text(result)
    raise ValueError(f"unsupported report format: {fmt}")


def render_text(result: GateResult) -> str:
    lines = [
        "Trajectory Gate",
        f"pass={result.pass_count} warn={result.warning_count} fail={result.blocking_count} exit={result.exit_code}",
        "",
    ]
    for item in result.results:
        lines.append(
            f"[{item.status.upper():4}] {item.trajectory_id}  "
            f"tokens {item.token_delta:+d}  latency {item.latency_delta_ms:+.1f}ms  "
            f"{item.diff_summary}"
        )
        for finding in item.findings:
            lines.append(f"    - {finding.severity}: {finding.category}: {finding.message}")
    lines.append("")
    return "\n".join(lines)


def render_markdown(result: GateResult) -> str:
    verdict = "FAIL" if result.exit_code else "PASS"
    lines = [
        "## Trajectory Gate",
        "",
        f"**Verdict:** {verdict}  ",
        f"**Summary:** {result.pass_count} passed, {result.warning_count} warnings, "
        f"{result.blocking_count} blocking  ",
        "",
        "| Trajectory | Status | Diff summary | Tokens Δ | Latency Δ | Failure categories |",
        "| --- | --- | --- | ---: | ---: | --- |",
    ]
    for item in result.results:
        lines.append(_markdown_row(item))
    lines.append("")
    blocking = [
        (item, finding)
        for item in result.results
        for finding in item.findings
        if finding.severity == "blocking"
    ]
    warnings = [
        (item, finding)
        for item in result.results
        for finding in item.findings
        if finding.severity == "warning"
    ]
    if blocking:
        lines.append("### Blocking findings")
        lines.append("")
        for item, finding in blocking:
            lines.append(
                f"- `{item.trajectory_id}` **{label_for(finding.category)}**: {finding.message}"
            )
        lines.append("")
    if warnings:
        lines.append("### Warnings")
        lines.append("")
        for item, finding in warnings:
            lines.append(
                f"- `{item.trajectory_id}` **{label_for(finding.category)}**: {finding.message}"
            )
        lines.append("")
    return "\n".join(lines)


def load_gate_result(payload: dict[str, Any]) -> GateResult:
    from trajectory_gate.models import Finding

    results: list[TrajectoryResult] = []
    for raw in payload.get("results", []):
        findings = [
            Finding(
                category=item["category"],
                severity=item["severity"],
                message=item["message"],
                trajectory_id=item["trajectory_id"],
                details=item.get("details") or {},
            )
            for item in raw.get("findings", [])
        ]
        results.append(
            TrajectoryResult(
                trajectory_id=raw["trajectory_id"],
                name=raw.get("name") or raw["trajectory_id"],
                status=raw["status"],
                findings=findings,
                golden_tokens=int(raw.get("golden_tokens", 0)),
                candidate_tokens=int(raw.get("candidate_tokens", 0)),
                golden_latency_ms=float(raw.get("golden_latency_ms", 0)),
                candidate_latency_ms=float(raw.get("candidate_latency_ms", 0)),
                golden_sequence=list(raw.get("golden_sequence") or []),
                candidate_sequence=list(raw.get("candidate_sequence") or []),
                diff_summary=str(raw.get("diff_summary") or ""),
            )
        )
    return GateResult(results=results, fail_on_warning=bool(payload.get("fail_on_warning", False)))


def _markdown_row(item: TrajectoryResult) -> str:
    categories = sorted({finding.category for finding in item.findings})
    category_cell = ", ".join(categories) if categories else "—"
    status = {"pass": "PASS", "warn": "WARN", "fail": "FAIL"}[item.status]
    return (
        f"| `{_escape(item.trajectory_id)}` | {status} | {_escape(item.diff_summary)} | "
        f"{item.token_delta:+d} | {item.latency_delta_ms:+.1f}ms | {_escape(category_cell)} |"
    )


def _escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")
