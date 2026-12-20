"""Orchestrate replay, invariant checks, diffs, and optional judging."""

from __future__ import annotations

from pathlib import Path

from trajectory_gate.diff import diff_traces, summarize_diff
from trajectory_gate.errors import LoadError, ReplayError
from trajectory_gate.invariants import check_invariants
from trajectory_gate.judge import JudgeConfig, OpenAICompatibleJudge
from trajectory_gate.loader import load_directory, load_path
from trajectory_gate.models import Finding, GateResult, Status, Trajectory, TrajectoryResult
from trajectory_gate.replay import replay_trajectory
from trajectory_gate.taxonomy import (
    EXTRA_CANDIDATE,
    JUDGE_REJECT,
    MISSING_CANDIDATE,
    PARSE_ERROR,
    REPLAY_INCONSISTENCY,
    severity_for,
)


def evaluate_trajectory(trajectory: Trajectory) -> list[Finding]:
    try:
        trace = replay_trajectory(trajectory)
    except ReplayError as exc:
        return [
            Finding(
                category=REPLAY_INCONSISTENCY,
                severity=severity_for(REPLAY_INCONSISTENCY, trajectory.invariants),
                message=str(exc),
                trajectory_id=trajectory.id,
            )
        ]
    return check_invariants(trajectory, trace)


def evaluate_pair(
    golden: Trajectory,
    candidate: Trajectory,
    *,
    judge: OpenAICompatibleJudge | None = None,
    judge_blocking: bool = False,
) -> TrajectoryResult:
    findings: list[Finding] = []
    golden_trace = None
    candidate_trace = None

    try:
        golden_trace = replay_trajectory(golden)
    except ReplayError as exc:
        findings.append(
            Finding(
                category=REPLAY_INCONSISTENCY,
                severity="blocking",
                message=f"golden replay failed: {exc}",
                trajectory_id=golden.id,
            )
        )

    try:
        candidate_trace = replay_trajectory(candidate)
    except ReplayError as exc:
        findings.append(
            Finding(
                category=REPLAY_INCONSISTENCY,
                severity=severity_for(REPLAY_INCONSISTENCY, golden.invariants),
                message=f"candidate replay failed: {exc}",
                trajectory_id=golden.id,
            )
        )

    if candidate_trace is not None:
        findings.extend(check_invariants(_with_golden_invariants(golden, candidate), candidate_trace))

    if golden_trace is not None and candidate_trace is not None:
        findings.extend(diff_traces(golden, candidate, golden_trace, candidate_trace))

    if judge is not None and golden_trace is not None and candidate_trace is not None:
        verdict = judge.judge(golden, candidate)
        if not verdict.passed:
            findings.append(
                Finding(
                    category=JUDGE_REJECT,
                    severity="blocking" if judge_blocking else severity_for(JUDGE_REJECT, golden.invariants),
                    message=verdict.reason,
                    trajectory_id=golden.id,
                    details={"score": verdict.score, "model": verdict.model},
                )
            )

    status = _status_for(findings)
    diff_summary = "replay failed"
    if golden_trace is not None and candidate_trace is not None:
        diff_summary = summarize_diff(golden_trace, candidate_trace, findings)

    return TrajectoryResult(
        trajectory_id=golden.id,
        name=golden.name or golden.id,
        status=status,
        findings=findings,
        golden_tokens=golden.usage.total_tokens,
        candidate_tokens=candidate.usage.total_tokens,
        golden_latency_ms=golden.latency_ms,
        candidate_latency_ms=candidate.latency_ms,
        golden_sequence=golden.tool_sequence(),
        candidate_sequence=candidate.tool_sequence(),
        diff_summary=diff_summary,
    )


