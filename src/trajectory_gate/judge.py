"""Optional OpenAI-compatible LLM-as-judge adapter.

The deterministic engine is the default CI path. This adapter is opt-in and
talks to any Chat Completions endpoint that accepts the OpenAI request shape.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

from trajectory_gate.errors import JudgeError
from trajectory_gate.models import Trajectory

DEFAULT_TIMEOUT_S = 30.0


@dataclass(frozen=True)
class JudgeConfig:
    base_url: str
    api_key: str
    model: str
    timeout_s: float = DEFAULT_TIMEOUT_S

    @classmethod
    def from_env(
        cls,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> JudgeConfig:
        resolved_url = base_url or os.environ.get("TRAJECTORY_GATE_JUDGE_BASE_URL", "")
        resolved_key = api_key or os.environ.get("TRAJECTORY_GATE_JUDGE_API_KEY", "")
        resolved_model = model or os.environ.get("TRAJECTORY_GATE_JUDGE_MODEL", "")
        if not resolved_url or not resolved_model:
            raise JudgeError(
                "judge requires TRAJECTORY_GATE_JUDGE_BASE_URL and TRAJECTORY_GATE_JUDGE_MODEL "
                "(or matching CLI flags)"
            )
        return cls(
            base_url=resolved_url.rstrip("/") + "/",
            api_key=resolved_key,
            model=resolved_model,
            timeout_s=timeout_s,
        )


@dataclass(frozen=True)
class JudgeVerdict:
    passed: bool
    score: float
    reason: str
    model: str
    raw: dict[str, Any]


class OpenAICompatibleJudge:
    """Minimal Chat Completions client using the standard library."""

    def __init__(self, config: JudgeConfig) -> None:
        self.config = config

    def judge(self, golden: Trajectory, candidate: Trajectory) -> JudgeVerdict:
        payload = {
            "model": self.config.model,
            "temperature": 0,
            "response_format": {"type": "json_object"},
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "You are a strict regression judge for recorded agent trajectories. "
                        "Compare the candidate run to the golden baseline. "
                        "Reply with JSON only: "
                        '{"pass": boolean, "score": number, "reason": string}.'
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "golden": _brief(golden),
                            "candidate": _brief(candidate),
                        },
                        sort_keys=True,
                    ),
                },
            ],
        }
        body = self._post(payload)
        return _parse_verdict(body, self.config.model)

    def _post(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = urljoin(self.config.base_url, "chat/completions")
        data = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        request = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout_s) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.URLError as exc:
            raise JudgeError(f"judge request failed: {exc}") from exc
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise JudgeError("judge returned non-JSON HTTP body") from exc
        if not isinstance(parsed, dict):
            raise JudgeError("judge returned a non-object JSON body")
        return parsed


def _brief(trajectory: Trajectory) -> dict[str, Any]:
    return {
        "id": trajectory.id,
        "prompt": trajectory.prompt,
        "tools": trajectory.tool_sequence(),
        "final_output": trajectory.final_output,
        "tokens": trajectory.usage.total_tokens,
        "latency_ms": trajectory.latency_ms,
    }


def _parse_verdict(body: dict[str, Any], model: str) -> JudgeVerdict:
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise JudgeError("judge response missing choices[0].message.content") from exc
    if not isinstance(content, str):
        raise JudgeError("judge message content must be a string")
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        raise JudgeError("judge message content is not JSON") from exc
    if not isinstance(parsed, dict) or "pass" not in parsed:
        raise JudgeError("judge JSON must include a boolean 'pass' field")
    passed = bool(parsed["pass"])
    score_raw = parsed.get("score", 1.0 if passed else 0.0)
    try:
        score = float(score_raw)
    except (TypeError, ValueError) as exc:
        raise JudgeError("judge score must be numeric") from exc
    reason = parsed.get("reason", "no reason provided")
    if not isinstance(reason, str):
        reason = str(reason)
    return JudgeVerdict(passed=passed, score=score, reason=reason, model=model, raw=parsed)
