"""Schedule validation use case; contains no HTTP route concerns or persistence."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.core.errors import AppError
from app.domain.canonical import canonical_sha256
from app.domain.models import SCHEMA_VERSION, ContractModel, SchedulingProblem
from app.scheduling.limits import (
    MAX_CANDIDATES,
    MAX_HORIZON_MINUTES,
    MAX_MACHINES,
    MAX_OPERATIONS,
    MAX_ORDERS,
    MAX_WORKERS,
)
from app.scheduling.validation import (
    ProblemDiagnostic,
    ProblemValidationError,
    validate_problem,
)


class ScheduleValidationCounts(ContractModel):
    orders: int
    operations: int
    machines: int
    workers: int
    candidates: int


class ScheduleLimitUsage(ContractModel):
    maximum_orders: int = MAX_ORDERS
    maximum_operations: int = MAX_OPERATIONS
    maximum_machines: int = MAX_MACHINES
    maximum_workers: int = MAX_WORKERS
    maximum_candidates: int = MAX_CANDIDATES
    maximum_horizon_minutes: int = MAX_HORIZON_MINUTES


class ScheduleValidationData(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    normalized_problem: SchedulingProblem
    counts: ScheduleValidationCounts
    warnings: tuple[ProblemDiagnostic, ...] = ()
    infeasibility_diagnostics: tuple[ProblemDiagnostic, ...] = ()
    limit_usage: ScheduleLimitUsage = Field(default_factory=ScheduleLimitUsage)
    canonical_preview_hash: str


def validate_schedule(problem: SchedulingProblem) -> ScheduleValidationData:
    try:
        validated = validate_problem(problem)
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
    return ScheduleValidationData(
        normalized_problem=problem,
        counts=ScheduleValidationCounts(
            orders=len(problem.orders),
            operations=validated.operation_count,
            machines=len(problem.machines),
            workers=len(problem.workers),
            candidates=validated.candidate_count,
        ),
        warnings=validated.warnings,
        canonical_preview_hash=canonical_sha256(problem),
    )
