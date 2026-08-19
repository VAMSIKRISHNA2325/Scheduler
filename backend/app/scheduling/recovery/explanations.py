"""Deterministic, fact-only explanations for source-to-repair differences."""

from __future__ import annotations

from app.domain.enums import AvailabilityKind, ExplanationReasonCode, RepairMode
from app.domain.models import (
    AssignmentChange,
    PreviousAssignment,
    ScheduledAssignment,
    SchedulingProblem,
)
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.recovery.classification import RecoveryAnalysis


def explain_changes(
    changes: tuple[AssignmentChange, ...],
    analysis: RecoveryAnalysis,
    repair_mode: RepairMode,
    problem: SchedulingProblem,
) -> tuple[AssignmentChange, ...]:
    previous = problem.previous_schedule
    assert previous is not None
    source_assignments = tuple(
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
    )
    repaired_assignments = tuple(item.after for item in changes if item.after is not None)
    source_metrics = calculate_schedule_metrics(problem, source_assignments)
    repaired_metrics = calculate_schedule_metrics(problem, repaired_assignments)
    operation_to_order = {
        operation.id: order for order in problem.orders for operation in order.operations
    }
    operations = {
        operation.id: operation for order in problem.orders for operation in order.operations
    }
    workers = {worker.id: worker for worker in problem.workers}

    def exact_overtime(assignment: PreviousAssignment | ScheduledAssignment) -> int:
        return sum(
            max(
                0,
                min(assignment.end, interval.end) - max(assignment.start, interval.start),
            )
            for interval in workers[assignment.worker_id].availability
            if interval.kind == AvailabilityKind.OVERTIME
        )

    explained: list[AssignmentChange] = []
    for change in changes:
        if not change.changed:
            explained.append(
                change.model_copy(
                    update={
                        "reason_codes": (ExplanationReasonCode.STABILITY_PRESERVED,),
                        "explanation": (
                            f"{change.operation_id}: machine, worker, start and end are unchanged "
                            "from the immutable source schedule."
                        ),
                    }
                )
            )
            continue
        reasons = set(analysis.affected_reason_codes.get(change.operation_id, ()))
        facts: list[str] = []
        if change.before is None:
            facts.append("the operation is new relative to the immutable source schedule")
        elif change.after is None:
            facts.append("the operation has no assignment in the returned repair")
        else:
            if change.machine_changed:
                reasons.add(ExplanationReasonCode.ALTERNATIVE_MACHINE_SELECTED)
                facts.append(
                    f"machine changed from {change.before.machine_id} to {change.after.machine_id}"
                )
            if change.worker_changed:
                reasons.add(ExplanationReasonCode.QUALIFIED_WORKER_SELECTED)
                facts.append(
                    f"worker changed from {change.before.worker_id} to {change.after.worker_id}"
                )
            if change.start_shift_minutes:
                facts.append(
                    f"start moved from minute {change.before.start} to {change.after.start}"
                )
            if change.before.end != change.after.end:
                facts.append(f"end moved from minute {change.before.end} to {change.after.end}")
            if exact_overtime(change.after) < exact_overtime(change.before):
                reasons.add(ExplanationReasonCode.OVERTIME_REDUCTION)
                facts.append("this operation overlaps fewer OVERTIME calendar minutes")
            operation = operations[change.operation_id]
            before_exposure = (change.before.end - change.before.start) * operation.risk_score
            after_exposure = (change.after.end - change.after.start) * operation.risk_score
            if after_exposure < before_exposure:
                reasons.add(ExplanationReasonCode.RISK_EXPOSURE_REDUCTION)
                facts.append("this operation has a lower duration-risk exposure contribution")
            order = operation_to_order[change.operation_id]
            if (
                source_metrics.order_tardiness_minutes.get(order.id, 0) > 0
                and repaired_metrics.order_tardiness_minutes.get(order.id, 0) == 0
            ):
                reasons.add(ExplanationReasonCode.DUE_DATE_PROTECTION)
                facts.append("the repaired order is on time while the source order was tardy")
            if (
                change.worker_changed
                and repaired_metrics.workload_range_bp < source_metrics.workload_range_bp
            ):
                reasons.add(ExplanationReasonCode.WORKLOAD_BALANCE)
                facts.append("the returned schedule has a lower worker-utilization range")
        if not reasons:
            reasons.add(
                ExplanationReasonCode.FREEZE_WINDOW
                if repair_mode == RepairMode.FREEZE_WINDOW
                else ExplanationReasonCode.FULL_RESCHEDULE_TRADEOFF
            )
        reason_text = ", ".join(item.value for item in sorted(reasons, key=str))
        fact_text = "; ".join(facts) or "the returned assignment differs from the source"
        explained.append(
            change.model_copy(
                update={
                    "reason_codes": tuple(sorted(reasons, key=str)),
                    "explanation": (
                        f"{change.operation_id}: {fact_text}. Recorded reason codes: {reason_text}."
                    ),
                }
            )
        )
    return tuple(explained)
