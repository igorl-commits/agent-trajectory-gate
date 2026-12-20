"""Command-line interface for the trajectory gate."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from trajectory_gate.engine import evaluate_directories, evaluate_trajectory
from trajectory_gate.errors import JudgeError, LoadError, SchemaError, TrajectoryGateError
from trajectory_gate.judge import JudgeConfig
from trajectory_gate.loader import dump_trajectory, load_file, load_path
from trajectory_gate.record import build_trajectory, parse_step_spec, record_synthetic, write_demo_suite
from trajectory_gate.report import load_gate_result, render_report
from trajectory_gate.synthetics import list_synthetics

DEFAULT_STATE_DIR = Path(".trajectory-gate")
DEFAULT_RESULT_PATH = DEFAULT_STATE_DIR / "last-run.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        return int(args.func(args))
    except (LoadError, SchemaError, JudgeError, TrajectoryGateError, ValueError, KeyError) as exc:
        print(f"trajectory-gate: {exc}", file=sys.stderr)
        return 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trajectory-gate",
        description="Deterministic PR golden-trajectory CI/CD regression gate.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="Replay candidate trajectories against golden baselines.")
    run.add_argument("--golden", required=True, help="Golden trajectory file or directory")
    run.add_argument("--candidate", required=True, help="Candidate trajectory file or directory")
    run.add_argument("--json", dest="json_path", help="Write JSON results to this path")
    run.add_argument("--markdown", dest="markdown_path", help="Write Markdown report to this path")
    run.add_argument("--fail-on-warning", action="store_true", help="Treat warnings as blocking")
    run.add_argument("--judge", action="store_true", help="Enable the optional OpenAI-compatible judge")
    run.add_argument("--judge-blocking", action="store_true", help="Treat judge rejects as blocking")
    run.add_argument("--judge-base-url", help="OpenAI-compatible base URL")
    run.add_argument("--judge-model", help="Judge model name")
    run.add_argument("--judge-api-key", help="Judge API key; defaults to TRAJECTORY_GATE_JUDGE_API_KEY")
    run.set_defaults(func=_cmd_run)

    report = sub.add_parser("report", help="Render a previously computed or fresh gate report.")
    report.add_argument("--format", default="markdown", choices=["markdown", "json", "text"])
    report.add_argument("--input", help="JSON results from `trajectory-gate run --json`")
    report.add_argument("--golden", help="Golden trajectory file or directory")
    report.add_argument("--candidate", help="Candidate trajectory file or directory")
    report.add_argument("--output", help="Write the report to this path instead of stdout")
    report.add_argument("--fail-on-warning", action="store_true")
    report.set_defaults(func=_cmd_report)

    record = sub.add_parser("record", help="Create golden trajectory fixtures.")
    record.add_argument("--id", dest="trajectory_id", help="Trajectory id")
    record.add_argument("--out", required=True, help="Output file or directory")
    record.add_argument("--prompt", default="", help="Prompt text")
    record.add_argument("--output-text", dest="final_output", default="", help="Final agent output")
    record.add_argument(
        "--step",
        action="append",
        default=[],
        help="Recorded step as tool::{json args}::{json response}",
    )
    record.add_argument("--from-json", help="Build a fixture from an existing JSON document")
    record.add_argument("--synthetic", help="Write a built-in synthetic golden by id")
    record.add_argument("--demo-suite", action="store_true", help="Write the full synthetic demo suite")
    record.add_argument("--list-synthetics", action="store_true", help="List built-in synthetic ids")
    record.set_defaults(func=_cmd_record)

    validate = sub.add_parser("validate", help="Validate and replay trajectory files.")
    validate.add_argument("path", help="Trajectory file or directory")
    validate.set_defaults(func=_cmd_validate)

    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    judge_config = None
    if args.judge:
        judge_config = JudgeConfig.from_env(
            base_url=args.judge_base_url,
            api_key=args.judge_api_key,
            model=args.judge_model,
        )
    result = evaluate_directories(
        args.golden,
        args.candidate,
        fail_on_warning=args.fail_on_warning,
        judge_config=judge_config,
        judge_blocking=args.judge_blocking,
    )
    DEFAULT_STATE_DIR.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result.to_dict(), indent=2) + "\n"
    DEFAULT_RESULT_PATH.write_text(payload, encoding="utf-8")
    if args.json_path:
        Path(args.json_path).write_text(payload, encoding="utf-8")
    markdown = render_report(result, "markdown")
    if args.markdown_path:
        Path(args.markdown_path).write_text(markdown, encoding="utf-8")
    sys.stdout.write(render_report(result, "text"))
    return result.exit_code


def _cmd_report(args: argparse.Namespace) -> int:
    if args.golden and args.candidate:
        result = evaluate_directories(
            args.golden,
            args.candidate,
            fail_on_warning=args.fail_on_warning,
        )
    else:
        input_path = Path(args.input) if args.input else DEFAULT_RESULT_PATH
        if not input_path.exists():
            raise LoadError(
                "no report input found; pass --input, --golden/--candidate, or run `trajectory-gate run` first"
            )
        payload = json.loads(input_path.read_text(encoding="utf-8"))
        result = load_gate_result(payload)
        result.fail_on_warning = args.fail_on_warning or result.fail_on_warning
    rendered = render_report(result, args.format)
    if args.output:
        Path(args.output).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return result.exit_code


def _cmd_record(args: argparse.Namespace) -> int:
    if args.list_synthetics:
        for item in list_synthetics():
            print(item)
        return 0
    if args.demo_suite:
        written = write_demo_suite(args.out)
        total = sum(len(paths) for paths in written.values())
        print(f"wrote {total} synthetic trajectories under {args.out}")
        return 0
    if args.synthetic:
        path = record_synthetic(args.synthetic, args.out)
        print(f"wrote {path}")
        return 0
    if args.from_json:
        document = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
        trajectory = build_trajectory(
            trajectory_id=document["id"],
            prompt=document["prompt"],
            steps=document.get("steps", []),
            final_output=document.get("final_output", ""),
            name=document.get("name"),
            context=document.get("context"),
            usage=document.get("usage"),
            latency_ms=float(document.get("latency_ms", 0)),
            invariants=document.get("invariants"),
        )
        path = dump_trajectory(trajectory, args.out)
        print(f"wrote {path}")
        return 0
    if not args.trajectory_id or not args.prompt:
        raise SchemaError("record requires --id and --prompt, or --synthetic / --demo-suite / --from-json")
    steps = [parse_step_spec(spec) for spec in args.step]
    for index, step in enumerate(steps):
        step["index"] = index
    trajectory = build_trajectory(
        trajectory_id=args.trajectory_id,
        prompt=args.prompt,
        steps=steps,
        final_output=args.final_output,
    )
    path = dump_trajectory(trajectory, args.out)
    print(f"wrote {path}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    trajectories = load_path(args.path)
    failed = 0
    for trajectory in trajectories:
        findings = evaluate_trajectory(trajectory)
        blocking = [item for item in findings if item.severity == "blocking"]
        status = "FAIL" if blocking else ("WARN" if findings else "PASS")
        print(f"[{status}] {trajectory.id} ({trajectory.source_path})")
        for finding in findings:
            print(f"    - {finding.severity}: {finding.category}: {finding.message}")
        if blocking:
            failed += 1
    return 1 if failed else 0


def load_single(path: str) -> None:
    """Helper kept for library-style CLI debugging."""
    load_file(path)
