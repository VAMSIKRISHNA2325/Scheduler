"""Bounded CP-SAT execution, truthful status mapping and result extraction."""

from __future__ import annotations

from importlib.metadata import version as package_version
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ortools.sat.python import cp_model

from app.domain.enums import OperationExecutionStatus, ScheduleAlgorithm, ScheduleStatus
from app.domain.models import (
    ScheduledAssignment,
    ScheduleDiagnostic,
    ScheduleResult,
    SchedulingProblem,
    SolverMetadata,
)
from app.scheduling.metrics import calculate_schedule_metrics, overtime_measure_diagnostics
from app.scheduling.objective import DEFAULT_PRECISION, build_objective_provenance
from app.scheduling.optimization.builder import ModelArtifacts, build_model
from app.scheduling.result_validation import ResultIssue, validate_schedule_result
from app.scheduling.validation import ValidatedProblem, validate_problem


class OptimizationRuntimeError(RuntimeError):
    pass


class UnsupportedOptimizationAlgorithm(ValueError):
    pass


class UnsupportedOptimizationDisruption(ValueError):
    pass


class OptimizationResultValidationError(RuntimeError):
    def __init__(self, issues: tuple[ResultIssue, ...]) -> None:
        super().__init__("The optimizer produced an invalid internal result.")
        self.issues = issues


def map_cp_sat_status(status: cp_model.CpSolverStatus) -> ScheduleStatus:
    from ortools.sat.python import cp_model

    mapping = {
        cp_model.OPTIMAL: ScheduleStatus.OPTIMAL,
        cp_model.FEASIBLE: ScheduleStatus.FEASIBLE,
        cp_model.INFEASIBLE: ScheduleStatus.INFEASIBLE,
        cp_model.MODEL_INVALID: ScheduleStatus.MODEL_INVALID,
        cp_model.UNKNOWN: ScheduleStatus.TIME_LIMIT_NO_SOLUTION,
    }
    return mapping.get(status, ScheduleStatus.FAILED)


def _solver_metadata(
    solver: cp_model.CpSolver,
    raw_status: str,
    status: ScheduleStatus,
    validated: ValidatedProblem,
    artifacts: ModelArtifacts,
) -> SolverMetadata:
    has_solution = status in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}
    objective_value = solver.objective_value if has_solution else None
    best_bound = solver.best_objective_bound if has_solution else None
    relative_gap = None
    if objective_value is not None and best_bound is not None:
        relative_gap = abs(objective_value - best_bound) / max(1.0, abs(objective_value))
    settings = validated.problem.solver
    return SolverMetadata(
        engine_version=package_version("ortools"),
        raw_status=raw_status,
        wall_time_seconds=solver.wall_time,
        objective_value=objective_value,
        best_objective_bound=best_bound,
        relative_gap=relative_gap,
        conflicts=solver.num_conflicts,
        branches=solver.num_branches,
        random_seed=settings.random_seed,
        search_workers=settings.search_workers,
        time_limit_seconds=settings.time_limit_seconds,
        operation_count=validated.operation_count,
        candidate_count=validated.candidate_count,
        objective_upper_bound=artifacts.objective_upper_bound,
    )


def _extract_assignments(
    solver: cp_model.CpSolver,
    artifacts: ModelArtifacts,
) -> tuple[ScheduledAssignment, ...]:
    assignments = list(artifacts.fixed_assignments.values())
    for operation_id, variables in sorted(artifacts.operation_variables.items()):
        selected_index = next(
            index
            for index, presence in enumerate(variables.presence)
            if solver.value(presence) == 1
        )
        candidate = variables.candidates[selected_index]
        assignments.append(
            ScheduledAssignment(
                operation_id=operation_id,
                machine_id=candidate.machine_id,
                worker_id=candidate.worker_id,
                start=solver.value(variables.start),
                end=solver.value(variables.end),
                setup_minutes=candidate.setup,
                processing_minutes=candidate.processing,
            )
        )
    return tuple(sorted(assignments, key=lambda item: (item.start, item.end, item.operation_id)))


def _extract_objective_components(
    solver: cp_model.CpSolver,
    artifacts: ModelArtifacts,
) -> dict[str, int]:
    return {
        component: (expression if isinstance(expression, int) else solver.value(expression))
        for component, expression in artifacts.objective_components.items()
    }


