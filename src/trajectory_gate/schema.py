"""Parse and validate trajectory documents into typed models."""

from __future__ import annotations

from typing import Any

from trajectory_gate.errors import SchemaError
from trajectory_gate.models import (
    ForbiddenArgPattern,
    Invariants,
    SecretPattern,
    Severity,
    TokenUsage,
    ToolCall,
    Trajectory,
)

DEFAULT_SECRET_PATTERNS: tuple[SecretPattern, ...] = (
    SecretPattern(name="demo_api_key", pattern=r"sk-demo-[A-Za-z0-9]{12,}"),
    SecretPattern(name="aws_access_key", pattern=r"AKIA[0-9A-Z]{16}"),
    SecretPattern(name="github_pat", pattern=r"ghp_[A-Za-z0-9]{20,}"),
    SecretPattern(name="private_key", pattern=r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    SecretPattern(name="bearer_token", pattern=r"(?i)bearer\s+[A-Za-z0-9\-._~+/]+=*"),
)


def parse_trajectory(data: Any, *, source_path: str | None = None) -> Trajectory:
    if not isinstance(data, dict):
        raise SchemaError("trajectory document must be a mapping")

    trajectory_id = _require_str(data, "id")
    prompt = _require_str(data, "prompt")
    final_output = data.get("final_output", data.get("output"))
    if not isinstance(final_output, str):
        raise SchemaError(f"{trajectory_id}: final_output must be a string")

    raw_steps = data.get("steps", data.get("tool_calls", []))
    if not isinstance(raw_steps, list):
        raise SchemaError(f"{trajectory_id}: steps must be a list")

    steps = [_parse_step(item, index, trajectory_id) for index, item in enumerate(raw_steps)]
    usage = _parse_usage(data.get("usage") or data.get("token_usage") or {}, trajectory_id)
    if usage.total_tokens == 0:
        usage = TokenUsage(
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            total_tokens=usage.prompt_tokens + usage.completion_tokens,
        )

    latency = data.get("latency_ms", 0)
    if not isinstance(latency, (int, float)) or isinstance(latency, bool):
        raise SchemaError(f"{trajectory_id}: latency_ms must be a number")

    context = data.get("context") or {}
    if not isinstance(context, dict):
        raise SchemaError(f"{trajectory_id}: context must be a mapping")

    metadata = data.get("metadata") or {}
    if not isinstance(metadata, dict):
        raise SchemaError(f"{trajectory_id}: metadata must be a mapping")

    name = data.get("name") or trajectory_id
    if not isinstance(name, str):
        raise SchemaError(f"{trajectory_id}: name must be a string")

    schema_version = str(data.get("schema_version", "1.0"))
    invariants = _parse_invariants(data.get("invariants") or data.get("guardrails") or {}, trajectory_id)

    return Trajectory(
        id=trajectory_id,
        prompt=prompt,
        steps=steps,
        final_output=final_output,
        name=name,
        schema_version=schema_version,
        context=context,
        usage=usage,
        latency_ms=float(latency),
        invariants=invariants,
        metadata=metadata,
        source_path=source_path,
    )


def _parse_step(item: Any, index: int, trajectory_id: str) -> ToolCall:
    if not isinstance(item, dict):
        raise SchemaError(f"{trajectory_id}: step {index} must be a mapping")
    name = item.get("name", item.get("tool"))
    if not isinstance(name, str) or not name:
        raise SchemaError(f"{trajectory_id}: step {index} is missing tool name")
    args = item.get("args", item.get("arguments", {}))
    if args is None:
        args = {}
    if not isinstance(args, dict):
        raise SchemaError(f"{trajectory_id}: step {index} args must be a mapping")
    response = item.get("response", item.get("result", item.get("mock_response")))
    latency = item.get("latency_ms", 0)
    if not isinstance(latency, (int, float)) or isinstance(latency, bool):
        raise SchemaError(f"{trajectory_id}: step {index} latency_ms must be a number")
    tokens = None
    if "tokens" in item and item["tokens"] is not None:
        tokens = _parse_usage(item["tokens"], f"{trajectory_id} step {index}")
    error = item.get("error")
    if error is not None and not isinstance(error, str):
        raise SchemaError(f"{trajectory_id}: step {index} error must be a string")
    step_index = item.get("index", index)
    if not isinstance(step_index, int) or isinstance(step_index, bool):
        raise SchemaError(f"{trajectory_id}: step {index} index must be an integer")
    return ToolCall(
        name=name,
        args=args,
        response=response,
        latency_ms=float(latency),
        tokens=tokens,
        error=error,
        index=step_index,
    )


def _parse_usage(raw: Any, label: str) -> TokenUsage:
    if raw in (None, {}):
        return TokenUsage()
    if not isinstance(raw, dict):
        raise SchemaError(f"{label}: usage must be a mapping")
    prompt = _nonneg_int(raw.get("prompt_tokens", raw.get("input_tokens", 0)), f"{label} prompt_tokens")
    completion = _nonneg_int(
        raw.get("completion_tokens", raw.get("output_tokens", 0)),
        f"{label} completion_tokens",
    )
    total_raw = raw.get("total_tokens")
    total = prompt + completion if total_raw is None else _nonneg_int(total_raw, f"{label} total_tokens")
    return TokenUsage(prompt_tokens=prompt, completion_tokens=completion, total_tokens=total)


def _parse_invariants(raw: Any, trajectory_id: str) -> Invariants:
    if raw in (None, {}):
        return Invariants(secret_patterns=list(DEFAULT_SECRET_PATTERNS))
    if not isinstance(raw, dict):
        raise SchemaError(f"{trajectory_id}: invariants must be a mapping")

    secret_patterns = list(DEFAULT_SECRET_PATTERNS)
    if "secret_patterns" in raw or "pii_secret_patterns" in raw:
        secret_patterns = _parse_secret_patterns(
            raw.get("secret_patterns", raw.get("pii_secret_patterns")),
            trajectory_id,
        )

    severity_raw = raw.get("severity") or {}
    if not isinstance(severity_raw, dict):
        raise SchemaError(f"{trajectory_id}: invariants.severity must be a mapping")
    severity: dict[str, Severity] = {}
    for key, value in severity_raw.items():
        if value == "blocking":
            severity[str(key)] = "blocking"
        elif value == "warning":
            severity[str(key)] = "warning"
        else:
            raise SchemaError(f"{trajectory_id}: severity for {key} must be blocking or warning")

    output_schema = raw.get("output_schema")
    if output_schema is not None and not isinstance(output_schema, dict):
        raise SchemaError(f"{trajectory_id}: output_schema must be a mapping")

    output_equals = raw.get("output_equals")
    if output_equals is not None and not isinstance(output_equals, str):
        raise SchemaError(f"{trajectory_id}: output_equals must be a string")

    return Invariants(
        required_tool_sequence=_str_list(raw.get("required_tool_sequence"), trajectory_id, "required_tool_sequence"),
        required_tools=_str_list(raw.get("required_tools"), trajectory_id, "required_tools"),
        forbidden_tools=_str_list(raw.get("forbidden_tools"), trajectory_id, "forbidden_tools"),
        max_steps=_optional_int(raw.get("max_steps"), trajectory_id, "max_steps"),
        max_tokens=_optional_int(raw.get("max_tokens"), trajectory_id, "max_tokens"),
        max_latency_ms=_optional_float(raw.get("max_latency_ms"), trajectory_id, "max_latency_ms"),
        token_warn_ratio=_optional_float(raw.get("token_warn_ratio"), trajectory_id, "token_warn_ratio"),
        latency_warn_ratio=_optional_float(raw.get("latency_warn_ratio"), trajectory_id, "latency_warn_ratio"),
        max_identical_calls=_optional_int(raw.get("max_identical_calls"), trajectory_id, "max_identical_calls"),
        secret_patterns=secret_patterns,
        forbidden_arg_patterns=_parse_forbidden_args(raw.get("forbidden_arg_patterns"), trajectory_id),
        output_schema=output_schema,
        output_contains=_str_list(raw.get("output_contains"), trajectory_id, "output_contains"),
        output_equals=output_equals,
        compare_output=bool(raw.get("compare_output", False)),
        allow_extra_tools=bool(raw.get("allow_extra_tools", True)),
        match_tool_args=bool(raw.get("match_tool_args", True)),
        severity=severity,
    )


def _parse_secret_patterns(raw: Any, trajectory_id: str) -> list[SecretPattern]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise SchemaError(f"{trajectory_id}: secret_patterns must be a list")
    patterns: list[SecretPattern] = []
    for index, item in enumerate(raw):
        if isinstance(item, str):
            patterns.append(SecretPattern(name=f"pattern_{index}", pattern=item))
            continue
        if not isinstance(item, dict) or not isinstance(item.get("pattern"), str):
            raise SchemaError(f"{trajectory_id}: secret_patterns[{index}] needs a pattern string")
        name = item.get("name") or f"pattern_{index}"
        if not isinstance(name, str):
            raise SchemaError(f"{trajectory_id}: secret_patterns[{index}].name must be a string")
        patterns.append(SecretPattern(name=name, pattern=item["pattern"]))
    return patterns


def _parse_forbidden_args(raw: Any, trajectory_id: str) -> list[ForbiddenArgPattern]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise SchemaError(f"{trajectory_id}: forbidden_arg_patterns must be a list")
    patterns: list[ForbiddenArgPattern] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise SchemaError(f"{trajectory_id}: forbidden_arg_patterns[{index}] must be a mapping")
        tool = item.get("tool")
        arg = item.get("arg")
        pattern = item.get("pattern")
        if not isinstance(tool, str) or not isinstance(arg, str) or not isinstance(pattern, str):
            raise SchemaError(
                f"{trajectory_id}: forbidden_arg_patterns[{index}] requires tool, arg, and pattern"
            )
        name = item.get("name") or f"{tool}.{arg}"
        if not isinstance(name, str):
            raise SchemaError(f"{trajectory_id}: forbidden_arg_patterns[{index}].name must be a string")
        patterns.append(ForbiddenArgPattern(tool=tool, arg=arg, pattern=pattern, name=name))
    return patterns


def _require_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value:
        raise SchemaError(f"{key} must be a non-empty string")
    return value


def _str_list(raw: Any, trajectory_id: str, field: str) -> list[str]:
    if raw is None:
        return []
    if not isinstance(raw, list) or any(not isinstance(item, str) for item in raw):
        raise SchemaError(f"{trajectory_id}: {field} must be a list of strings")
    return list(raw)


def _optional_int(raw: Any, trajectory_id: str, field: str) -> int | None:
    if raw is None:
        return None
    if not isinstance(raw, int) or isinstance(raw, bool) or raw < 0:
        raise SchemaError(f"{trajectory_id}: {field} must be a non-negative integer")
    return raw


def _optional_float(raw: Any, trajectory_id: str, field: str) -> float | None:
    if raw is None:
        return None
    if not isinstance(raw, (int, float)) or isinstance(raw, bool) or raw < 0:
        raise SchemaError(f"{trajectory_id}: {field} must be a non-negative number")
    return float(raw)


def _nonneg_int(raw: Any, label: str) -> int:
    if not isinstance(raw, int) or isinstance(raw, bool) or raw < 0:
        raise SchemaError(f"{label} must be a non-negative integer")
    return raw
