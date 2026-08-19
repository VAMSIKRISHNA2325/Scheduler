"""Pure source-versus-repair change and stability arithmetic."""

from __future__ import annotations

from app.domain.models import (
    AssignmentChange,
    ScheduledAssignment,
    SchedulingProblem,
    StabilityMetrics,
)
from app.scheduling.metrics import calculate_schedule_metrics


def calculate_schedule_changes(
    problem: SchedulingProblem,
    assignments: tuple[ScheduledAssignment, ...],
    affected_operation_ids: frozenset[str],
) -> tuple[tuple[AssignmentChange, ...], StabilityMetrics]:
    previous = problem.previous_schedule
    assert previous is not None
    before_by_id = {item.operation_id: item for item in previous.assignments}
    after_by_id = {item.operation_id: item for item in assignments}
    changes: list[AssignmentChange] = []
    machine_changes = 0
    worker_changes = 0
    total_start_shift = 0
    unaffected_changes = 0
    stability_penalty = 0
    penalties = problem.objective.stability_penalties

    for operation_id in sorted(set(before_by_id) | set(after_by_id)):
        before = before_by_id.get(operation_id)
        after = after_by_id.get(operation_id)
        machine_changed = (
            before is not None and after is not None and before.machine_id != after.machine_id
        )
        worker_changed = (
            before is not None and after is not None and before.worker_id != after.worker_id
        )
        start_shift = (
            abs(before.start - after.start) if before is not None and after is not None else 0
        )
        changed = (
            before is None
            or after is None
            or any(
                (
                    machine_changed,
                    worker_changed,
                    start_shift > 0,
                    before.end != after.end if before is not None and after is not None else False,
                    (
                        before.processing_minutes != after.processing_minutes
                        if before is not None and after is not None
                        else False
                    ),
                )
            )
        )
        machine_changes += int(machine_changed)
        worker_changes += int(worker_changed)
        total_start_shift += start_shift
        if changed and operation_id not in affected_operation_ids:
            unaffected_changes += 1
        if before is not None:
            stability_penalty += int(machine_changed) * penalties.machine_change
            stability_penalty += int(worker_changed) * penalties.worker_change
            stability_penalty += start_shift * penalties.start_shift_per_minute
            if changed and operation_id not in affected_operation_ids:
                stability_penalty += penalties.unaffected_operation_change
        changes.append(
            AssignmentChange(
                operation_id=operation_id,
                before=before,
                after=after,
                changed=changed,
                machine_changed=machine_changed,
                worker_changed=worker_changed,
                start_shift_minutes=start_shift,
            )
        )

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
    source_metrics = calculate_schedule_metrics(problem, source_assignments)
    repaired_metrics = calculate_schedule_metrics(problem, assignments)
    future_makespan = max(
        0,
        max((item.end for item in assignments), default=problem.metadata.current_minute)
        - problem.metadata.current_minute,
    )
    return (
        tuple(changes),
        StabilityMetrics(
            changed_operation_count=sum(item.changed for item in changes),
            machine_change_count=machine_changes,
            worker_change_count=worker_changes,
            total_start_shift_minutes=total_start_shift,
            unaffected_change_count=unaffected_changes,
            stability_penalty=stability_penalty,
            future_makespan_minutes=future_makespan,
            makespan_change_minutes=(
                repaired_metrics.makespan_minutes - source_metrics.makespan_minutes
            ),
            tardiness_change_minutes=(
                repaired_metrics.total_tardiness_minutes - source_metrics.total_tardiness_minutes
            ),
            exact_overtime_change_minutes=(
                repaired_metrics.total_exact_overtime_minutes
                - source_metrics.total_exact_overtime_minutes
            ),
        ),
    )
