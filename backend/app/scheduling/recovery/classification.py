"""Pure disruption validation and deterministic affected-set classification."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import (
    DisruptionType,
    ExplanationReasonCode,
    InterruptionPolicy,
    OperationExecutionStatus,
    OperationRecoveryState,
    RepairMode,
)
from app.domain.models import (
    AffectedSetPreview,
    Disruption,
    OperationClassification,
    PreviousAssignment,
    ReschedulingRequest,
)


class RecoveryValidationError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True, slots=True)
class RecoveryAnalysis:
    preview: AffectedSetPreview
    source_assignments: dict[str, PreviousAssignment]
    affected_reason_codes: dict[str, tuple[ExplanationReasonCode, ...]]
    interruptions: dict[str, tuple[Disruption, ...]]


def _overlaps(start: int, end: int, other_start: int, other_end: int) -> bool:
    return start < other_end and other_start < end


def _resource_reason(disruption: Disruption) -> ExplanationReasonCode:
    if disruption.type in {
        DisruptionType.MACHINE_BREAKDOWN,
        DisruptionType.PLANNED_MAINTENANCE,
    }:
        return ExplanationReasonCode.MACHINE_BREAKDOWN_AVOIDANCE
    return ExplanationReasonCode.WORKER_ABSENCE_AVOIDANCE


def _operation_references(request: ReschedulingRequest) -> dict[str, str]:
    return {
        operation.id: f"{order.code}/{operation.code}"
        for order in request.problem.orders
        for operation in order.operations
    }


def _disruption_reference(request: ReschedulingRequest, disruption: Disruption) -> str:
    """Return an operator-facing event label using business codes when resolvable."""

    kind = disruption.type.value.replace("_", " ").lower()
    if disruption.machine_id is not None:
        machines = {item.id: item.code for item in request.problem.machines}
        code = machines.get(disruption.machine_id)
        return f"{kind} for machine {code}" if code else kind
    if disruption.worker_id is not None:
        workers = {item.id: item.code for item in request.problem.workers}
        code = workers.get(disruption.worker_id)
        return f"{kind} for worker {code}" if code else kind
    if disruption.order_id is not None:
        orders = {item.id: item.code for item in request.problem.orders}
        code = orders.get(disruption.order_id)
        return f"{kind} for order {code}" if code else kind
    if disruption.operation_id is not None:
        operation_ref = _operation_references(request).get(disruption.operation_id)
        return f"{kind} for operation {operation_ref}" if operation_ref else kind
    return kind


def _validate_disruption_semantics(request: ReschedulingRequest) -> None:
    problem = request.problem
    orders = {order.id: order for order in problem.orders}
    operations = {
        operation.id: operation for order in problem.orders for operation in order.operations
    }
    previous = problem.previous_schedule
    assert previous is not None
    source_ids = {assignment.operation_id for assignment in previous.assignments}
    horizon = problem.metadata.horizon_minutes
    for disruption in problem.disruptions:
        if disruption.start_minute > horizon or (
            disruption.end_minute is not None and disruption.end_minute > horizon
        ):
            raise RecoveryValidationError(
                "DISRUPTION_OUTSIDE_HORIZON",
                f"The {_disruption_reference(request, disruption)} must remain inside the "
                "planning horizon.",
            )
        if disruption.type == DisruptionType.MATERIAL_DELAY:
            assert disruption.order_id is not None
            assert disruption.new_material_ready_minute is not None
            order = orders[disruption.order_id]
            if disruption.new_material_ready_minute < order.material_ready_minute:
                raise RecoveryValidationError(
                    "MATERIAL_DELAY_MOVES_EARLIER",
                    "A material delay cannot move readiness earlier than the source snapshot.",
                )
        elif disruption.type == DisruptionType.URGENT_ORDER:
            assert disruption.order_id is not None
            order = orders[disruption.order_id]
            if order.release_minute < disruption.start_minute:
                raise RecoveryValidationError(
                    "URGENT_ORDER_RELEASE_MISMATCH",
                    "Urgent-order release must be at or after its disruption start.",
                )
            if any(operation.id in source_ids for operation in order.operations):
                raise RecoveryValidationError(
                    "URGENT_ORDER_ALREADY_IN_SOURCE",
                    "An urgent order must add operations absent from the source schedule.",
                )
        elif disruption.type == DisruptionType.REWORK:
            assert disruption.operation_id is not None
            if disruption.operation_id in source_ids:
                raise RecoveryValidationError(
                    "REWORK_ALREADY_IN_SOURCE",
                    "A rework operation must be a new operation absent from the source schedule.",
                )
            if disruption.operation_id not in operations:
                raise RecoveryValidationError(
                    "UNKNOWN_REWORK_OPERATION",
                    "The rework operation is not present in the recovery snapshot.",
                )


def _validate_execution_states(request: ReschedulingRequest) -> None:
    previous = request.problem.previous_schedule
    assert previous is not None
    current = request.problem.metadata.current_minute
    operation_references = _operation_references(request)
    for assignment in previous.assignments:
        if assignment.execution_status == OperationExecutionStatus.IN_PROGRESS and not (
            assignment.start <= current < assignment.end
        ):
            raise RecoveryValidationError(
                "IN_PROGRESS_TIME_CONFLICT",
                "In-progress operation "
                f"{operation_references.get(assignment.operation_id, 'unknown')} must contain "
                "currentMinute.",
            )
        if (
            assignment.execution_status == OperationExecutionStatus.COMPLETED
            and assignment.end > current
        ):
            raise RecoveryValidationError(
                "COMPLETED_TIME_CONFLICT",
                "Completed operation "
                f"{operation_references.get(assignment.operation_id, 'unknown')} cannot end "
                "after currentMinute.",
            )


def classify_recovery(request: ReschedulingRequest) -> RecoveryAnalysis:
    """Validate recovery-only semantics and identify exactly frozen/movable operations."""

    _validate_disruption_semantics(request)
    _validate_execution_states(request)
    problem = request.problem
    previous = problem.previous_schedule
    assert previous is not None
    source = {assignment.operation_id: assignment for assignment in previous.assignments}
    operation_to_order = {
        operation.id: order for order in problem.orders for operation in order.operations
    }
    orders_by_id = {order.id: order for order in problem.orders}
    direct: set[str] = set()
    resource_buffer_affected: set[str] = set()
    reasons: dict[str, set[ExplanationReasonCode]] = {
        operation_id: set() for operation_id in operation_to_order
    }
    interruptions: dict[str, list[Disruption]] = {}
    buffer_minutes = request.recovery.affected_resource_buffer_minutes
    operation_references = _operation_references(request)

    for disruption in problem.disruptions:
        if disruption.type in {
            DisruptionType.MACHINE_BREAKDOWN,
            DisruptionType.PLANNED_MAINTENANCE,
            DisruptionType.WORKER_ABSENCE,
        }:
            assert disruption.end_minute is not None
            expanded_start = max(0, disruption.start_minute - buffer_minutes)
            expanded_end = min(
                problem.metadata.horizon_minutes,
                disruption.end_minute + buffer_minutes,
            )
            for assignment in previous.assignments:
                same_resource = (
                    assignment.machine_id == disruption.machine_id
                    if disruption.type
                    in {
                        DisruptionType.MACHINE_BREAKDOWN,
                        DisruptionType.PLANNED_MAINTENANCE,
                    }
                    else assignment.worker_id == disruption.worker_id
                )
                buffered_overlap = _overlaps(
                    assignment.start,
                    assignment.end,
                    expanded_start,
                    expanded_end,
                )
                if not same_resource or not buffered_overlap:
                    continue
                actual_overlap = _overlaps(
                    assignment.start,
                    assignment.end,
                    disruption.start_minute,
                    disruption.end_minute,
                )
                if actual_overlap:
                    direct.add(assignment.operation_id)
                else:
                    resource_buffer_affected.add(assignment.operation_id)
                reasons[assignment.operation_id].add(_resource_reason(disruption))
                if (
                    assignment.execution_status == OperationExecutionStatus.IN_PROGRESS
                    and actual_overlap
                ):
                    if disruption.interruption_policy in {None, InterruptionPolicy.UNAFFECTED}:
                        raise RecoveryValidationError(
                            "INTERRUPTION_POLICY_REQUIRED",
                            (
                                f"The {_disruption_reference(request, disruption)} intersects "
                                "in-progress operation "
                                f"{operation_references.get(assignment.operation_id, 'unknown')}; "
                                "select resume or restart explicitly."
                            ),
                        )
                    interruptions.setdefault(assignment.operation_id, []).append(disruption)
        elif disruption.type == DisruptionType.MATERIAL_DELAY:
            assert disruption.order_id is not None
            for item in orders_by_id[disruption.order_id].operations:
                direct.add(item.id)
                reasons[item.id].add(ExplanationReasonCode.MATERIAL_NOT_READY)
        elif disruption.type == DisruptionType.URGENT_ORDER:
            assert disruption.order_id is not None
            for item in orders_by_id[disruption.order_id].operations:
                direct.add(item.id)
                reasons[item.id].add(ExplanationReasonCode.URGENT_ORDER_INSERTED)
        elif disruption.type == DisruptionType.REWORK:
            assert disruption.operation_id is not None
            direct.add(disruption.operation_id)
            reasons[disruption.operation_id].add(ExplanationReasonCode.REWORK_INSERTED)

    affected = set(direct) | resource_buffer_affected
    for order in problem.orders:
        ordered = sorted(order.operations, key=lambda item: item.sequence_no)
        directly_affected_sequences = [
            operation.sequence_no for operation in ordered if operation.id in direct
        ]
        if not directly_affected_sequences:
            continue
        first_sequence = min(directly_affected_sequences)
        for operation in ordered:
            if operation.sequence_no > first_sequence:
                affected.add(operation.id)
                if operation.id not in direct:
                    reasons[operation.id].add(ExplanationReasonCode.DOWNSTREAM_PRECEDENCE_SHIFT)

    for operation_id in operation_to_order:
        if operation_id not in source:
            affected.add(operation_id)

    frozen: set[str] = set()
    movable: set[str] = set()
    classifications: list[OperationClassification] = []
    cutoff = problem.metadata.current_minute + request.recovery.freeze_window_minutes
    for operation_id in sorted(operation_to_order):
        source_assignment = source.get(operation_id)
        if (
            source_assignment is not None
            and source_assignment.execution_status == OperationExecutionStatus.COMPLETED
        ):
            state = OperationRecoveryState.COMPLETED
            frozen.add(operation_id)
        elif (
            source_assignment is not None
            and source_assignment.execution_status == OperationExecutionStatus.IN_PROGRESS
        ):
            state = OperationRecoveryState.IN_PROGRESS
            if operation_id in interruptions:
                movable.add(operation_id)
            else:
                frozen.add(operation_id)
        elif operation_id in affected:
            state = OperationRecoveryState.AFFECTED_PENDING
        else:
            state = OperationRecoveryState.UNAFFECTED_PENDING

        if state in {
            OperationRecoveryState.AFFECTED_PENDING,
            OperationRecoveryState.UNAFFECTED_PENDING,
        }:
            if request.recovery.repair_mode == RepairMode.LOCAL_REPAIR:
                (movable if operation_id in affected else frozen).add(operation_id)
            elif request.recovery.repair_mode == RepairMode.FREEZE_WINDOW:
                if source_assignment is not None and source_assignment.start < cutoff:
                    frozen.add(operation_id)
                else:
                    movable.add(operation_id)
            else:
                movable.add(operation_id)

        classifications.append(
            OperationClassification(
                operation_id=operation_id,
                state=state,
                directly_affected=operation_id in direct,
                affected_reason_codes=tuple(sorted(reasons[operation_id], key=str)),
            )
        )

    preview = AffectedSetPreview(
        classifications=tuple(classifications),
        directly_affected_operation_ids=tuple(sorted(direct)),
        affected_operation_ids=tuple(sorted(affected)),
        frozen_operation_ids=tuple(sorted(frozen)),
        movable_operation_ids=tuple(sorted(movable)),
    )
    return RecoveryAnalysis(
        preview=preview,
        source_assignments=source,
        affected_reason_codes={
            operation_id: tuple(sorted(items, key=str)) for operation_id, items in reasons.items()
        },
        interruptions={key: tuple(value) for key, value in interruptions.items()},
    )
