"""Deterministic feasible list scheduler for all four baseline priority rules."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from app.domain.enums import OperationExecutionStatus, ScheduleAlgorithm, ScheduleStatus
from app.domain.models import (
    Operation,
    Order,
    ScheduledAssignment,
    ScheduleDiagnostic,
    ScheduleResult,
    SchedulingProblem,
)
from app.scheduling.calendars import MinuteInterval
from app.scheduling.candidates import Candidate
from app.scheduling.intervals import earliest_common_window, insert_occupied
from app.scheduling.metrics import calculate_schedule_metrics, overtime_measure_diagnostics
from app.scheduling.result_validation import ResultIssue, validate_schedule_result
from app.scheduling.validation import ValidatedProblem, validate_problem

BASELINE_ALGORITHMS = frozenset(
    {
        ScheduleAlgorithm.FCFS,
        ScheduleAlgorithm.SPT,
        ScheduleAlgorithm.EDD,
        ScheduleAlgorithm.CRITICAL_RATIO,
    }
)


class UnsupportedBaselineAlgorithm(ValueError):
    pass


class UnsupportedBaselineDisruption(ValueError):
    pass


class InternalSolutionValidationError(RuntimeError):
    def __init__(self, issues: tuple[ResultIssue, ...]) -> None:
        super().__init__("The baseline engine produced an invalid internal result.")
        self.issues = issues


@dataclass(frozen=True, slots=True)
class OperationRecord:
    order: Order
    operation: Operation
    predecessor_id: str | None
    remaining_operation_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class CandidateChoice:
    candidate: Candidate
    window: MinuteInterval


def _operation_records(problem: SchedulingProblem) -> dict[str, OperationRecord]:
    records: dict[str, OperationRecord] = {}
    for order in sorted(problem.orders, key=lambda item: (item.code, item.id)):
        operations = sorted(order.operations, key=lambda item: (item.sequence_no, item.id))
        for index, operation in enumerate(operations):
            records[operation.id] = OperationRecord(
                order=order,
                operation=operation,
                predecessor_id=operations[index - 1].id if index else None,
                remaining_operation_ids=tuple(item.id for item in operations[index:]),
            )
    return records


def _fixed_assignments(problem: SchedulingProblem) -> tuple[ScheduledAssignment, ...]:
    if problem.previous_schedule is None:
        return ()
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
        for item in problem.previous_schedule.assignments
        if item.frozen or item.execution_status == OperationExecutionStatus.COMPLETED
    )


def _candidate_choice(
    record: OperationRecord,
    candidates: tuple[Candidate, ...],
    problem: SchedulingProblem,
    assignments_by_operation: dict[str, ScheduledAssignment],
    machine_occupied: dict[str, tuple[MinuteInterval, ...]],
    worker_occupied: dict[str, tuple[MinuteInterval, ...]],
    worker_load: dict[str, int],
) -> CandidateChoice | None:
    machines = {machine.id: machine for machine in problem.machines}
    workers = {worker.id: worker for worker in problem.workers}
    predecessor = (
        assignments_by_operation.get(record.predecessor_id)
        if record.predecessor_id is not None
        else None
    )
    lower_bound = max(
        problem.metadata.current_minute,
        record.order.release_minute,
        record.order.material_ready_minute,
        predecessor.end if predecessor is not None else 0,
    )
    choices: list[CandidateChoice] = []
    for candidate in candidates:
        machine = machines[candidate.machine_id]
        worker = workers[candidate.worker_id]
        capacity = worker.regular_capacity_minutes + worker.max_overtime_minutes
        if capacity and worker_load[worker.id] + candidate.duration > capacity:
            continue
        window = earliest_common_window(
            machine.availability,
            worker.availability,
            machine_occupied[machine.id],
            worker_occupied[worker.id],
            duration=candidate.duration,
            lower_bound=lower_bound,
            horizon=problem.metadata.horizon_minutes,
        )
        if window is not None:
            choices.append(CandidateChoice(candidate, window))
    if not choices:
        return None
    return min(
        choices,
        key=lambda item: (
            item.window.end,
            item.window.start,
            item.candidate.setup,
            worker_load[item.candidate.worker_id],
            machines[item.candidate.machine_id].code,
            workers[item.candidate.worker_id].code,
            item.candidate.machine_id,
            item.candidate.worker_id,
        ),
    )


def _dispatch_key(
    algorithm: ScheduleAlgorithm,
    record: OperationRecord,
    minimum_duration: dict[str, int],
    assignments_by_operation: dict[str, ScheduledAssignment],
    current_minute: int,
) -> tuple[Any, ...]:
    order = record.order
    operation = record.operation
    if algorithm == ScheduleAlgorithm.FCFS:
        return (order.release_minute, order.code, operation.sequence_no, operation.id)
    if algorithm == ScheduleAlgorithm.SPT:
        return (
            minimum_duration[operation.id],
            order.due_minute,
            order.code,
            operation.sequence_no,
            operation.id,
        )
    if algorithm == ScheduleAlgorithm.EDD:
        return (
            order.due_minute,
            -order.priority,
            operation.sequence_no,
            order.code,
            operation.id,
        )
    predecessor = (
        assignments_by_operation.get(record.predecessor_id)
        if record.predecessor_id is not None
        else None
    )
    earliest_start = max(
        current_minute,
        order.release_minute,
        order.material_ready_minute,
        predecessor.end if predecessor is not None else 0,
    )
    remaining = sum(minimum_duration[item] for item in record.remaining_operation_ids)
    ratio = Fraction(order.due_minute - earliest_start, max(1, remaining))
    return (ratio, order.due_minute, -order.priority, order.code, operation.id)


def _partial_result(
    problem: SchedulingProblem,
    algorithm: ScheduleAlgorithm,
    assignments: tuple[ScheduledAssignment, ...],
    unscheduled: tuple[str, ...],
) -> ScheduleResult:
    return ScheduleResult(
        status=ScheduleStatus.INFEASIBLE,
        algorithm=algorithm,
        assignments=assignments,
        unscheduled_operation_ids=unscheduled,
        metrics=calculate_schedule_metrics(problem, assignments),
        diagnostics=(
            ScheduleDiagnostic(
                code="BASELINE_HORIZON_EXHAUSTED",
                message="No ready operation has a feasible slot within the planning horizon.",
                details={"unscheduledOperationIds": list(unscheduled)},
            ),
        ),
    )


def _schedule_validated(
    validated: ValidatedProblem, algorithm: ScheduleAlgorithm
) -> ScheduleResult:
    problem = validated.problem
    records = _operation_records(problem)
    machine_occupied: dict[str, tuple[MinuteInterval, ...]] = {
        machine.id: () for machine in problem.machines
    }
    worker_occupied: dict[str, tuple[MinuteInterval, ...]] = {
        worker.id: () for worker in problem.workers
    }
    worker_load = {worker.id: 0 for worker in problem.workers}
    assignments_by_operation: dict[str, ScheduledAssignment] = {}

    try:
        for assignment in sorted(
            _fixed_assignments(problem),
            key=lambda item: (item.start, item.end, item.operation_id),
        ):
            interval = MinuteInterval(assignment.start, assignment.end)
            machine_occupied[assignment.machine_id] = insert_occupied(
                machine_occupied[assignment.machine_id], interval
            )
            worker_occupied[assignment.worker_id] = insert_occupied(
                worker_occupied[assignment.worker_id], interval
            )
            worker_load[assignment.worker_id] += interval.duration
            assignments_by_operation[assignment.operation_id] = assignment
    except (KeyError, ValueError) as exc:
        raise InternalSolutionValidationError(
            (ResultIssue("INVALID_FIXED_ASSIGNMENT", str(exc)),)
        ) from exc

    minimum_duration = {
        operation_id: min(candidate.duration for candidate in candidates)
        for operation_id, candidates in validated.candidates_by_operation.items()
    }
    while len(assignments_by_operation) < len(records):
        ready = [
            record
            for operation_id, record in records.items()
            if operation_id not in assignments_by_operation
            and (record.predecessor_id is None or record.predecessor_id in assignments_by_operation)
        ]
        choices = {
            record.operation.id: choice
            for record in ready
            if (
                choice := _candidate_choice(
                    record,
                    validated.candidates_by_operation[record.operation.id],
                    problem,
                    assignments_by_operation,
                    machine_occupied,
                    worker_occupied,
                    worker_load,
                )
            )
            is not None
        }
        if not choices:
            assignments = tuple(
                sorted(
                    assignments_by_operation.values(),
                    key=lambda item: (item.start, item.end, item.operation_id),
                )
            )
            unscheduled = tuple(sorted(set(records) - set(assignments_by_operation)))
            return _partial_result(problem, algorithm, assignments, unscheduled)

        selected_record = min(
            (record for record in ready if record.operation.id in choices),
            key=lambda item: _dispatch_key(
                algorithm,
                item,
                minimum_duration,
                assignments_by_operation,
                problem.metadata.current_minute,
            ),
        )
        selected = choices[selected_record.operation.id]
        candidate = selected.candidate
        window = selected.window
        assignment = ScheduledAssignment(
            operation_id=selected_record.operation.id,
            machine_id=candidate.machine_id,
            worker_id=candidate.worker_id,
            start=window.start,
            end=window.end,
            setup_minutes=candidate.setup,
            processing_minutes=candidate.processing,
        )
        assignments_by_operation[assignment.operation_id] = assignment
        machine_occupied[assignment.machine_id] = insert_occupied(
            machine_occupied[assignment.machine_id], window
        )
        worker_occupied[assignment.worker_id] = insert_occupied(
            worker_occupied[assignment.worker_id], window
        )
        worker_load[assignment.worker_id] += window.duration

    assignments = tuple(
        sorted(
            assignments_by_operation.values(),
            key=lambda item: (item.start, item.end, item.operation_id),
        )
    )
    metrics = calculate_schedule_metrics(problem, assignments)
    result = ScheduleResult(
        status=ScheduleStatus.FEASIBLE,
        algorithm=algorithm,
        assignments=assignments,
        metrics=metrics,
        diagnostics=overtime_measure_diagnostics(metrics),
    )
    issues = validate_schedule_result(problem, result)
    if issues:
        raise InternalSolutionValidationError(issues)
    return result


def schedule_baseline(
    problem: SchedulingProblem,
    algorithm: ScheduleAlgorithm | None = None,
) -> ScheduleResult:
    selected_algorithm = algorithm or problem.algorithm
    if selected_algorithm not in BASELINE_ALGORITHMS:
        raise UnsupportedBaselineAlgorithm(
            f"{selected_algorithm.value} is not a baseline dispatching rule."
        )
    if problem.disruptions:
        raise UnsupportedBaselineDisruption(
            "Disruption-bearing problems require the rescheduling workflow."
        )
    return _schedule_validated(validate_problem(problem), selected_algorithm)
