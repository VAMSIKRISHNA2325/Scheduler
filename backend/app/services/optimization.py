"""Application service for bounded in-process CP-SAT optimization."""

from __future__ import annotations

from app.core.errors import AppError
from app.domain.enums import ScheduleAlgorithm
from app.domain.models import ScheduleResult, SchedulingProblem
from app.scheduling.objective import ObjectiveConfigurationError
from app.scheduling.optimization.builder import ModelOverflowError
from app.scheduling.optimization.solver import (
    OptimizationResultValidationError,
    OptimizationRuntimeError,
    UnsupportedOptimizationDisruption,
    optimize_schedule,
)
from app.scheduling.validation import ProblemValidationError


def run_optimization(problem: SchedulingProblem) -> ScheduleResult:
    if problem.algorithm != ScheduleAlgorithm.CP_SAT:
        raise AppError(
            code="UNSUPPORTED_OPTIMIZATION_ALGORITHM",
            message="The optimization endpoint requires the CP_SAT algorithm.",
            status_code=422,
        )
    try:
        return optimize_schedule(problem)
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
    except UnsupportedOptimizationDisruption as exc:
        raise AppError(
            code="DISRUPTION_REQUIRES_RESCHEDULING",
            message=str(exc),
            status_code=422,
        ) from exc
    except ModelOverflowError as exc:
        raise AppError(
            code="MODEL_OVERFLOW_RISK",
            message="The objective cannot be represented safely by CP-SAT.",
            status_code=422,
            details={"estimatedUpperBound": exc.estimated_upper_bound},
        ) from exc
    except ObjectiveConfigurationError as exc:
        raise AppError(
            code="INVALID_OBJECTIVE_CONFIGURATION",
            message=str(exc),
            status_code=422,
        ) from exc
    except OptimizationResultValidationError as exc:
        raise AppError(
            code="INTERNAL_SOLUTION_VALIDATION_FAILED",
            message="The generated schedule failed independent validation.",
            status_code=500,
            details={"issueCodes": [issue.code for issue in exc.issues]},
        ) from exc
    except OptimizationRuntimeError as exc:
        raise AppError(
            code="FAILED",
            message="CP-SAT execution failed.",
            status_code=500,
        ) from exc
