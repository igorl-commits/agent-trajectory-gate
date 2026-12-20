"""Minimal library usage: evaluate the included demo fixtures."""

from pathlib import Path

from trajectory_gate import evaluate_directories, render_report

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    result = evaluate_directories(ROOT / "fixtures" / "golden", ROOT / "fixtures" / "candidate")
    print(render_report(result, "text"))
    raise SystemExit(result.exit_code)


if __name__ == "__main__":
    main()
