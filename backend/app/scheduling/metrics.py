"""Pure operational, human-centric and estimated economic schedule metrics."""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal, localcontext

from app.domain.enums import AvailabilityKind
from app.domain.models import (
    ScheduledAssignment,
    ScheduleDiagnostic,
    ScheduleMetrics,
    SchedulingProblem,
)
from app.scheduling.calendars import union_availability


def _utilization_bp(busy: int, available: int) -> int:
    return 0 if available <= 0 else busy * 10_000 // available


def _round_nonnegative_ratio(numerator: int, denominator: int) -> int:
    """Round a non-negative rational value to the nearest integer, halves up."""

    if numerator < 0 or denominator <= 0:
        raise ValueError(
            "Cost rounding requires a non-negative numerator and positive denominator."
        )
    return (numerator * 2 + denominator) // (denominator * 2)


def _coefficient_of_variation_bp(values: list[int]) -> int:
    if not values or sum(values) == 0:
        return 0
    count = len(values)
    total = sum(values)
    squared_deviations = sum((count * value - total) ** 2 for value in values)
    with localcontext() as context:
        context.prec = 32
        ratio = Decimal(squared_deviations) / (Decimal(count) * Decimal(total**2))
        return int((ratio.sqrt() * Decimal(10_000)).quantize(Decimal(1), ROUND_HALF_UP))


def _overlap_minutes(start: int, end: int, interval_start: int, interval_end: int) -> int:
    return max(0, min(end, interval_end) - max(start, interval_start))


