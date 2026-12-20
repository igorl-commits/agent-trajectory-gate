from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from trajectory_gate.engine import evaluate_pair
from trajectory_gate.errors import JudgeError
from trajectory_gate.judge import JudgeConfig, OpenAICompatibleJudge
from trajectory_gate.synthetics import golden_trajectory


class _FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self._payload = payload

    def read(self) -> bytes:
        return json.dumps(self._payload).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_judge_parses_openai_compatible_response() -> None:
    golden = golden_trajectory("support_ticket_triage")
    body = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {"pass": True, "score": 0.98, "reason": "candidate matches golden"}
                    )
                }
            }
        ]
    }
    judge = OpenAICompatibleJudge(
        JudgeConfig(base_url="https://judge.example.test/v1/", api_key="demo", model="demo-judge")
    )
    with patch("urllib.request.urlopen", return_value=_FakeResponse(body)) as mocked:
        verdict = judge.judge(golden, golden)
    assert verdict.passed is True
    assert verdict.score == 0.98
    request = mocked.call_args[0][0]
    assert request.full_url.endswith("/chat/completions")
    sent = json.loads(request.data.decode("utf-8"))
    assert sent["model"] == "demo-judge"
    assert sent["temperature"] == 0


def test_judge_reject_is_warning_by_default() -> None:
    golden = golden_trajectory("support_ticket_triage")
    judge = MagicMock()
    judge.judge.return_value = type(
        "Verdict",
        (),
        {"passed": False, "reason": "tone drifted", "score": 0.2, "model": "demo-judge"},
    )()
    result = evaluate_pair(golden, golden, judge=judge, judge_blocking=False)
    assert result.status == "warn"
    assert result.findings[0].category == "judge_reject"


def test_judge_config_requires_endpoint() -> None:
    with pytest.raises(JudgeError, match="TRAJECTORY_GATE_JUDGE_BASE_URL"):
        JudgeConfig.from_env(base_url="", model="")
