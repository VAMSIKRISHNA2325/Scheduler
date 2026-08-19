"""Apply disruption overlays and repair freezing to an immutable problem copy."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import (
    DisruptionType,
    InterruptionPolicy,
    OperationExecutionStatus,
    ScheduleAlgorithm,
)
from app.domain.models import (
    MachineOption,
    PreviousAssignment,
    ReschedulingRequest,
    SchedulingProblem,
)
from app.scheduling.calendars import subtract_window
from app.scheduling.recovery.classification import (
    RecoveryAnalysis,
    RecoveryValidationError,
)


@dataclass(frozen=True, slots=True)
class RecoveryTransformation:
    problem: SchedulingProblem
    execution_history: tuple[PreviousAssignment, ...]


def _latest_recovery_and_policy(
    operation_id: str,
    operation_reference: str,
    analysis: RecoveryAnalysis,
) -> tuple[int, InterruptionPolicy] | None:
    disruptions = analysis.interruptions.get(operation_id, ())
    if not disruptions:
        return None
    policies = {item.interruption_policy for item in disruptions}
    if len(policies) != 1 or None in policies:
        raise RecoveryValidationError(
            "INTERRUPTION_POLICY_CONFLICT",
            f"Interrupted operation {operation_reference} has conflicting interruption policies.",
        )
    recovery_end = max(item.end_minute or item.start_minute for item in disruptions)
    policy = next(iter(policies))
    assert policy is not None
    return recovery_end, policy


def transform_for_recovery(
    request: ReschedulingRequest,
    analysis: RecoveryAnalysis,
) -> RecoveryTransformation:
    problem = request.problem
    current = problem.metadata.current_minute
    machines = {machine.id: machine for machine in problem.machines}
    workers = {worker.id: worker for worker in problem.workers}

    for disruption in problem.disruptions:
        if disruption.type in {
            DisruptionType.MACHINE_BREAKDOWN,
            DisruptionType.PLANNED_MAINTENANCE,
        }:
            assert disruption.machine_id is not None
            assert disruption.end_minute is not None
            machine = machines[disruption.machine_id]
            blocked_start = max(current, disruption.start_minute)
            if blocked_start < disruption.end_minute:
                machines[disruption.machine_id] = machine.model_copy(
                    update={
                        "availability": subtract_window(
                            machine.availability,
                            blocked_start,
                            disruption.end_minute,
                        )
                    }
                )
        elif disruption.type == DisruptionType.WORKER_ABSENCE:
            assert disruption.worker_id is not None
            assert disruption.end_minute is not None
            worker = workers[disruption.worker_id]
            blocked_start = max(current, disruption.start_minute)
            if blocked_start < disruption.end_minute:
                workers[disruption.worker_id] = worker.model_copy(
                    update={
                        "availability": subtract_window(
                            worker.availability,
                            blocked_start,
                            disruption.end_minute,
                        )
                    }
                )

    material_ready_updates = {
        disruption.order_id: disruption.new_material_ready_minute
        for disruption in problem.disruptions
        if disruption.type == DisruptionType.MATERIAL_DELAY
    }
    execution_history: list[PreviousAssignment] = []
    transformed_orders = []
    for order in problem.orders:
        material_ready = max(
            order.material_ready_minute,
            material_ready_updates.get(order.id) or order.material_ready_minute,
        )
        transformed_operations = []
        for operation in order.operations:
            operation_reference = f"{order.code}/{operation.code}"
            interruption = _latest_recovery_and_policy(operation.id, operation_reference, analysis)
            if interruption is None:
                transformed_operations.append(operation)
                continue
            recovery_end, policy = interruption
            source = analysis.source_assignments[operation.id]
            execution_history.append(source)
            material_ready = max(material_ready, recovery_end)
            if policy == InterruptionPolicy.RESUME_REMAINING_AFTER_RECOVERY:
                remaining = source.remaining_processing_minutes
                if remaining is None:
                    raise RecoveryValidationError(
                        "REMAINING_WORK_REQUIRED",
                        (
                            f"Interrupted operation {operation_reference} requires an explicit "
                            "positive "
                            "remainingProcessingMinutes value for resume policy."
                        ),
                    )
                transformed_operations.append(
                    operation.model_copy(
                        update={
                            "machine_options": (
                                MachineOption(
                                    machine_id=source.machine_id,
                                    setup_minutes=0,
                                    processing_minutes=remaining,
                                ),
                            )
                        }
                    )
                )
            elif policy == InterruptionPolicy.RESTART_FULL_OPERATION_AFTER_RECOVERY:
                transformed_operations.append(operation)
            else:
                raise RecoveryValidationError(
                    "INVALID_INTERRUPTION_POLICY",
                    f"Interrupted operation {operation_reference} has an unsupported policy.",
                )
        transformed_orders.append(
            order.model_copy(
                update={
                    "material_ready_minute": material_ready,
                    "operations": tuple(transformed_operations),
                }
            )
        )

    previous = problem.previous_schedule
    assert previous is not None
    frozen_ids = set(analysis.preview.frozen_operation_ids)
    transformed_previous = previous.model_copy(
        update={
            "assignments": tuple(
                assignment.model_copy(
                    update={
                        "frozen": assignment.operation_id in frozen_ids,
                        "execution_status": (
                            assignment.execution_status
                            if assignment.operation_id in frozen_ids
                            else OperationExecutionStatus.PENDING
                        ),
                    }
                )
                for assignment in previous.assignments
            )
        }
    )
    transformed = problem.model_copy(
        update={
            "algorithm": ScheduleAlgorithm.CP_SAT,
            "machines": tuple(machines[item.id] for item in problem.machines),
            "workers": tuple(workers[item.id] for item in problem.workers),
            "orders": tuple(transformed_orders),
            "previous_schedule": transformed_previous,
            "disruptions": (),
        }
    )
    return RecoveryTransformation(transformed, tuple(execution_history))
