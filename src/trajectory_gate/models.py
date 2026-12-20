"""Typed models for golden and candidate agent trajectories."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Severity = Literal["blocking", "warning"]
Status = Literal["pass", "warn", "fail"]


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass(frozen=True)
class SecretPattern:
    name: str
    pattern: str

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(frozen=True)
class ForbiddenArgPattern:
    tool: str
    arg: str
    pattern: str
    name: str = ""

    def to_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    response: Any = None
    latency_ms: float = 0.0
    tokens: TokenUsage | None = None
    error: str | None = None
    index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "args": self.args,
            "response": self.response,
            "latency_ms": self.latency_ms,
        }
        if self.tokens is not None:
            payload["tokens"] = self.tokens.to_dict()
        if self.error is not None:
            payload["error"] = self.error
        if self.index is not None:
            payload["index"] = self.index
        return payload


@dataclass
class Invariants:
    required_tool_sequence: list[str] = field(default_factory=list)
    required_tools: list[str] = field(default_factory=list)
    forbidden_tools: list[str] = field(default_factory=list)
    max_steps: int | None = None
    max_tokens: int | None = None
    max_latency_ms: float | None = None
    token_warn_ratio: float | None = None
    latency_warn_ratio: float | None = None
    max_identical_calls: int | None = None
    secret_patterns: list[SecretPattern] = field(default_factory=list)
    forbidden_arg_patterns: list[ForbiddenArgPattern] = field(default_factory=list)
    output_schema: dict[str, Any] | None = None
    output_contains: list[str] = field(default_factory=list)
    output_equals: str | None = None
    compare_output: bool = False
    allow_extra_tools: bool = True
    match_tool_args: bool = True
    severity: dict[str, Severity] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "required_tool_sequence": list(self.required_tool_sequence),
            "required_tools": list(self.required_tools),
            "forbidden_tools": list(self.forbidden_tools),
            "allow_extra_tools": self.allow_extra_tools,
            "match_tool_args": self.match_tool_args,
            "compare_output": self.compare_output,
            "output_contains": list(self.output_contains),
            "secret_patterns": [item.to_dict() for item in self.secret_patterns],
            "forbidden_arg_patterns": [item.to_dict() for item in self.forbidden_arg_patterns],
        }
        if self.max_steps is not None:
            payload["max_steps"] = self.max_steps
        if self.max_tokens is not None:
            payload["max_tokens"] = self.max_tokens
        if self.max_latency_ms is not None:
            payload["max_latency_ms"] = self.max_latency_ms
        if self.token_warn_ratio is not None:
            payload["token_warn_ratio"] = self.token_warn_ratio
        if self.latency_warn_ratio is not None:
            payload["latency_warn_ratio"] = self.latency_warn_ratio
        if self.max_identical_calls is not None:
            payload["max_identical_calls"] = self.max_identical_calls
        if self.output_schema is not None:
            payload["output_schema"] = self.output_schema
        if self.output_equals is not None:
            payload["output_equals"] = self.output_equals
        if self.severity:
            payload["severity"] = dict(self.severity)
        return payload


@dataclass
class Trajectory:
    id: str
    prompt: str
    steps: list[ToolCall]
    final_output: str
    name: str = ""
    schema_version: str = "1.0"
    context: dict[str, Any] = field(default_factory=dict)
    usage: TokenUsage = field(default_factory=TokenUsage)
    latency_ms: float = 0.0
    invariants: Invariants = field(default_factory=Invariants)
    metadata: dict[str, Any] = field(default_factory=dict)
    source_path: str | None = None

    def tool_sequence(self) -> list[str]:
        return [step.name for step in self.steps]

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "id": self.id,
            "name": self.name or self.id,
            "prompt": self.prompt,
            "context": self.context,
            "steps": [step.to_dict() for step in self.steps],
            "final_output": self.final_output,
            "usage": self.usage.to_dict(),
            "latency_ms": self.latency_ms,
            "invariants": self.invariants.to_dict(),
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class Finding:
    category: str
    severity: Severity
    message: str
    trajectory_id: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "category": self.category,
            "severity": self.severity,
            "message": self.message,
            "trajectory_id": self.trajectory_id,
            "details": self.details,
        }


@dataclass
class TrajectoryResult:
    trajectory_id: str
    name: str
    status: Status
    findings: list[Finding] = field(default_factory=list)
    golden_tokens: int = 0
    candidate_tokens: int = 0
    golden_latency_ms: float = 0.0
    candidate_latency_ms: float = 0.0
    golden_sequence: list[str] = field(default_factory=list)
    candidate_sequence: list[str] = field(default_factory=list)
    diff_summary: str = ""

    @property
    def token_delta(self) -> int:
        return self.candidate_tokens - self.golden_tokens

    @property
    def latency_delta_ms(self) -> float:
        return self.candidate_latency_ms - self.golden_latency_ms

    def to_dict(self) -> dict[str, Any]:
        return {
            "trajectory_id": self.trajectory_id,
            "name": self.name,
            "status": self.status,
            "findings": [finding.to_dict() for finding in self.findings],
            "golden_tokens": self.golden_tokens,
            "candidate_tokens": self.candidate_tokens,
            "token_delta": self.token_delta,
            "golden_latency_ms": self.golden_latency_ms,
            "candidate_latency_ms": self.candidate_latency_ms,
            "latency_delta_ms": self.latency_delta_ms,
            "golden_sequence": self.golden_sequence,
            "candidate_sequence": self.candidate_sequence,
            "diff_summary": self.diff_summary,
        }


@dataclass
class GateResult:
    results: list[TrajectoryResult]
    fail_on_warning: bool = False

    @property
    def blocking_count(self) -> int:
        return sum(1 for item in self.results if item.status == "fail")

    @property
    def warning_count(self) -> int:
        return sum(1 for item in self.results if item.status == "warn")

    @property
    def pass_count(self) -> int:
        return sum(1 for item in self.results if item.status == "pass")

    @property
    def exit_code(self) -> int:
        if self.blocking_count:
            return 1
        if self.fail_on_warning and self.warning_count:
            return 1
        return 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "pass_count": self.pass_count,
            "warning_count": self.warning_count,
            "blocking_count": self.blocking_count,
            "fail_on_warning": self.fail_on_warning,
            "results": [item.to_dict() for item in self.results],
        }


@dataclass
class ReplayEvent:
    index: int
    tool: str
    args: dict[str, Any]
    response: Any
    latency_ms: float
    error: str | None = None


@dataclass
class ReplayTrace:
    trajectory_id: str
    events: list[ReplayEvent]
    final_output: str
    usage: TokenUsage
    latency_ms: float

    @property
    def tool_sequence(self) -> list[str]:
        return [event.tool for event in self.events]
