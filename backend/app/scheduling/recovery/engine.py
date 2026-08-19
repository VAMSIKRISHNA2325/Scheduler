"""Pure recovery orchestration over immutable source scheduling snapshots."""

from __future__ import annotations

from app.domain.enums import (
    AvailabilityKind,
    OperationExecutionStatus,
    RepairMode,
    ScheduleAlgorithm,
    ScheduleStatus,
)
from app.domain.models import (
    AvailabilityInterval,
    RescheduleComparison,
    RescheduleResult,
    ReschedulingRequest,
    ScheduledAssignment,
    ScheduleDiagnostic,
    ScheduleResult,
    SchedulingProblem,
)
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.optimization.solver import optimize_schedule
from app.scheduling.recovery.classification import RecoveryAnalysis, classify_recovery
from app.scheduling.recovery.explanations import explain_changes
from app.scheduling.recovery.stability import calculate_schedule_changes
from app.scheduling.recovery.transform import transform_for_recovery
from app.scheduling.validation import ProblemValidationError, validate_problem

SOLVED_STATUSES = {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}


class RecoveryResultValidationError(RuntimeError):
    pass


def _completed_assignments(request: ReschedulingRequest) -> tuple[ScheduledAssignment, ...]:
    previous = request.problem.previous_schedule
    assert previous is not None
    return tuple(
        ScheduledAssignment(
            operation_id=item.operation_id,
            machine_id=item.machine_id,
            worker_id=item.worker_id,
            start=item.start,
            end=item.end,
            setup_minutes=item.setup_minutes,
            processing_minutes=item.processing_minutes,
        )
        for item in previous.assignments
        if item.execution_status == OperationExecutionStatus.COMPLETED
    )


def _infeasibility_code(mode: RepairMode) -> str:
    return {
        RepairMode.LOCAL_REPAIR: "LOCAL_REPAIR_INFEASIBLE",
        RepairMode.FREEZE_WINDOW: "FREEZE_WINDOW_REPAIR_INFEASIBLE",
        RepairMode.FULL_FUTURE: "FULL_FUTURE_RESCHEDULE_INFEASIBLE",
    }[mode]


def _validation_failure_result(
    request: ReschedulingRequest,
    analysis: RecoveryAnalysis,
    exc: ProblemValidationError,
) -> RescheduleResult:
    operation_ids = tuple(
        sorted(operation.id for order in request.problem.orders for operation in order.operations)
    )
    first = exc.issues[0]
    code = _infeasibility_code(request.recovery.repair_mode)
    completed = _completed_assignments(request)
    completed_ids = {item.operation_id for item in completed}
    schedule = ScheduleResult(
        status=ScheduleStatus.INFEASIBLE,
        algorithm=ScheduleAlgorithm.CP_SAT,
        assignments=completed,
        unscheduled_operation_ids=tuple(
            item for item in operation_ids if item not in completed_ids
        ),
        metrics=calculate_schedule_metrics(request.problem, completed),
        diagnostics=(
            ScheduleDiagnostic(
                code=code,
                message="The requested repair scope is infeasible and was not expanded.",
                details={"precheckCode": first.code.value},
            ),
        ),
    )
    return RescheduleResult(
        repair_mode=request.recovery.repair_mode,
        preview=analysis.preview,
        schedule=schedule,
    )


def _append_scope_diagnostic(
    result: ScheduleResult,
    mode: RepairMode,
    request: ReschedulingRequest,
) -> ScheduleResult:
    if result.status in SOLVED_STATUSES:
        return result
    completed = _completed_assignments(request)
    completed_ids = {item.operation_id for item in completed}
    return result.model_copy(
        update={
            "assignments": completed,
            "unscheduled_operation_ids": tuple(
                item for item in result.unscheduled_operation_ids if item not in completed_ids
            ),
            "metrics": calculate_schedule_metrics(request.problem, completed),
            "diagnostics": (
                *result.diagnostics,
                ScheduleDiagnostic(
                    code=_infeasibility_code(mode),
                    message="The requested repair scope was not silently expanded.",
                ),
            ),
        }
    )


def _probe_relaxation(
    code: str,
    message: str,
    problem: SchedulingProblem,
    affected_operation_ids: frozenset[str],
) -> ScheduleDiagnostic:
    try:
        candidate = optimize_schedule(
            problem,
            allow_recovery=True,
            affected_operation_ids=affected_operation_ids,
        )
        status = candidate.status
    except ProblemValidationError:
        status = ScheduleStatus.INFEASIBLE
    return ScheduleDiagnostic(
        code=code,
        message=message,
        details={
            "restoresFeasibility": status in SOLVED_STATUSES,
            "probeStatus": status.value,
            "probeTimeLimitSeconds": 3,
        },
    )


