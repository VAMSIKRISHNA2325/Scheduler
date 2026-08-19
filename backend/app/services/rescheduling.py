"""Application service for pure bounded disruption recovery."""

from __future__ import annotations

from app.core.errors import AppError
from app.domain.models import RescheduleComparison, RescheduleResult, ReschedulingRequest
from app.scheduling.objective import ObjectiveConfigurationError
from app.scheduling.optimization.builder import ModelOverflowError
from app.scheduling.optimization.solver import (
    OptimizationResultValidationError,
    OptimizationRuntimeError,
)
from app.scheduling.recovery.classification import RecoveryValidationError
from app.scheduling.recovery.engine import (
    RecoveryResultValidationError,
    compare_repair_strategies,
    reschedule,
)
from app.scheduling.validation import ProblemValidationError


def _run(request: ReschedulingRequest, compare: bool) -> RescheduleResult | RescheduleComparison:
    try:
        return compare_repair_strategies(request) if compare else reschedule(request)
    except RecoveryValidationError as exc:
        raise AppError(code=exc.code, message=str(exc), status_code=422) from exc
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
    except ModelOverflowError as exc:
        raise AppError(
            code="MODEL_OVERFLOW_RISK",
            message="The recovery objective cannot be represented safely by CP-SAT.",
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
            message="The generated recovery schedule failed independent validation.",
            status_code=500,
            details={
                "issues": [
                    {
                        "code": issue.code,
                        "message": issue.message,
                        "operationId": issue.operation_id,
                    }
                    for issue in exc.issues
                ]
            },
        ) from exc
    except RecoveryResultValidationError as exc:
        raise AppError(
            code="INTERNAL_SOLUTION_VALIDATION_FAILED",
            message="The generated recovery evidence failed independent validation.",
            status_code=500,
        ) from exc
    except OptimizationRuntimeError as exc:
        raise AppError(
            code="FAILED",
            message="CP-SAT recovery execution failed.",
            status_code=500,
        ) from exc


def run_rescheduling(request: ReschedulingRequest) -> RescheduleResult:
    result = _run(request, compare=False)
    assert isinstance(result, RescheduleResult)
    return result


def run_repair_comparison(request: ReschedulingRequest) -> RescheduleComparison:
    result = _run(request, compare=True)
    assert isinstance(result, RescheduleComparison)
    return result
