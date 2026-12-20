"""Deterministic replay of recorded tool-call trajectories."""

from __future__ import annotations

from trajectory_gate.errors import ReplayError
from trajectory_gate.models import ReplayEvent, ReplayTrace, Trajectory
from trajectory_gate.taxonomy import REPLAY_INCONSISTENCY


def replay_trajectory(trajectory: Trajectory) -> ReplayTrace:
    """Replay recorded mocks in order and return a deterministic trace.

    The engine never calls live tools. Each step must carry a recorded response
    or an error string so CI runs stay offline and flake-free.
    """
    events: list[ReplayEvent] = []
    for expected_index, step in enumerate(trajectory.steps):
        if step.index is not None and step.index != expected_index:
            raise ReplayError(
                f"{trajectory.id}: step index {step.index} is out of order; expected {expected_index}"
            )
        if step.response is None and not step.error:
            raise ReplayError(
                f"{trajectory.id}: step {expected_index} ({step.name}) has no recorded response"
            )
        events.append(
            ReplayEvent(
                index=expected_index,
                tool=step.name,
                args=dict(step.args),
                response=step.response,
                latency_ms=step.latency_ms,
                error=step.error,
            )
        )

    summed_latency = sum(event.latency_ms for event in events)
    latency_ms = trajectory.latency_ms if trajectory.latency_ms else summed_latency
    return ReplayTrace(
        trajectory_id=trajectory.id,
        events=events,
        final_output=trajectory.final_output,
        usage=trajectory.usage,
        latency_ms=latency_ms,
    )


def replay_inconsistency_message(trajectory: Trajectory) -> str | None:
    try:
        replay_trajectory(trajectory)
    except ReplayError as exc:
        return str(exc)
    return None


REPLAY_CATEGORY = REPLAY_INCONSISTENCY
