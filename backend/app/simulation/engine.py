"""Bounded SimPy execution of an accepted deterministic machine-worker schedule."""

from __future__ import annotations

import random
import time
from collections.abc import Generator
from importlib.metadata import version as package_version
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import simpy

from app.domain.enums import DisruptionType
from app.domain.models import (
    AvailabilityInterval,
    Disruption,
    PlannedSimulationComparison,
    ScheduledAssignment,
    ScheduleDiagnostic,
    ScheduleMetrics,
    SimulatedOperation,
    SimulationReplication,
    SimulationRequest,
    SimulationResult,
)
from app.scheduling.calendars import MinuteInterval, intersect_intervals, subtract_window
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.result_validation import validate_schedule_result
from app.scheduling.validation import validate_problem
from app.simulation.sampling import (
    SEED_DERIVATION,
    derive_seed,
    replication_seeds,
    sample_processing_minutes,
    sample_rework_minutes,
)
from app.simulation.statistics import summarize

SUMMARY_FIELDS = {
    "makespanMinutes": "makespan_minutes",
    "totalTardinessMinutes": "total_tardiness_minutes",
    "onTimeRateBp": "on_time_rate_bp",
    "exactOvertimeMinutes": "total_exact_overtime_minutes",
    "estimatedCostPaise": "total_estimated_cost_paise",
}


class SimulationExecutionError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _fixed_disruption_reference(request: SimulationRequest, disruption: Disruption) -> str:
    """Return an operator-facing disruption label without exposing persistence identifiers."""

    kind = disruption.type.value.replace("_", " ").lower()
    if disruption.machine_id is not None:
        machine = next(
            (item for item in request.problem.machines if item.id == disruption.machine_id), None
        )
        return f"{kind} for machine {machine.code}" if machine else kind
    if disruption.worker_id is not None:
        worker = next(
            (item for item in request.problem.workers if item.id == disruption.worker_id), None
        )
        return f"{kind} for worker {worker.code}" if worker else kind
    if disruption.order_id is not None:
        order = next(
            (item for item in request.problem.orders if item.id == disruption.order_id), None
        )
        return f"{kind} for order {order.code}" if order else kind
    if disruption.operation_id is not None:
        operation_ref = next(
            (
                f"{order.code}/{operation.code}"
                for order in request.problem.orders
                for operation in order.operations
                if operation.id == disruption.operation_id
            ),
            None,
        )
        return f"{kind} for operation {operation_ref}" if operation_ref else kind
    return kind


def _validate_request(request: SimulationRequest) -> None:
    validate_problem(request.problem)
    issues = validate_schedule_result(request.problem, request.schedule)
    if issues:
        raise SimulationExecutionError(
            "INVALID_SOURCE_SCHEDULE",
            "The deterministic source schedule failed independent validation.",
        )
    machines = {item.id for item in request.problem.machines}
    workers = {item.id for item in request.problem.workers}
    orders = {item.id for item in request.problem.orders}
    horizon = request.problem.metadata.horizon_minutes
    for disruption in request.configuration.fixed_disruptions:
        if disruption.start_minute > horizon or (
            disruption.end_minute is not None and disruption.end_minute > horizon
        ):
            raise SimulationExecutionError(
                "SIMULATION_DISRUPTION_OUTSIDE_HORIZON",
                f"Fixed {_fixed_disruption_reference(request, disruption)} must remain within "
                "the horizon.",
            )
        if disruption.machine_id is not None and disruption.machine_id not in machines:
            raise SimulationExecutionError(
                "UNKNOWN_MACHINE", "Fixed disruption machine is unknown."
            )
        if disruption.worker_id is not None and disruption.worker_id not in workers:
            raise SimulationExecutionError("UNKNOWN_WORKER", "Fixed disruption worker is unknown.")
        if disruption.order_id is not None and disruption.order_id not in orders:
            raise SimulationExecutionError("UNKNOWN_ORDER", "Fixed disruption order is unknown.")