def _no_solution_result(
    validated: ValidatedProblem,
    status: ScheduleStatus,
    metadata: SolverMetadata,
) -> ScheduleResult:
    operation_ids = tuple(
        sorted(operation.id for order in validated.problem.orders for operation in order.operations)
    )
    return ScheduleResult(
        status=status,
        algorithm=ScheduleAlgorithm.CP_SAT,
        assignments=(),
        unscheduled_operation_ids=operation_ids,
        metrics=calculate_schedule_metrics(validated.problem, ()),
        diagnostics=(
            ScheduleDiagnostic(
                code=status.value,
                message="CP-SAT did not return an accepted feasible schedule.",
                details={"rawStatus": metadata.raw_status},
            ),
        ),
        solver=metadata,
    )


def optimize_schedule(
    problem: SchedulingProblem,
    *,
    allow_recovery: bool = False,
    affected_operation_ids: frozenset[str] = frozenset(),
) -> ScheduleResult:
    from ortools.sat.python import cp_model

    if problem.algorithm not in {
        ScheduleAlgorithm.CP_SAT,
        ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED,
    }:
        raise UnsupportedOptimizationAlgorithm(
            "The CP-SAT optimizer requires the CP_SAT or HUMAN_CENTRIC_OPTIMIZED algorithm."
        )
    if problem.disruptions:
        raise UnsupportedOptimizationDisruption(
            "Disruption-bearing problems require the rescheduling workflow."
        )
    if (
        not allow_recovery
        and problem.previous_schedule is not None
        and any(
            not assignment.frozen
            and assignment.execution_status != OperationExecutionStatus.COMPLETED
            for assignment in problem.previous_schedule.assignments
        )
    ):
        raise UnsupportedOptimizationDisruption(
            "Mutable prior assignments require the rescheduling workflow."
        )
    validated = validate_problem(problem)
    artifacts = build_model(validated, affected_operation_ids)
    solver = cp_model.CpSolver()
    settings = problem.solver
    solver.parameters.max_time_in_seconds = settings.time_limit_seconds
    solver.parameters.num_search_workers = settings.search_workers
    solver.parameters.random_seed = settings.random_seed
    solver.parameters.log_search_progress = settings.log_search_progress
    solver.parameters.stop_after_first_solution = settings.stop_after_first_feasible
    try:
        raw_status_code = solver.solve(artifacts.model)
    except (RuntimeError, ValueError) as exc:
        raise OptimizationRuntimeError("CP-SAT execution failed.") from exc

    status = map_cp_sat_status(raw_status_code)
    raw_status = solver.status_name(raw_status_code)
    metadata = _solver_metadata(solver, raw_status, status, validated, artifacts)
    if status not in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}:
        return _no_solution_result(validated, status, metadata)

    assignments = _extract_assignments(solver, artifacts)
    metrics = calculate_schedule_metrics(problem, assignments)
    raw_components = _extract_objective_components(solver, artifacts)
    objective_provenance = build_objective_provenance(
        artifacts.objective_plan,
        raw_components,
    )
    diagnostics = tuple(
        ScheduleDiagnostic(
            code=warning.code.value,
            message=warning.message,
            details={
                key: value
                for key, value in warning.details.items()
                if isinstance(value, (str, int, float, bool, list))
            },
        )
        for warning in validated.warnings
    )
    if artifacts.objective_plan.precision < DEFAULT_PRECISION:
        diagnostics += (
            ScheduleDiagnostic(
                code="OBJECTIVE_PRECISION_REDUCED",
                message="Objective precision was reduced to stay within CP-SAT integer limits.",
                details={"precision": artifacts.objective_plan.precision},
            ),
        )
    diagnostics += overtime_measure_diagnostics(metrics)
    result = ScheduleResult(
        status=status,
        algorithm=ScheduleAlgorithm.CP_SAT,
        assignments=assignments,
        metrics=metrics,
        diagnostics=diagnostics,
        solver=metadata,
        objective_provenance=objective_provenance,
    )
    issues = validate_schedule_result(problem, result)
    if issues:
        raise OptimizationResultValidationError(issues)
    return result