def _diagnose_relaxations(
    request: ReschedulingRequest,
    analysis: RecoveryAnalysis,
    transformed_problem: SchedulingProblem,
) -> tuple[ScheduleDiagnostic, ...]:
    affected = frozenset(analysis.preview.affected_operation_ids)
    probe_solver = transformed_problem.solver.model_copy(
        update={"time_limit_seconds": min(3, transformed_problem.solver.time_limit_seconds)}
    )
    overtime_problem = transformed_problem.model_copy(
        update={
            "solver": probe_solver,
            "workers": tuple(
                worker.model_copy(
                    update={"max_overtime_minutes": transformed_problem.metadata.horizon_minutes}
                )
                for worker in transformed_problem.workers
            ),
        }
    )
    diagnostics = [
        _probe_relaxation(
            "DIAGNOSTIC_ALLOW_EXTRA_OVERTIME",
            "Probe only: allow additional load capacity without accepting a repair.",
            overtime_problem,
            affected,
        )
    ]

    old_horizon = transformed_problem.metadata.horizon_minutes
    new_horizon = min(10_080, old_horizon + min(old_horizon, 1_440))
    if new_horizon == old_horizon:
        diagnostics.append(
            ScheduleDiagnostic(
                code="DIAGNOSTIC_EXTEND_HORIZON",
                message="Probe unavailable: the interactive horizon is already at its limit.",
                details={
                    "restoresFeasibility": False,
                    "probeStatus": "LIMIT_REACHED",
                    "probeTimeLimitSeconds": 3,
                },
            )
        )
    else:
        extension = AvailabilityInterval(
            start=old_horizon,
            end=new_horizon,
            kind=AvailabilityKind.REGULAR,
        )
        extended_problem = transformed_problem.model_copy(
            update={
                "metadata": transformed_problem.metadata.model_copy(
                    update={"horizon_minutes": new_horizon}
                ),
                "solver": probe_solver,
                "machines": tuple(
                    machine.model_copy(update={"availability": (*machine.availability, extension)})
                    for machine in transformed_problem.machines
                ),
                "workers": tuple(
                    worker.model_copy(
                        update={
                            "availability": (*worker.availability, extension),
                            "regular_capacity_minutes": (
                                worker.regular_capacity_minutes + new_horizon - old_horizon
                            ),
                        }
                    )
                    for worker in transformed_problem.workers
                ),
            }
        )
        diagnostics.append(
            _probe_relaxation(
                "DIAGNOSTIC_EXTEND_HORIZON",
                "Probe only: extend horizon/calendars without accepting a repair.",
                extended_problem,
                affected,
            )
        )

    previous = transformed_problem.previous_schedule
    assert previous is not None
    unfrozen_problem = transformed_problem.model_copy(
        update={
            "solver": probe_solver,
            "previous_schedule": previous.model_copy(
                update={
                    "assignments": tuple(
                        item.model_copy(
                            update={
                                "frozen": (
                                    item.execution_status != OperationExecutionStatus.PENDING
                                )
                            }
                        )
                        for item in previous.assignments
                    )
                }
            ),
        }
    )
    diagnostics.append(
        _probe_relaxation(
            "DIAGNOSTIC_UNFREEZE_PENDING",
            "Probe only: unfreeze pending operations without accepting a repair.",
            unfrozen_problem,
            affected,
        )
    )

    full_request = request.model_copy(
        update={
            "problem": request.problem.model_copy(update={"diagnostic_relaxation": False}),
            "recovery": request.recovery.model_copy(update={"repair_mode": RepairMode.FULL_FUTURE}),
        }
    )
    full_analysis = classify_recovery(full_request)
    full_problem = transform_for_recovery(full_request, full_analysis).problem.model_copy(
        update={"solver": probe_solver}
    )
    diagnostics.append(
        _probe_relaxation(
            "DIAGNOSTIC_FULL_FUTURE",
            "Probe only: allow all future pending operations to move without accepting a repair.",
            full_problem,
            frozenset(full_analysis.preview.affected_operation_ids),
        )
    )
    return tuple(diagnostics)