def _resource_calendars(
    request: SimulationRequest,
) -> tuple[
    dict[str, tuple[AvailabilityInterval, ...]],
    dict[str, tuple[AvailabilityInterval, ...]],
    dict[str, int],
]:
    machine_calendars = {item.id: item.availability for item in request.problem.machines}
    worker_calendars = {item.id: item.availability for item in request.problem.workers}
    material_ready = {item.id: item.material_ready_minute for item in request.problem.orders}
    for disruption in request.configuration.fixed_disruptions:
        if disruption.type in {
            DisruptionType.MACHINE_BREAKDOWN,
            DisruptionType.PLANNED_MAINTENANCE,
        }:
            assert disruption.machine_id is not None
            assert disruption.end_minute is not None
            machine_calendars[disruption.machine_id] = subtract_window(
                machine_calendars[disruption.machine_id],
                disruption.start_minute,
                disruption.end_minute,
            )
        elif disruption.type == DisruptionType.WORKER_ABSENCE:
            assert disruption.worker_id is not None
            assert disruption.end_minute is not None
            worker_calendars[disruption.worker_id] = subtract_window(
                worker_calendars[disruption.worker_id],
                disruption.start_minute,
                disruption.end_minute,
            )
        elif disruption.type == DisruptionType.MATERIAL_DELAY:
            assert disruption.order_id is not None
            assert disruption.new_material_ready_minute is not None
            material_ready[disruption.order_id] = max(
                material_ready[disruption.order_id],
                disruption.new_material_ready_minute,
            )
    return machine_calendars, worker_calendars, material_ready


def _perform_work(
    environment: simpy.Environment,
    availability: tuple[MinuteInterval, ...],
    work_minutes: int,
) -> Generator[Any, Any, tuple[int, int]]:
    remaining = work_minutes
    actual_start: int | None = None
    for interval in availability:
        now = int(environment.now)
        if interval.end <= now:
            continue
        if now < interval.start:
            yield environment.timeout(interval.start - now)
            now = interval.start
        if actual_start is None:
            actual_start = now
        available = interval.end - now
        consumed = min(available, remaining)
        yield environment.timeout(consumed)
        remaining -= consumed
        if remaining == 0:
            return actual_start, int(environment.now)
    raise SimulationExecutionError(
        "SIMULATION_CALENDAR_EXHAUSTED",
        "Sampled work cannot complete inside the supplied resource calendars.",
    )


def _run_replication(request: SimulationRequest, replication: int) -> SimulationReplication:
    import simpy

    started = time.perf_counter()
    seeds = replication_seeds(request.configuration.base_seed, replication)
    environment = simpy.Environment()
    machine_resources = {
        item.id: simpy.Resource(environment, capacity=1) for item in request.problem.machines
    }
    worker_resources = {
        item.id: simpy.Resource(environment, capacity=1) for item in request.problem.workers
    }
    machine_calendars, worker_calendars, material_ready = _resource_calendars(request)
    operations = {
        operation.id: (order, operation)
        for order in request.problem.orders
        for operation in order.operations
    }
    planned = {item.operation_id: item for item in request.schedule.assignments}
    predecessor: dict[str, str | None] = {}
    for order in request.problem.orders:
        ordered = sorted(order.operations, key=lambda item: item.sequence_no)
        for index, operation in enumerate(ordered):
            predecessor[operation.id] = ordered[index - 1].id if index else None
    completed = {operation_id: environment.event() for operation_id in operations}
    results: dict[str, SimulatedOperation] = {}

    def execute(operation_id: str) -> Generator[Any, Any, None]:
        order, _operation = operations[operation_id]
        assignment = planned[operation_id]
        prior = predecessor[operation_id]
        if prior is not None:
            yield completed[prior]
        release = max(
            order.release_minute,
            material_ready[order.id],
            assignment.start,
        )
        if environment.now < release:
            yield environment.timeout(release - environment.now)
        ready_time = int(environment.now)
        with machine_resources[assignment.machine_id].request() as machine_request:
            yield machine_request
            with worker_resources[assignment.worker_id].request() as worker_request:
                yield worker_request
                acquired_time = int(environment.now)
                common_availability = intersect_intervals(
                    machine_calendars[assignment.machine_id],
                    worker_calendars[assignment.worker_id],
                )
                sampled_processing = sample_processing_minutes(
                    assignment.processing_minutes,
                    request.configuration,
                    random.Random(derive_seed(seeds.processing_seed, 0, assignment.operation_id)),
                )
                actual_start, first_end = yield from _perform_work(
                    environment,
                    common_availability,
                    assignment.setup_minutes + sampled_processing,
                )
                rework_minutes = sample_rework_minutes(
                    assignment.processing_minutes,
                    request.configuration,
                    random.Random(derive_seed(seeds.rework_seed, 0, assignment.operation_id)),
                )
                actual_end = first_end
                if rework_minutes:
                    _, actual_end = yield from _perform_work(
                        environment,
                        common_availability,
                        rework_minutes,
                    )
                total_work = assignment.setup_minutes + sampled_processing + rework_minutes
                results[operation_id] = SimulatedOperation(
                    operation_id=operation_id,
                    machine_id=assignment.machine_id,
                    worker_id=assignment.worker_id,
                    planned_start=assignment.start,
                    planned_end=assignment.end,
                    actual_start=actual_start,
                    actual_end=actual_end,
                    resource_wait_minutes=acquired_time - ready_time,
                    calendar_delay_minutes=actual_end - acquired_time - total_work,
                    setup_minutes=assignment.setup_minutes,
                    sampled_processing_minutes=sampled_processing,
                    rework_count=int(rework_minutes > 0),
                    rework_minutes=rework_minutes,
                )
        completed[operation_id].succeed(actual_end)

    for assignment in sorted(
        request.schedule.assignments,
        key=lambda item: (item.start, item.end, item.operation_id),
    ):
        environment.process(execute(assignment.operation_id))
    environment.run()
    ordered_results = tuple(
        sorted(
            results.values(),
            key=lambda item: (item.actual_start, item.actual_end, item.operation_id),
        )
    )
    actual_assignments = tuple(
        ScheduledAssignment(
            operation_id=item.operation_id,
            machine_id=item.machine_id,
            worker_id=item.worker_id,
            start=item.actual_start,
            end=item.actual_end,
            setup_minutes=item.setup_minutes,
            processing_minutes=item.sampled_processing_minutes + item.rework_minutes,
        )
        for item in ordered_results
    )
    metrics = calculate_schedule_metrics(request.problem, actual_assignments)
    return SimulationReplication(
        replication=replication,
        seed=seeds.replication_seed,
        processing_seed=seeds.processing_seed,
        rework_seed=seeds.rework_seed,
        breakdown_seed=seeds.breakdown_seed,
        operations=ordered_results,
        metrics=metrics,
        runtime_milliseconds=max(0, round((time.perf_counter() - started) * 1_000)),
    )


