"""Build the CP-SAT machine-worker model without HTTP or persistence imports."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ortools.sat.python import cp_model

from app.domain.enums import OperationExecutionStatus
from app.domain.models import ScheduledAssignment, SchedulingProblem
from app.scheduling.calendars import complement_intervals, union_availability
from app.scheduling.candidates import Candidate
from app.scheduling.limits import CP_SAT_SAFE_INTEGER_LIMIT as CP_SAT_SAFE_INTEGER_LIMIT
from app.scheduling.objective import (
    COMPONENTS,
    ObjectiveConfigurationError,
    ObjectivePlan,
    build_objective_plan,
)
from app.scheduling.validation import ValidatedProblem


class ModelOverflowError(ValueError):
    def __init__(self, estimated_upper_bound: int) -> None:
        super().__init__("The estimated objective exceeds the safe CP-SAT integer range.")
        self.estimated_upper_bound = estimated_upper_bound


@dataclass(frozen=True, slots=True)
class OperationVariables:
    start: cp_model.IntVar
    end: cp_model.IntVar
    candidates: tuple[Candidate, ...]
    presence: tuple[cp_model.IntVar, ...]


@dataclass(frozen=True, slots=True)
class ModelArtifacts:
    model: cp_model.CpModel
    operation_variables: dict[str, OperationVariables]
    fixed_assignments: dict[str, ScheduledAssignment]
    makespan: cp_model.IntVar
    weighted_tardiness: cp_model.IntVar
    total_setup: cp_model.IntVar
    objective_plan: ObjectivePlan
    objective_components: dict[str, cp_model.LinearExpr | int]
    objective_upper_bound: int
    candidate_count: int


def _fixed_assignments(problem: SchedulingProblem) -> dict[str, ScheduledAssignment]:
    if problem.previous_schedule is None:
        return {}
    return {
        item.operation_id: ScheduledAssignment(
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
    }


def estimate_objective_upper_bound(validated: ValidatedProblem) -> int:
    try:
        plan = build_objective_plan(validated)
    except ObjectiveConfigurationError as exc:
        raise ModelOverflowError(CP_SAT_SAFE_INTEGER_LIMIT + 1) from exc
    upper = sum(
        plan.coefficients[component] * plan.upper_bounds[component] for component in COMPONENTS
    )
    if upper > CP_SAT_SAFE_INTEGER_LIMIT:
        raise ModelOverflowError(upper)
    return upper


def build_model(
    validated: ValidatedProblem,
    affected_operation_ids: frozenset[str] = frozenset(),
) -> ModelArtifacts:
    from ortools.sat.python import cp_model

    problem = validated.problem
    horizon = problem.metadata.horizon_minutes
    model = cp_model.CpModel()
    fixed_assignments = _fixed_assignments(problem)
    operation_variables: dict[str, OperationVariables] = {}
    starts: dict[str, cp_model.IntVar] = {}
    ends: dict[str, cp_model.IntVar] = {}
    machine_intervals: dict[str, list[cp_model.IntervalVar]] = {
        machine.id: [] for machine in problem.machines
    }
    worker_intervals: dict[str, list[cp_model.IntervalVar]] = {
        worker.id: [] for worker in problem.workers
    }
    operations_by_id = {
        operation.id: operation for order in problem.orders for operation in order.operations
    }

    for machine in problem.machines:
        for index, gap in enumerate(complement_intervals(machine.availability, horizon)):
            machine_intervals[machine.id].append(
                model.new_interval_var(
                    gap.start,
                    gap.duration,
                    gap.end,
                    f"machine_block_{machine.id}_{index}",
                )
            )
    for worker in problem.workers:
        for index, gap in enumerate(complement_intervals(worker.availability, horizon)):
            worker_intervals[worker.id].append(
                model.new_interval_var(
                    gap.start,
                    gap.duration,
                    gap.end,
                    f"worker_block_{worker.id}_{index}",
                )
            )

    for operation_id, assignment in sorted(fixed_assignments.items()):
        starts[operation_id] = model.new_constant(assignment.start)
        ends[operation_id] = model.new_constant(assignment.end)
        fixed_interval = model.new_interval_var(
            assignment.start,
            assignment.end - assignment.start,
            assignment.end,
            f"fixed_{operation_id}",
        )
        machine_intervals[assignment.machine_id].append(fixed_interval)
        worker_intervals[assignment.worker_id].append(fixed_interval)

    for order in sorted(problem.orders, key=lambda item: item.id):
        for operation in sorted(order.operations, key=lambda item: (item.sequence_no, item.id)):
            if operation.id in fixed_assignments:
                continue
            start = model.new_int_var(0, horizon, f"start_{operation.id}")
            end = model.new_int_var(0, horizon, f"end_{operation.id}")
            starts[operation.id] = start
            ends[operation.id] = end
            candidates = validated.candidates_by_operation[operation.id]
            presence: list[cp_model.IntVar] = []
            for index, candidate in enumerate(candidates):
                selected = model.new_bool_var(f"present_{operation.id}_{index}")
                interval = model.new_optional_interval_var(
                    start,
                    candidate.duration,
                    end,
                    selected,
                    f"candidate_{operation.id}_{index}",
                )
                presence.append(selected)
                machine_intervals[candidate.machine_id].append(interval)
                worker_intervals[candidate.worker_id].append(interval)
            model.add_exactly_one(presence)
            operation_variables[operation.id] = OperationVariables(
                start=start,
                end=end,
                candidates=candidates,
                presence=tuple(presence),
            )

    for order in problem.orders:
        operations = sorted(order.operations, key=lambda item: item.sequence_no)
        release_bound = max(
            problem.metadata.current_minute,
            order.release_minute,
            order.material_ready_minute,
        )
        for operation in operations:
            if operation.id not in fixed_assignments:
                model.add(starts[operation.id] >= release_bound)
        for previous, current in pairwise(operations):
            model.add(starts[current.id] >= ends[previous.id])

    for intervals in machine_intervals.values():
        model.add_no_overlap(intervals)
    for intervals in worker_intervals.values():
        model.add_no_overlap(intervals)

    worker_loads: dict[str, cp_model.IntVar] = {}
    worker_overtime: dict[str, cp_model.IntVar] = {}
    worker_utilization: dict[str, cp_model.IntVar] = {}
    worker_exposure_excess: dict[str, cp_model.IntVar] = {}
    for worker in problem.workers:
        fixed_load = sum(
            item.end - item.start
            for item in fixed_assignments.values()
            if item.worker_id == worker.id
        )
        decision_terms = [
            candidate.duration * variables.presence[index]
            for variables in operation_variables.values()
            for index, candidate in enumerate(variables.candidates)
            if candidate.worker_id == worker.id
        ]
        capacity = worker.regular_capacity_minutes + worker.max_overtime_minutes
        load = model.new_int_var(0, capacity, f"worker_load_{worker.id}")
        model.add(load == fixed_load + sum(decision_terms))
        worker_loads[worker.id] = load

        overtime = model.new_int_var(
            0,
            worker.max_overtime_minutes,
            f"worker_overtime_proxy_{worker.id}",
        )
        model.add_max_equality(overtime, [load - worker.regular_capacity_minutes, 0])
        worker_overtime[worker.id] = overtime

        available_minutes = sum(
            interval.duration for interval in union_availability(worker.availability)
        )
        utilization = model.new_int_var(0, 10_000, f"worker_utilization_bp_{worker.id}")
        model.add_division_equality(utilization, load * 10_000, available_minutes)
        worker_utilization[worker.id] = utilization

        fixed_exposure = sum(
            (item.end - item.start) * operations_by_id[item.operation_id].risk_score
            for item in fixed_assignments.values()
            if item.worker_id == worker.id
        )
        exposure_terms = [
            candidate.duration
            * operations_by_id[operation_id].risk_score
            * variables.presence[index]
            for operation_id, variables in operation_variables.items()
            for index, candidate in enumerate(variables.candidates)
            if candidate.worker_id == worker.id
        ]
        exposure_upper = fixed_exposure + sum(
            candidate.duration * operations_by_id[operation_id].risk_score
            for operation_id, variables in operation_variables.items()
            for candidate in variables.candidates
            if candidate.worker_id == worker.id
        )
        exposure = model.new_int_var(0, exposure_upper, f"worker_exposure_{worker.id}")
        model.add(exposure == fixed_exposure + sum(exposure_terms))
        excess = model.new_int_var(0, exposure_upper, f"worker_exposure_excess_{worker.id}")
        model.add_max_equality(excess, [exposure - worker.risk_exposure_limit, 0])
        worker_exposure_excess[worker.id] = excess

    tardiness_variables: list[tuple[cp_model.IntVar, int]] = []
    for order in problem.orders:
        last_operation = max(order.operations, key=lambda item: item.sequence_no)
        maximum_tardiness = max(0, horizon - order.due_minute)
        tardiness = model.new_int_var(0, maximum_tardiness, f"tardiness_{order.id}")
        model.add(tardiness >= ends[last_operation.id] - order.due_minute)
        tardiness_variables.append((tardiness, problem.objective.priority_weights[order.priority]))

    weighted_tardiness_upper = sum(
        max(0, horizon - order.due_minute) * problem.objective.priority_weights[order.priority]
        for order in problem.orders
    )
    weighted_tardiness = model.new_int_var(0, weighted_tardiness_upper, "weighted_tardiness")
    model.add(
        weighted_tardiness == sum(variable * priority for variable, priority in tardiness_variables)
    )
    makespan = model.new_int_var(0, horizon, "makespan")
    model.add_max_equality(makespan, list(ends.values()))

    fixed_setup = sum(item.setup_minutes for item in fixed_assignments.values())
    setup_terms = [
        candidate.setup * variables.presence[index]
        for variables in operation_variables.values()
        for index, candidate in enumerate(variables.candidates)
    ]
    setup_upper = fixed_setup + sum(
        max(candidate.setup for candidate in variables.candidates)
        for variables in operation_variables.values()
    )
    total_setup = model.new_int_var(0, setup_upper, "total_setup")
    model.add(total_setup == fixed_setup + sum(setup_terms))

    objective_plan = build_objective_plan(validated)
    prior_assignments = (
        {
            assignment.operation_id: assignment
            for assignment in problem.previous_schedule.assignments
        }
        if problem.previous_schedule is not None
        else {}
    )
    stability_terms: list[cp_model.LinearExpr] = []
    penalties = problem.objective.stability_penalties
    for operation_id, variables in operation_variables.items():
        prior_assignment = prior_assignments.get(operation_id)
        if prior_assignment is None:
            continue
        same_machine = cp_model.LinearExpr.sum(
            [
                variables.presence[index]
                for index, candidate in enumerate(variables.candidates)
                if candidate.machine_id == prior_assignment.machine_id
            ]
        )
        machine_changed = model.new_bool_var(f"machine_changed_{operation_id}")
        model.add(machine_changed + same_machine == 1)
        same_worker = cp_model.LinearExpr.sum(
            [
                variables.presence[index]
                for index, candidate in enumerate(variables.candidates)
                if candidate.worker_id == prior_assignment.worker_id
            ]
        )
        worker_changed = model.new_bool_var(f"worker_changed_{operation_id}")
        model.add(worker_changed + same_worker == 1)
        start_delta = model.new_int_var(-horizon, horizon, f"start_delta_{operation_id}")
        model.add(start_delta == variables.start - prior_assignment.start)
        absolute_start_delta = model.new_int_var(0, horizon, f"abs_start_delta_{operation_id}")
        model.add_abs_equality(absolute_start_delta, start_delta)
        start_changed = model.new_bool_var(f"start_changed_{operation_id}")
        model.add(absolute_start_delta == 0).only_enforce_if(start_changed.Not())
        model.add(absolute_start_delta >= 1).only_enforce_if(start_changed)
        changed = model.new_bool_var(f"assignment_changed_{operation_id}")
        model.add_max_equality(changed, [machine_changed, worker_changed, start_changed])
        stability_terms.extend(
            (
                machine_changed * penalties.machine_change,
                worker_changed * penalties.worker_change,
                absolute_start_delta * penalties.start_shift_per_minute,
            )
        )
        if operation_id not in affected_operation_ids:
            stability_terms.append(changed * penalties.unaffected_operation_change)

    stability_upper = objective_plan.upper_bounds["scheduleInstability"]
    schedule_instability = model.new_int_var(
        0,
        stability_upper,
        "schedule_instability",
    )
    model.add(schedule_instability == sum(stability_terms))

    max_utilization = model.new_int_var(0, 10_000, "maximum_worker_utilization_bp")
    min_utilization = model.new_int_var(0, 10_000, "minimum_worker_utilization_bp")
    model.add_max_equality(max_utilization, list(worker_utilization.values()))
    model.add_min_equality(min_utilization, list(worker_utilization.values()))
    workload_range = model.new_int_var(0, 10_000, "workload_range_bp")
    model.add(workload_range == max_utilization - min_utilization)

    objective_components: dict[str, cp_model.LinearExpr | int] = {
        "weightedTardiness": weighted_tardiness,
        "makespan": makespan,
        "setup": total_setup,
        "overtimeProxy": sum(worker_overtime.values()),
        "workloadRange": workload_range,
        "exposureExcess": sum(worker_exposure_excess.values()),
        "scheduleInstability": schedule_instability,
    }
    objective_upper_bound = sum(
        objective_plan.coefficients[component] * objective_plan.upper_bounds[component]
        for component in COMPONENTS
    )
    if objective_upper_bound > CP_SAT_SAFE_INTEGER_LIMIT:
        raise ModelOverflowError(objective_upper_bound)
    model.minimize(
        sum(
            objective_plan.coefficients[component] * objective_components[component]
            for component in COMPONENTS
        )
    )
    return ModelArtifacts(
        model=model,
        operation_variables=operation_variables,
        fixed_assignments=fixed_assignments,
        makespan=makespan,
        weighted_tardiness=weighted_tardiness,
        total_setup=total_setup,
        objective_plan=objective_plan,
        objective_components=objective_components,
        objective_upper_bound=objective_upper_bound,
        candidate_count=validated.candidate_count,
    )