def evaluate_directories(
    golden_dir: str | Path,
    candidate_dir: str | Path,
    *,
    fail_on_warning: bool = False,
    judge_config: JudgeConfig | None = None,
    judge_blocking: bool = False,
) -> GateResult:
    goldens = {item.id: item for item in load_directory(golden_dir)}
    try:
        candidates = {item.id: item for item in load_directory(candidate_dir)}
    except LoadError as exc:
        return GateResult(
            results=[
                TrajectoryResult(
                    trajectory_id="(load)",
                    name="candidate load",
                    status="fail",
                    findings=[
                        Finding(
                            category=PARSE_ERROR,
                            severity="blocking",
                            message=str(exc),
                            trajectory_id="(load)",
                        )
                    ],
                    diff_summary="candidate directory failed to load",
                )
            ],
            fail_on_warning=fail_on_warning,
        )

    judge = OpenAICompatibleJudge(judge_config) if judge_config is not None else None
    results: list[TrajectoryResult] = []

    for trajectory_id, golden in goldens.items():
        candidate = candidates.get(trajectory_id)
        if candidate is None:
            results.append(
                TrajectoryResult(
                    trajectory_id=trajectory_id,
                    name=golden.name or trajectory_id,
                    status="fail",
                    findings=[
                        Finding(
                            category=MISSING_CANDIDATE,
                            severity="blocking",
                            message=f"no candidate trajectory found for {trajectory_id}",
                            trajectory_id=trajectory_id,
                        )
                    ],
                    golden_tokens=golden.usage.total_tokens,
                    golden_latency_ms=golden.latency_ms,
                    golden_sequence=golden.tool_sequence(),
                    diff_summary="candidate missing",
                )
            )
            continue
        results.append(
            evaluate_pair(
                golden,
                candidate,
                judge=judge,
                judge_blocking=judge_blocking,
            )
        )

    for trajectory_id, candidate in candidates.items():
        if trajectory_id in goldens:
            continue
        results.append(
            TrajectoryResult(
                trajectory_id=trajectory_id,
                name=candidate.name or trajectory_id,
                status="warn",
                findings=[
                    Finding(
                        category=EXTRA_CANDIDATE,
                        severity="warning",
                        message=f"candidate {trajectory_id} has no golden baseline",
                        trajectory_id=trajectory_id,
                    )
                ],
                candidate_tokens=candidate.usage.total_tokens,
                candidate_latency_ms=candidate.latency_ms,
                candidate_sequence=candidate.tool_sequence(),
                diff_summary="extra candidate",
            )
        )

    results.sort(key=lambda item: item.trajectory_id)
    return GateResult(results=results, fail_on_warning=fail_on_warning)


def evaluate_path_pair(golden: str | Path, candidate: str | Path, **kwargs: object) -> GateResult:
    golden_items = load_path(golden)
    candidate_items = load_path(candidate)
    if len(golden_items) == 1 and len(candidate_items) == 1 and Path(golden).is_file():
        result = evaluate_pair(golden_items[0], candidate_items[0])
        fail_on_warning = bool(kwargs.get("fail_on_warning", False))
        return GateResult(results=[result], fail_on_warning=fail_on_warning)
    return evaluate_directories(golden, candidate, fail_on_warning=bool(kwargs.get("fail_on_warning", False)))


def _with_golden_invariants(golden: Trajectory, candidate: Trajectory) -> Trajectory:
    """Candidate runs inherit golden guardrails so CI cannot silently drop checks."""
    merged = Trajectory(
        id=candidate.id,
        prompt=candidate.prompt,
        steps=candidate.steps,
        final_output=candidate.final_output,
        name=candidate.name,
        schema_version=candidate.schema_version,
        context=candidate.context,
        usage=candidate.usage,
        latency_ms=candidate.latency_ms,
        invariants=golden.invariants,
        metadata=candidate.metadata,
        source_path=candidate.source_path,
    )
    return merged


def _status_for(findings: list[Finding]) -> Status:
    if any(finding.severity == "blocking" for finding in findings):
        return "fail"
    if findings:
        return "warn"
    return "pass"
