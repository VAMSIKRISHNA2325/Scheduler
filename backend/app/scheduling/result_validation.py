"""Independent feasibility checks applied before a schedule result is accepted."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import pairwise

from app.domain.enums import OperationExecutionStatus
from app.domain.models import ScheduledAssignment, ScheduleResult, SchedulingProblem
from app.scheduling.calendars import MinuteInterval, union_availability
from app.scheduling.candidates import worker_is_qualified
from app.scheduling.metrics import calculate_schedule_metrics


@dataclass(frozen=True, slots=True)
class ResultIssue:
    code: str
    message: str
    operation_id: str | None = None


@dataclass(frozen=True, slots=True)
class _Names:
    """Business-facing labels for messages; `ResultIssue.operation_id` stays a raw id
    for machine consumers regardless of what a message here resolves to."""

    machines: Mapping[str, str]
    operations: Mapping[str, str]
    workers: Mapping[str, str]

    def machine(self, identifier: str) -> str:
        return self.machines.get(identifier, f"id {identifier}")

    def operation(self, identifier: str) -> str:
        return self.operations.get(identifier, f"id {identifier}")

    def worker(self, identifier: str) -> str:
        return self.workers.get(identifier, f"id {identifier}")


def _names(problem: SchedulingProblem) -> _Names:
    return _Names(
        machines={machine.id: machine.code for machine in problem.machines},
        operations={
            operation.id: f"{order.code}/{operation.code}"
            for order in problem.orders
            for operation in order.operations
        },
        workers={worker.id: worker.code for worker in problem.workers},
    )


def _contains_assignment(
    availability: tuple[MinuteInterval, ...], assignment: ScheduledAssignment
) -> bool:
    return any(
        interval.start <= assignment.start and assignment.end <= interval.end
        for interval in availability
    )


def _overlap_issues(
    assignments: tuple[ScheduledAssignment, ...],
    resource_field: str,
    names: _Names,
) -> list[ResultIssue]:
    grouped: dict[str, list[ScheduledAssignment]] = defaultdict(list)
    for assignment in assignments:
        resource_id = assignment.machine_id if resource_field == "machine" else assignment.worker_id
        grouped[resource_id].append(assignment)
    resolve_resource = names.machine if resource_field == "machine" else names.worker
    issues: list[ResultIssue] = []
    for resource_id, items in sorted(grouped.items()):
        ordered = sorted(items, key=lambda item: (item.start, item.end, item.operation_id))
        for previous, current in pairwise(ordered):
            if current.start < previous.end:
                issues.append(
                    ResultIssue(
                        code=f"{resource_field.upper()}_OVERLAP",
                        message=(
                            f"Operations {names.operation(previous.operation_id)} and "
                            f"{names.operation(current.operation_id)} overlap on "
                            f"{resource_field} {resolve_resource(resource_id)}."
                        ),
                        operation_id=current.operation_id,
                    )
                )
    return issues


def validate_schedule_result(
    problem: SchedulingProblem, result: ScheduleResult
) -> tuple[ResultIssue, ...]:
    """Check result feasibility without trusting solver construction.

    Critical metric recomputation is added by the metrics milestone; this M2
    validator establishes the independent structural and hard-constraint boundary.
    """

    issues: list[ResultIssue] = []
    operations = {
        operation.id: (order, operation)
        for order in problem.orders
        for operation in order.operations
    }
    names = _names(problem)
    counts = Counter(assignment.operation_id for assignment in result.assignments)
    for operation_id in sorted(operations):
        count = counts.get(operation_id, 0)
        if count != 1:
            issues.append(
                ResultIssue(
                    "OPERATION_CARDINALITY",
                    (
                        f"Operation {names.operation(operation_id)} appears {count} times; "
                        "expected exactly once."
                    ),
                    operation_id,
                )
            )
    for operation_id in sorted(set(counts) - set(operations)):
        issues.append(
            ResultIssue(
                "UNKNOWN_OPERATION",
                (
                    "Result contains an operation that is not part of this snapshot "
                    f"(id {operation_id})."
                ),
                operation_id,
            )
        )

    machines = {machine.id: machine for machine in problem.machines}
    workers = {worker.id: worker for worker in problem.workers}
    assignments_by_operation = {
        assignment.operation_id: assignment for assignment in result.assignments
    }
    fixed_historical_operation_ids = (
        {
            assignment.operation_id
            for assignment in problem.previous_schedule.assignments
            if assignment.frozen
            or assignment.execution_status == OperationExecutionStatus.COMPLETED
        }
        if problem.previous_schedule is not None
        else set()
    )
    completed_historical_operation_ids = (
        {
            assignment.operation_id
            for assignment in problem.previous_schedule.assignments
            if assignment.execution_status == OperationExecutionStatus.COMPLETED
        }
        if problem.previous_schedule is not None
        else set()
    )
    horizon = problem.metadata.horizon_minutes
    for assignment in result.assignments:
        operation_record = operations.get(assignment.operation_id)
        if operation_record is None:
            continue
        order, operation = operation_record
        matching_options = [
            option
            for option in operation.machine_options
            if option.machine_id == assignment.machine_id
        ]
        if not matching_options:
            issues.append(
                ResultIssue(
                    "MACHINE_NOT_ALLOWED",
                    (
                        f"Machine {names.machine(assignment.machine_id)} is not allowed for "
                        f"{names.operation(operation.id)}."
                    ),
                    operation.id,
                )
            )
        elif not any(
            option.setup_minutes == assignment.setup_minutes
            and option.processing_minutes == assignment.processing_minutes
            for option in matching_options
        ):
            issues.append(
                ResultIssue(
                    "DURATION_OPTION_MISMATCH",
                    (
                        "Assignment durations do not match a machine option for "
                        f"{names.operation(operation.id)}."
                    ),
                    operation.id,
                )
            )
        worker = workers.get(assignment.worker_id)
        if worker is None or not worker_is_qualified(worker, operation):
            issues.append(
                ResultIssue(
                    "WORKER_NOT_QUALIFIED",
                    (
                        f"Worker {names.worker(assignment.worker_id)} is not qualified for "
                        f"{names.operation(operation.id)}."
                    ),
                    operation.id,
                )
            )
        if assignment.end != (
            assignment.start + assignment.setup_minutes + assignment.processing_minutes
        ):
            issues.append(
                ResultIssue(
                    "DURATION_MISMATCH",
                    (
                        "Assignment end does not equal start plus duration for "
                        f"{names.operation(operation.id)}."
                    ),
                    operation.id,
                )
            )
        if assignment.end > horizon:
            issues.append(
                ResultIssue(
                    "OUTSIDE_HORIZON",
                    f"Assignment for {names.operation(operation.id)} exceeds the planning horizon.",
                    operation.id,
                )
            )
        machine = machines.get(assignment.machine_id)
        if machine is None or not _contains_assignment(
            union_availability(machine.availability) if machine is not None else (),
            assignment,
        ):
            issues.append(
                ResultIssue(
                    "OUTSIDE_MACHINE_CALENDAR",
                    (
                        f"Assignment for {names.operation(operation.id)} is outside machine "
                        "availability."
                    ),
                    operation.id,
                )
            )
        if worker is None or not _contains_assignment(
            union_availability(worker.availability) if worker is not None else (),
            assignment,
        ):
            issues.append(
                ResultIssue(
                    "OUTSIDE_WORKER_CALENDAR",
                    (
                        f"Assignment for {names.operation(operation.id)} is outside worker "
                        "availability."
                    ),
                    operation.id,
                )
            )
        lower_bound = (
            0
            if operation.id in completed_historical_operation_ids
            else max(
                order.release_minute,
                order.material_ready_minute,
                0
                if operation.id in fixed_historical_operation_ids
                else problem.metadata.current_minute,
            )
        )
        if assignment.start < lower_bound:
            issues.append(
                ResultIssue(
                    "RELEASE_VIOLATION",
                    (
                        f"Assignment for {names.operation(operation.id)} starts before its "
                        "release bound."
                    ),
                    operation.id,
                )
            )

    issues.extend(_overlap_issues(result.assignments, "machine", names))
    issues.extend(_overlap_issues(result.assignments, "worker", names))

    for order in problem.orders:
        ordered = sorted(order.operations, key=lambda item: item.sequence_no)
        for predecessor, successor in pairwise(ordered):
            predecessor_assignment = assignments_by_operation.get(predecessor.id)
            successor_assignment = assignments_by_operation.get(successor.id)
            if (
                predecessor_assignment is not None
                and successor_assignment is not None
                and successor_assignment.start < predecessor_assignment.end
            ):
                issues.append(
                    ResultIssue(
                        "PRECEDENCE_VIOLATION",
                        (
                            f"Operation {names.operation(successor.id)} starts before "
                            f"{names.operation(predecessor.id)} completes."
                        ),
                        successor.id,
                    )
                )

    if problem.previous_schedule is not None:
        for previous in problem.previous_schedule.assignments:
            if (
                not previous.frozen
                and previous.execution_status != OperationExecutionStatus.COMPLETED
            ):
                continue
            current = assignments_by_operation.get(previous.operation_id)
            if current is None or (
                current.machine_id,
                current.worker_id,
                current.start,
                current.end,
            ) != (
                previous.machine_id,
                previous.worker_id,
                previous.start,
                previous.end,
            ):
                issues.append(
                    ResultIssue(
                        "FROZEN_ASSIGNMENT_CHANGED",
                        f"Frozen operation {names.operation(previous.operation_id)} was changed.",
                        previous.operation_id,
                    )
                )

    assigned_by_worker: dict[str, int] = defaultdict(int)
    for assignment in result.assignments:
        assigned_by_worker[assignment.worker_id] += assignment.end - assignment.start
    for worker in problem.workers:
        maximum = worker.regular_capacity_minutes + worker.max_overtime_minutes
        if maximum and assigned_by_worker[worker.id] > maximum:
            issues.append(
                ResultIssue(
                    "WORKER_CAPACITY_EXCEEDED",
                    f"Worker {names.worker(worker.id)} exceeds regular plus overtime capacity.",
                )
            )
    expected_metrics = calculate_schedule_metrics(problem, result.assignments)
    if result.metrics != expected_metrics:
        issues.append(
            ResultIssue(
                "METRICS_MISMATCH",
                "Schedule metrics do not match independent recomputation.",
            )
        )
    return tuple(issues)
