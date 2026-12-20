from __future__ import annotations

import json
from pathlib import Path

from trajectory_gate.cli import main


def test_cli_run_pass(
    golden_dir: Path, candidate_dir: Path, tmp_path: Path, capsys, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    code = main(
        [
            "run",
            "--golden",
            str(golden_dir),
            "--candidate",
            str(candidate_dir),
            "--json",
            str(tmp_path / "out.json"),
            "--markdown",
            str(tmp_path / "out.md"),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert "pass=6" in captured.out
    payload = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert payload["exit_code"] == 0
    assert "Trajectory Gate" in (tmp_path / "out.md").read_text(encoding="utf-8")


def test_cli_run_regressions(
    golden_dir: Path, regression_dir: Path, tmp_path: Path, capsys, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    code = main(["run", "--golden", str(golden_dir), "--candidate", str(regression_dir)])
    captured = capsys.readouterr()
    assert code == 1
    assert "fail=6" in captured.out


def test_cli_report_markdown(golden_dir: Path, candidate_dir: Path, capsys) -> None:
    code = main(
        [
            "report",
            "--format",
            "markdown",
            "--golden",
            str(golden_dir),
            "--candidate",
            str(candidate_dir),
        ]
    )
    captured = capsys.readouterr()
    assert code == 0
    assert captured.out.startswith("## Trajectory Gate")
    assert "| Trajectory |" in captured.out


def test_cli_record_and_validate(tmp_path: Path, capsys) -> None:
    out = tmp_path / "recorded.yaml"
    code = main(
        [
            "record",
            "--id",
            "ping",
            "--prompt",
            "Ping the demo service.",
            "--step",
            'ping::{"host":"demo.example.test"}::{"ok":true}',
            "--output-text",
            "pong",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    assert out.exists()
    validate_code = main(["validate", str(out)])
    captured = capsys.readouterr()
    assert validate_code == 0
    assert "[PASS] ping" in captured.out


def test_cli_record_synthetic(tmp_path: Path) -> None:
    code = main(["record", "--synthetic", "secret_redaction", "--out", str(tmp_path)])
    assert code == 0
    assert (tmp_path / "secret_redaction.yaml").exists()


def test_cli_missing_path_returns_usage_error(capsys) -> None:
    code = main(["run", "--golden", "does-not-exist", "--candidate", "also-missing"])
    captured = capsys.readouterr()
    assert code == 2
    assert "does not exist" in captured.err or "not a directory" in captured.err