def reschedule(request: ReschedulingRequest) -> RescheduleResult:
    validate_problem(request.problem)
    analysis = classify_recovery(request)
    transformation = transform_for_recovery(request, analysis)
    try:
        schedule = optimize_schedule(
            transformation.problem,
            allow_recovery=True,
            affected_operation_ids=frozenset(analysis.preview.affected_operation_ids),
        )
    except ProblemValidationError as exc:
        result = _validation_failure_result(request, analysis, exc)
        if request.problem.diagnostic_relaxation:
            result = result.model_copy(
                update={
                    "relaxation_diagnostics": _diagnose_relaxations(
                        request,
                        analysis,
                        transformation.problem,
                    )
                }
            )
        return result
    schedule = _append_scope_diagnostic(schedule, request.recovery.repair_mode, request)
    if schedule.status not in SOLVED_STATUSES:
        relaxation_diagnostics = (
            _diagnose_relaxations(request, analysis, transformation.problem)
            if request.problem.diagnostic_relaxation
            else ()
        )
        return RescheduleResult(
            repair_mode=request.recovery.repair_mode,
            preview=analysis.preview,
            schedule=schedule,
            execution_history=transformation.execution_history,
            relaxation_diagnostics=relaxation_diagnostics,
        )

    changes, stability = calculate_schedule_changes(
        request.problem,
        schedule.assignments,
        frozenset(analysis.preview.affected_operation_ids),
    )
    changes = explain_changes(
        changes,
        analysis,
        request.recovery.repair_mode,
        request.problem,
    )
    if schedule.objective_provenance is None or (
        schedule.objective_provenance.raw_components["scheduleInstability"]
        != stability.stability_penalty
    ):
        raise RecoveryResultValidationError(
            "Recovery stability metrics do not match the solved objective component."
        )
    return RescheduleResult(
        repair_mode=request.recovery.repair_mode,
        preview=analysis.preview,
        schedule=schedule,
        changes=changes,
        stability=stability,
        execution_history=transformation.execution_history,
    )


def _comparable_objective(
    result: RescheduleResult,
    coefficients: dict[str, int],
) -> int | None:
    provenance = result.schedule.objective_provenance
    if provenance is None:
        return None
    return sum(
        coefficients[component] * raw for component, raw in provenance.raw_components.items()
    )


def compare_repair_strategies(request: ReschedulingRequest) -> RescheduleComparison:
    """Run local and full strategies independently from the exact same request snapshot."""

    local_request = request.model_copy(
        update={
            "recovery": request.recovery.model_copy(update={"repair_mode": RepairMode.LOCAL_REPAIR})
        }
    )
    full_request = request.model_copy(
        update={
            "recovery": request.recovery.model_copy(update={"repair_mode": RepairMode.FULL_FUTURE})
        }
    )
    local = reschedule(local_request)
    full = reschedule(full_request)
    full_provenance = full.schedule.objective_provenance
    local_provenance = local.schedule.objective_provenance
    comparison_coefficients = (
        full_provenance.coefficients
        if full_provenance is not None
        else local_provenance.coefficients
        if local_provenance is not None
        else {}
    )
    local_value = _comparable_objective(local, comparison_coefficients)
    full_value = _comparable_objective(full, comparison_coefficients)
    tolerance = request.recovery.comparison_tolerance_bp
    if local_value is not None and full_value is None:
        recommended = RepairMode.LOCAL_REPAIR
        reason = "Local repair is feasible while full-future rescheduling is not."
    elif local_value is None and full_value is not None:
        recommended = RepairMode.FULL_FUTURE
        reason = "Local repair is infeasible; full-future rescheduling is feasible."
    elif (
        local_value is not None
        and full_value is not None
        and (local_value * 10_000 <= full_value * (10_000 + tolerance))
    ):
        recommended = RepairMode.LOCAL_REPAIR
        reason = (
            "Local repair is feasible and its objective under the shared comparison "
            f"coefficients is within the configured {tolerance}-basis-point tolerance of "
            "full-future rescheduling."
        )
    elif local_value is not None and full_value is not None:
        recommended = RepairMode.FULL_FUTURE
        reason = (
            "Both strategies are feasible, but local repair exceeds the configured weighted-"
            "objective tolerance."
        )
    else:
        recommended = RepairMode.FULL_FUTURE
        reason = "Neither strategy returned a feasible schedule; no feasible recommendation exists."
    return RescheduleComparison(
        local=local,
        full=full,
        recommended_mode=recommended,
        recommendation_reason=reason,
        tolerance_bp=tolerance,
        comparison_coefficients=comparison_coefficients,
        local_comparable_objective=local_value,
        full_comparable_objective=full_value,
    )
