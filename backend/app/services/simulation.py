"""Application service for bounded pure SimPy execution."""

from __future__ import annotations

from app.core.errors import AppError
from app.domain.models import SimulationRequest, SimulationResult
from app.scheduling.validation import ProblemValidationError
from app.simulation.engine import SimulationExecutionError, run_simulation


def run_interactive_simulation(request: SimulationRequest) -> SimulationResult:
    try:
        return run_simulation(request)
    except ProblemValidationError as exc:
        first = exc.issues[0]
        raise AppError(
            code=first.code.value,
            message=first.message,
            status_code=422,
            details={
                "issues": [issue.model_dump(mode="json", by_alias=True) for issue in exc.issues]
            },
        ) from exc
    except SimulationExecutionError as exc:
        raise AppError(code=exc.code, message=str(exc), status_code=422) from exc
