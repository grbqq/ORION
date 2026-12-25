"""Experiment-layer errors (safe for API clients)."""

from __future__ import annotations

from orion_core.errors import OrionError


class ExperimentExecutionError(OrionError):
    code = "experiment_execution_failed"
    status_code = 500
    default_message = "The experiment execution failed."