def _metric_value(metrics: ScheduleMetrics, attribute: str) -> int:
    value = getattr(metrics, attribute)
    if not isinstance(value, int):
        raise TypeError(f"Simulation summary field {attribute} must be an integer.")
    return value


def run_simulation(request: SimulationRequest) -> SimulationResult:
    _validate_request(request)
    replications = tuple(
        _run_replication(request, index) for index in range(request.configuration.replications)
    )
    summaries = {
        name: summarize([_metric_value(item.metrics, attribute) for item in replications])
        for name, attribute in SUMMARY_FIELDS.items()
    }
    planned_metrics = request.schedule.metrics
    comparisons = {}
    for name, attribute in SUMMARY_FIELDS.items():
        planned = float(_metric_value(planned_metrics, attribute))
        summary = summaries[name]
        difference = summary.mean - planned
        comparisons[name] = PlannedSimulationComparison(
            planned_value=planned,
            simulated_mean=summary.mean,
            absolute_difference=difference,
            percentage_difference=(difference * 100 / planned if planned else None),
            confidence_interval_95_low=summary.confidence_interval_95_low,
            confidence_interval_95_high=summary.confidence_interval_95_high,
        )
    warnings = (
        (
            ScheduleDiagnostic(
                code="CONFIDENCE_INTERVAL_UNAVAILABLE",
                message="One replication cannot estimate a confidence interval for the mean.",
            ),
        )
        if len(replications) == 1
        else ()
    )
    details = replications if request.include_replication_details else ()
    return SimulationResult(
        scenario_name=request.scenario_name,
        base_seed=request.configuration.base_seed,
        replication_count=len(replications),
        seed_derivation=SEED_DERIVATION,
        engine_version=package_version("simpy"),
        execution_policy=request.configuration.execution_policy,
        assumptions=(
            "Setup duration is deterministic.",
            "Machine and worker remain associated while calendar or fixed downtime extends work.",
            "Processing, rework and future breakdown streams use separate per-operation seeds.",
            "Costs are modelled estimates in integer paise, not audited accounting values.",
        ),
        planned_metrics=planned_metrics,
        summaries=summaries,
        planned_comparisons=comparisons,
        replications=details,
        warnings=warnings,
    )
