"""Ordered, pure pre-model validation for scheduling problems."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import Field

from app.domain.enums import DisruptionType, OperationExecutionStatus
from app.domain.models import ContractModel, Operation, Order, SchedulingProblem
from app.scheduling.calendars import intersect_intervals, normalize_calendar, union_availability
from app.scheduling.candidates import Candidate, generate_candidates, worker_is_qualified
from app.scheduling.limits import (
    MAX_CANDIDATES,
    MAX_HORIZON_MINUTES,
    MAX_MACHINES,
    MAX_OPERATIONS,
    MAX_ORDERS,
    MAX_WORKERS,
)


class DiagnosticCode(StrEnum):
    PROBLEM_LIMIT_EXCEEDED = "PROBLEM_LIMIT_EXCEEDED"
    DUPLICATE_IDENTIFIER = "DUPLICATE_IDENTIFIER"
    UNKNOWN_RESOURCE = "UNKNOWN_RESOURCE"
    INVALID_CALENDAR = "INVALID_CALENDAR"
    TIME_OUTSIDE_HORIZON = "TIME_OUTSIDE_HORIZON"
    DUE_AFTER_HORIZON = "DUE_AFTER_HORIZON"
    INVALID_DISRUPTION_INTERVAL = "INVALID_DISRUPTION_INTERVAL"
    INVALID_ROUTING = "INVALID_ROUTING"
    NO_MACHINE_OPTION = "NO_MACHINE_OPTION"
    NO_QUALIFIED_WORKER = "NO_QUALIFIED_WORKER"
    NO_COMMON_AVAILABILITY = "NO_COMMON_AVAILABILITY"
    NO_FEASIBLE_MACHINE_WORKER_PAIR = "NO_FEASIBLE_MACHINE_WORKER_PAIR"
    INVALID_FROZEN_ASSIGNMENT = "INVALID_FROZEN_ASSIGNMENT"
    COARSE_CAPACITY_RISK = "COARSE_CAPACITY_RISK"


class ProblemDiagnostic(ContractModel):
    code: DiagnosticCode
    message: str
    path: tuple[str | int, ...] = ()
    severity: Literal["ERROR", "WARNING"]
    details: dict[str, Any] = Field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ValidatedProblem:
    problem: SchedulingProblem
    candidates_by_operation: dict[str, tuple[Candidate, ...]]
    warnings: tuple[ProblemDiagnostic, ...]

    @property
    def operation_count(self) -> int:
        return sum(len(order.operations) for order in self.problem.orders)

    @property
    def candidate_count(self) -> int:
        return sum(len(items) for items in self.candidates_by_operation.values())


class ProblemValidationError(ValueError):
    def __init__(self, issues: tuple[ProblemDiagnostic, ...]) -> None:
        super().__init__("Scheduling problem validation failed.")
        self.issues = issues


def _error(
    code: DiagnosticCode,
    message: str,
    path: tuple[str | int, ...] = (),
    **details: Any,
) -> ProblemDiagnostic:
    return ProblemDiagnostic(
        code=code,
        message=message,
        path=path,
        severity="ERROR",
        details=details,
    )


def _warning(
    code: DiagnosticCode,
    message: str,
    path: tuple[str | int, ...] = (),
    **details: Any,
) -> ProblemDiagnostic:
    return ProblemDiagnostic(
        code=code,
        message=message,
        path=path,
        severity="WARNING",
        details=details,
    )


def _operation_ref(order: Order, operation: Operation) -> str:
    """Business-facing reference for an operation, e.g. "ORD-1001/OP10"."""
    return f"{order.code}/{operation.code}"


def _raise_if_any(issues: list[ProblemDiagnostic]) -> None:
    if issues:
        raise ProblemValidationError(tuple(issues))


def _check_limit(issues: list[ProblemDiagnostic], name: str, actual: int, maximum: int) -> None:
    if actual > maximum:
        issues.append(
            _error(
                DiagnosticCode.PROBLEM_LIMIT_EXCEEDED,
                f"{name} exceeds the interactive limit of {maximum}.",
                (name,),
                actual=actual,
                maximum=maximum,
            )
        )


def _validate_limits(problem: SchedulingProblem) -> None:
    issues: list[ProblemDiagnostic] = []
    operation_count = sum(len(order.operations) for order in problem.orders)
    _check_limit(issues, "orders", len(problem.orders), MAX_ORDERS)
    _check_limit(issues, "operations", operation_count, MAX_OPERATIONS)
    _check_limit(issues, "machines", len(problem.machines), MAX_MACHINES)
    _check_limit(issues, "workers", len(problem.workers), MAX_WORKERS)
    _check_limit(
        issues,
        "horizonMinutes",
        problem.metadata.horizon_minutes,
        MAX_HORIZON_MINUTES,
    )
    _raise_if_any(issues)


def _duplicate_issues(values: list[str], resource: str, field: str) -> list[ProblemDiagnostic]:
    seen: set[str] = set()
    duplicates: set[str] = set()
    for value in values:
        if value in seen:
            duplicates.add(value)
        seen.add(value)
    return [
        _error(
            DiagnosticCode.DUPLICATE_IDENTIFIER,
            f"Duplicate {resource} {field}: {value}.",
            (resource, field),
            value=value,
        )
        for value in sorted(duplicates)
    ]


def _validate_identifiers(problem: SchedulingProblem) -> None:
    issues: list[ProblemDiagnostic] = []
    operations = [operation for order in problem.orders for operation in order.operations]
    for resources, name in (
        (problem.machines, "machines"),
        (problem.workers, "workers"),
        (problem.orders, "orders"),
    ):
        issues.extend(_duplicate_issues([item.id for item in resources], name, "id"))
        issues.extend(_duplicate_issues([item.code for item in resources], name, "code"))
    issues.extend(_duplicate_issues([item.id for item in operations], "operations", "id"))

    machine_ids = {machine.id for machine in problem.machines}
    worker_ids = {worker.id for worker in problem.workers}
    operation_ids = {operation.id for operation in operations}
    for order_index, order in enumerate(problem.orders):
        for operation_index, operation in enumerate(order.operations):
            for option_index, option in enumerate(operation.machine_options):
                if option.machine_id not in machine_ids:
                    issues.append(
                        _error(
                            DiagnosticCode.UNKNOWN_RESOURCE,
                            (
                                f"Operation {_operation_ref(order, operation)} lists a machine "
                                f"that is not part of this snapshot (id {option.machine_id})."
                            ),
                            (
                                "orders",
                                order_index,
                                "operations",
                                operation_index,
                                "machineOptions",
                                option_index,
                                "machineId",
                            ),
                            resourceType="machine",
                            resourceId=option.machine_id,
                            orderCode=order.code,
                            operationCode=operation.code,
                        )
                    )
    if problem.previous_schedule is not None:
        issues.extend(
            _duplicate_issues(
                [item.operation_id for item in problem.previous_schedule.assignments],
                "previousSchedule assignments",
                "operationId",
            )
        )
        for index, assignment in enumerate(problem.previous_schedule.assignments):
            previous_references = (
                ("operationId", assignment.operation_id, operation_ids),
                ("machineId", assignment.machine_id, machine_ids),
                ("workerId", assignment.worker_id, worker_ids),
            )
            for previous_field, previous_value, known in previous_references:
                if previous_value not in known:
                    issues.append(
                        _error(
                            DiagnosticCode.UNKNOWN_RESOURCE,
                            (
                                f"The previous schedule refers to a {previous_field} that no "
                                f"longer exists (id {previous_value})."
                            ),
                            ("previousSchedule", "assignments", index, previous_field),
                            resourceId=previous_value,
                            field=previous_field,
                        )
                    )
    order_ids = {order.id for order in problem.orders}
    for index, disruption in enumerate(problem.disruptions):
        disruption_references = (
            ("machineId", disruption.machine_id, machine_ids),
            ("workerId", disruption.worker_id, worker_ids),
            ("orderId", disruption.order_id, order_ids),
            ("operationId", disruption.operation_id, operation_ids),
        )
        for disruption_field, disruption_value, known in disruption_references:
            if disruption_value is not None and disruption_value not in known:
                issues.append(
                    _error(
                        DiagnosticCode.UNKNOWN_RESOURCE,
                        (
                            f"Disruption {index + 1} refers to a {disruption_field} that is "
                            f"not part of this snapshot (id {disruption_value})."
                        ),
                        ("disruptions", index, disruption_field),
                        resourceId=disruption_value,
                        field=disruption_field,
                        disruptionId=disruption.id,
                    )
                )
        required_reference = {
            DisruptionType.MACHINE_BREAKDOWN: disruption.machine_id,
            DisruptionType.PLANNED_MAINTENANCE: disruption.machine_id,
            DisruptionType.WORKER_ABSENCE: disruption.worker_id,
            DisruptionType.MATERIAL_DELAY: disruption.order_id,
            DisruptionType.URGENT_ORDER: disruption.order_id,
            DisruptionType.REWORK: disruption.operation_id,
        }[disruption.type]
        if required_reference is None:
            issues.append(
                _error(
                    DiagnosticCode.UNKNOWN_RESOURCE,
                    (
                        f"Disruption {index + 1} "
                        f"({disruption.type.value.replace('_', ' ').lower()}) does not name "
                        "the machine, worker, order or operation it affects."
                    ),
                    ("disruptions", index),
                    disruptionType=disruption.type.value,
                    disruptionId=disruption.id,
                )
            )
    _raise_if_any(issues)


def _validate_times(problem: SchedulingProblem) -> tuple[ProblemDiagnostic, ...]:
    issues: list[ProblemDiagnostic] = []
    warnings: list[ProblemDiagnostic] = []
    horizon = problem.metadata.horizon_minutes
    resource_calendars = (
        (
            "machines",
            tuple(machine.availability for machine in problem.machines),
        ),
        (
            "workers",
            tuple(worker.availability for worker in problem.workers),
        ),
    )
    for resource_name, calendars in resource_calendars:
        for index, availability in enumerate(calendars):
            try:
                normalized = normalize_calendar(availability)
            except ValueError as exc:
                issues.append(
                    _error(
                        DiagnosticCode.INVALID_CALENDAR,
                        str(exc),
                        (resource_name, index, "availability"),
                    )
                )
                continue
            if any(interval.end > horizon for interval in normalized):
                issues.append(
                    _error(
                        DiagnosticCode.TIME_OUTSIDE_HORIZON,
                        "Availability must remain inside the planning horizon.",
                        (resource_name, index, "availability"),
                        horizonMinutes=horizon,
                    )
                )
    for order_index, order in enumerate(problem.orders):
        for field, value in (
            ("releaseMinute", order.release_minute),
            ("materialReadyMinute", order.material_ready_minute),
        ):
            if value > horizon:
                issues.append(
                    _error(
                        DiagnosticCode.TIME_OUTSIDE_HORIZON,
                        f"{field} must not exceed the planning horizon.",
                        ("orders", order_index, field),
                        value=value,
                        horizonMinutes=horizon,
                    )
                )
        if order.due_minute > horizon:
            warnings.append(
                _warning(
                    DiagnosticCode.DUE_AFTER_HORIZON,
                    f"Order {order.code} is due after the planning horizon.",
                    ("orders", order_index, "dueMinute"),
                    orderId=order.id,
                    orderCode=order.code,
                    dueMinute=order.due_minute,
                    horizonMinutes=horizon,
                )
            )
    for index, disruption in enumerate(problem.disruptions):
        if disruption.end_minute is not None and disruption.end_minute <= disruption.start_minute:
            issues.append(
                _error(
                    DiagnosticCode.INVALID_DISRUPTION_INTERVAL,
                    "Disruption end must be after its start.",
                    ("disruptions", index, "endMinute"),
                )
            )
        if (
            disruption.type == DisruptionType.MATERIAL_DELAY
            and disruption.new_material_ready_minute is None
        ):
            issues.append(
                _error(
                    DiagnosticCode.INVALID_DISRUPTION_INTERVAL,
                    "Material delay requires newMaterialReadyMinute.",
                    ("disruptions", index, "newMaterialReadyMinute"),
                )
            )
        if (
            disruption.new_material_ready_minute is not None
            and disruption.new_material_ready_minute > horizon
        ):
            issues.append(
                _error(
                    DiagnosticCode.TIME_OUTSIDE_HORIZON,
                    "newMaterialReadyMinute must not exceed the planning horizon.",
                    ("disruptions", index, "newMaterialReadyMinute"),
                )
            )
    _raise_if_any(issues)
    return tuple(warnings)


def _validate_routing(problem: SchedulingProblem) -> None:
    issues: list[ProblemDiagnostic] = []
    for order_index, order in enumerate(problem.orders):
        if not order.operations:
            issues.append(
                _error(
                    DiagnosticCode.INVALID_ROUTING,
                    f"Order {order.code} must contain at least one operation.",
                    ("orders", order_index, "operations"),
                    orderId=order.id,
                    orderCode=order.code,
                )
            )
            continue
        sequence_numbers = sorted(operation.sequence_no for operation in order.operations)
        expected = list(range(1, len(order.operations) + 1))
        if sequence_numbers != expected:
            issues.append(
                _error(
                    DiagnosticCode.INVALID_ROUTING,
                    "Operation sequence numbers must be unique and continuous from 1.",
                    ("orders", order_index, "operations"),
                    actual=sequence_numbers,
                    expected=expected,
                )
            )
        for operation_index, operation in enumerate(order.operations):
            if not operation.machine_options:
                issues.append(
                    _error(
                        DiagnosticCode.NO_MACHINE_OPTION,
                        f"Operation {_operation_ref(order, operation)} has no machine option.",
                        ("orders", order_index, "operations", operation_index, "machineOptions"),
                        operationId=operation.id,
                        operationCode=operation.code,
                        orderId=order.id,
                        orderCode=order.code,
                    )
                )
            option_machines = [option.machine_id for option in operation.machine_options]
            issues.extend(
                _duplicate_issues(
                    option_machines,
                    f"operation {_operation_ref(order, operation)} machineOptions",
                    "machineId",
                )
            )
    _raise_if_any(issues)


def _validate_candidates(
    problem: SchedulingProblem,
) -> dict[str, tuple[Candidate, ...]]:
    candidates = generate_candidates(problem)
    issues: list[ProblemDiagnostic] = []
    machines_by_id = {machine.id: machine for machine in problem.machines}
    workers_by_id = {worker.id: worker for worker in problem.workers}
    operation_refs = {
        operation.id: _operation_ref(order, operation)
        for order in problem.orders
        for operation in order.operations
    }
    for order in problem.orders:
        for operation in order.operations:
            if candidates[operation.id]:
                continue
            qualified_workers = [
                worker for worker in problem.workers if worker_is_qualified(worker, operation)
            ]
            known_options = [
                option
                for option in operation.machine_options
                if option.machine_id in machines_by_id
            ]
            if not qualified_workers:
                reason = DiagnosticCode.NO_QUALIFIED_WORKER
                missing = ["qualifiedWorker"]
            elif not known_options:
                reason = DiagnosticCode.NO_MACHINE_OPTION
                missing = ["machineOption"]
            else:
                reason = DiagnosticCode.NO_COMMON_AVAILABILITY
                missing = ["commonAvailabilityWindow"]
            issues.append(
                _error(
                    DiagnosticCode.NO_FEASIBLE_MACHINE_WORKER_PAIR,
                    (
                        f"Operation {_operation_ref(order, operation)} has no feasible "
                        "machine-worker candidate."
                    ),
                    ("operations", operation.id),
                    operationId=operation.id,
                    operationCode=operation.code,
                    orderId=order.id,
                    orderCode=order.code,
                    reason=reason.value,
                    missingConditions=missing,
                )
            )
    if problem.previous_schedule is not None:
        for index, assignment in enumerate(problem.previous_schedule.assignments):
            if (
                not assignment.frozen
                and assignment.execution_status != OperationExecutionStatus.COMPLETED
            ):
                continue
            matching_candidates = [
                candidate
                for candidate in candidates[assignment.operation_id]
                if candidate.machine_id == assignment.machine_id
                and candidate.worker_id == assignment.worker_id
                and candidate.setup == assignment.setup_minutes
                and candidate.processing == assignment.processing_minutes
            ]
            machine = machines_by_id[assignment.machine_id]
            worker = workers_by_id[assignment.worker_id]
            fixed_window_fits = any(
                interval.start <= assignment.start and assignment.end <= interval.end
                for interval in intersect_intervals(
                    machine.availability,
                    worker.availability,
                )
            )
            if not matching_candidates or not fixed_window_fits:
                operation_ref = operation_refs.get(
                    assignment.operation_id, f"id {assignment.operation_id}"
                )
                issues.append(
                    _error(
                        DiagnosticCode.INVALID_FROZEN_ASSIGNMENT,
                        f"The frozen assignment for {operation_ref} is no longer feasible.",
                        ("previousSchedule", "assignments", index),
                        operationId=assignment.operation_id,
                    )
                )
    candidate_count = sum(len(items) for items in candidates.values())
    _check_limit(issues, "candidates", candidate_count, MAX_CANDIDATES)
    _raise_if_any(issues)
    return candidates


def _capacity_warnings(problem: SchedulingProblem) -> tuple[ProblemDiagnostic, ...]:
    minimum_load = sum(
        min(option.duration_minutes for option in operation.machine_options)
        for order in problem.orders
        for operation in order.operations
        if operation.machine_options
    )
    machine_capacity = sum(
        interval.duration
        for machine in problem.machines
        for interval in union_availability(machine.availability)
    )
    worker_capacity = sum(
        interval.duration
        for worker in problem.workers
        for interval in union_availability(worker.availability)
    )
    warnings: list[ProblemDiagnostic] = []
    if minimum_load > machine_capacity or minimum_load > worker_capacity:
        warnings.append(
            _warning(
                DiagnosticCode.COARSE_CAPACITY_RISK,
                "Minimum operation load exceeds aggregate machine or worker availability.",
                minimumLoadMinutes=minimum_load,
                machineCapacityMinutes=machine_capacity,
                workerCapacityMinutes=worker_capacity,
            )
        )
    return tuple(warnings)


def validate_problem(problem: SchedulingProblem) -> ValidatedProblem:
    """Validate in the documented order and never construct a solver model."""

    _validate_limits(problem)
    _validate_identifiers(problem)
    time_warnings = _validate_times(problem)
    _validate_routing(problem)
    candidates = _validate_candidates(problem)
    warnings = time_warnings + _capacity_warnings(problem)
    return ValidatedProblem(problem, candidates, warnings)
