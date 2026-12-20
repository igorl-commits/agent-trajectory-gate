"""Domain errors for trajectory loading, replay, and CLI usage."""

from __future__ import annotations


class TrajectoryGateError(Exception):
    """Base error for the trajectory gate."""


class SchemaError(TrajectoryGateError):
    """Raised when a trajectory document fails schema validation."""


class LoadError(TrajectoryGateError):
    """Raised when a trajectory file cannot be read or parsed."""


class ReplayError(TrajectoryGateError):
    """Raised when a recorded trajectory cannot be replayed deterministically."""


class JudgeError(TrajectoryGateError):
    """Raised when the optional LLM judge adapter fails."""
