"""PR Golden-Trajectory CI/CD Regression Gate."""

from trajectory_gate.engine import evaluate_directories, evaluate_pair, evaluate_trajectory
from trajectory_gate.loader import load_directory, load_file, load_path
from trajectory_gate.models import GateResult, Trajectory, TrajectoryResult
from trajectory_gate.report import render_report

__all__ = [
    "GateResult",
    "Trajectory",
    "TrajectoryResult",
    "evaluate_directories",
    "evaluate_pair",
    "evaluate_trajectory",
    "load_directory",
    "load_file",
    "load_path",
    "render_report",
]

__version__ = "0.1.0"