def calculate_schedule_metrics(
    problem: SchedulingProblem,
    assignments: tuple[ScheduledAssignment, ...],
) -> ScheduleMetrics:
    assignments_by_operation = {item.operation_id: item for item in assignments}
    operation_by_id = {
        operation.id: operation for order in problem.orders for operation in order.operations
    }
    order_completion: dict[str, int] = {}
    order_tardiness: dict[str, int] = {}
    weighted_tardiness = 0
    delay_cost = 0
    for order in sorted(problem.orders, key=lambda item: item.id):
        operation_ids = [operation.id for operation in order.operations]
        if not operation_ids or not all(item in assignments_by_operation for item in operation_ids):
            continue
        completion = max(assignments_by_operation[item].end for item in operation_ids)
        tardiness = max(0, completion - order.due_minute)
        order_completion[order.id] = completion
        order_tardiness[order.id] = tardiness
        weighted_tardiness += tardiness * problem.objective.priority_weights[order.priority]
        delay_cost += tardiness * order.late_penalty_paise_per_minute

    machine_busy: dict[str, int] = defaultdict(int)
    worker_busy: dict[str, int] = defaultdict(int)
    worker_exact_overtime: dict[str, int] = defaultdict(int)
    worker_exposure: dict[str, int] = defaultdict(int)
    worker_by_id = {worker.id: worker for worker in problem.workers}
    for assignment in assignments:
        duration = assignment.end - assignment.start
        machine_busy[assignment.machine_id] += duration
        worker_busy[assignment.worker_id] += duration
        worker = worker_by_id[assignment.worker_id]
        worker_exact_overtime[assignment.worker_id] += sum(
            _overlap_minutes(
                assignment.start,
                assignment.end,
                interval.start,
                interval.end,
            )
            for interval in worker.availability
            if interval.kind == AvailabilityKind.OVERTIME
        )
        worker_exposure[assignment.worker_id] += (
            duration * operation_by_id[assignment.operation_id].risk_score
        )

    machine_busy_result = {
        machine.id: machine_busy[machine.id]
        for machine in sorted(problem.machines, key=lambda item: item.id)
    }
    worker_busy_result = {
        worker.id: worker_busy[worker.id]
        for worker in sorted(problem.workers, key=lambda item: item.id)
    }
    machine_utilization = {
        machine.id: _utilization_bp(
            machine_busy_result[machine.id],
            sum(item.duration for item in union_availability(machine.availability)),
        )
        for machine in sorted(problem.machines, key=lambda item: item.id)
    }
    worker_utilization = {
        worker.id: _utilization_bp(
            worker_busy_result[worker.id],
            sum(item.duration for item in union_availability(worker.availability)),
        )
        for worker in sorted(problem.workers, key=lambda item: item.id)
    }
    worker_overtime_proxy = {
        worker.id: max(0, worker_busy_result[worker.id] - worker.regular_capacity_minutes)
        for worker in sorted(problem.workers, key=lambda item: item.id)
    }
    worker_exact_overtime_result = {
        worker.id: worker_exact_overtime[worker.id]
        for worker in sorted(problem.workers, key=lambda item: item.id)
    }
    worker_exposure_result = {
        worker.id: worker_exposure[worker.id]
        for worker in sorted(problem.workers, key=lambda item: item.id)
    }
    worker_excess_result = {
        worker.id: max(0, worker_exposure_result[worker.id] - worker.risk_exposure_limit)
        for worker in sorted(problem.workers, key=lambda item: item.id)
    }

    regular_labour_cost = 0
    overtime_labour_cost = 0
    for worker in problem.workers:
        overtime_minutes = worker_exact_overtime_result[worker.id]
        regular_minutes = worker_busy_result[worker.id] - overtime_minutes
        regular_labour_cost += _round_nonnegative_ratio(
            regular_minutes * worker.hourly_cost_paise * problem.costs.regular_labour_multiplier_bp,
            60 * 10_000,
        )
        overtime_labour_cost += _round_nonnegative_ratio(
            overtime_minutes
            * worker.hourly_cost_paise
            * problem.costs.overtime_labour_multiplier_bp,
            60 * 10_000,
        )
    machine_cost = sum(
        _round_nonnegative_ratio(
            machine_busy_result[machine.id] * machine.hourly_cost_paise,
            60,
        )
        for machine in problem.machines
    )

    completed_orders = len(order_completion)
    on_time_orders = sum(value == 0 for value in order_tardiness.values())
    active_utilizations = [
        worker_utilization[worker.id]
        for worker in problem.workers
        if sum(item.duration for item in union_availability(worker.availability)) > 0
    ]
    workload_range = (
        max(active_utilizations) - min(active_utilizations) if active_utilizations else 0
    )
    total_estimated_cost = regular_labour_cost + overtime_labour_cost + machine_cost + delay_cost
    return ScheduleMetrics(
        makespan_minutes=max((item.end for item in assignments), default=0),
        total_setup_minutes=sum(item.setup_minutes for item in assignments),
        total_processing_minutes=sum(item.processing_minutes for item in assignments),
        total_tardiness_minutes=sum(order_tardiness.values()),
        weighted_tardiness=weighted_tardiness,
        completed_orders=completed_orders,
        on_time_orders=on_time_orders,
        on_time_rate_bp=(on_time_orders * 10_000 // completed_orders if completed_orders else 0),
        order_completion_minutes=order_completion,
        order_tardiness_minutes=order_tardiness,
        machine_busy_minutes=machine_busy_result,
        worker_busy_minutes=worker_busy_result,
        machine_utilization_bp=machine_utilization,
        worker_utilization_bp=worker_utilization,
        worker_overtime_proxy_minutes=worker_overtime_proxy,
        worker_exact_overtime_minutes=worker_exact_overtime_result,
        total_overtime_proxy_minutes=sum(worker_overtime_proxy.values()),
        total_exact_overtime_minutes=sum(worker_exact_overtime_result.values()),
        workload_range_bp=workload_range,
        workload_cv_bp=_coefficient_of_variation_bp(active_utilizations),
        worker_exposure_index=worker_exposure_result,
        worker_exposure_excess=worker_excess_result,
        total_exposure_index=sum(worker_exposure_result.values()),
        maximum_worker_exposure_index=max(worker_exposure_result.values(), default=0),
        total_exposure_excess=sum(worker_excess_result.values()),
        regular_labour_cost_paise=regular_labour_cost,
        overtime_labour_cost_paise=overtime_labour_cost,
        machine_cost_paise=machine_cost,
        delay_cost_paise=delay_cost,
        total_estimated_cost_paise=total_estimated_cost,
    )


def overtime_measure_diagnostics(metrics: ScheduleMetrics) -> tuple[ScheduleDiagnostic, ...]:
    """Disclose when the optimized capacity proxy differs from calendar overtime."""

    if metrics.total_overtime_proxy_minutes == metrics.total_exact_overtime_minutes:
        return ()
    return (
        ScheduleDiagnostic(
            code="OVERTIME_MEASURES_DIFFER",
            message=(
                "Load-above-capacity overtime is an objective proxy; exact reported overtime "
                "uses overlap with OVERTIME calendar segments."
            ),
            details={
                "overtimeProxyMinutes": metrics.total_overtime_proxy_minutes,
                "exactOvertimeMinutes": metrics.total_exact_overtime_minutes,
            },
        ),
    )
