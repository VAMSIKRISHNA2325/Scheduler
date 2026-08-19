"""Application service for pure dispatching-rule baseline execution."""

from __future__ import annotations

from app.core.errors import AppError
from app.domain.models import ScheduleResult, SchedulingProblem
from app.scheduling.baselines import (
    InternalSolutionValidationError,
    UnsupportedBaselineAlgorithm,
    UnsupportedBaselineDisruption,
    schedule_baseline,
)
from app.scheduling.validation import ProblemValidationError


def run_baseline(problem: SchedulingProblem) -> ScheduleResult:
    try:
        return schedule_baseline(problem)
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
    except UnsupportedBaselineAlgorithm as exc:
        raise AppError(
            code="UNSUPPORTED_BASELINE_ALGORITHM",
            message=str(exc),
            status_code=422,
        ) from exc
    except UnsupportedBaselineDisruption as exc:
        raise AppError(
            code="DISRUPTION_REQUIRES_RESCHEDULING",
            message=str(exc),
            status_code=422,
        ) from exc
    except InternalSolutionValidationError as exc:
        raise AppError(
            code="INTERNAL_SOLUTION_VALIDATION_FAILED",
            message="The generated schedule failed independent validation.",
            status_code=500,
            details={"issueCodes": [issue.code for issue in exc.issues]},
        ) from exc
