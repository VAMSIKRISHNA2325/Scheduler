"""Transparent objective weights, scales, integer coefficients and provenance."""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.enums import ScheduleAlgorithm, ScheduleStatus
from app.domain.models import (
    MetricDefinition,
    ObjectiveProvenance,
    SchedulingProblem,
)
from app.scheduling.baselines import InternalSolutionValidationError, schedule_baseline
from app.scheduling.limits import CP_SAT_SAFE_INTEGER_LIMIT
from app.scheduling.validation import ValidatedProblem

COMPONENTS = (
    "weightedTardiness",
    "makespan",
    "setup",
    "overtimeProxy",
    "workloadRange",
    "exposureExcess",
    "scheduleInstability",
)
DEFAULT_PRECISION = 1_000_000


class ObjectiveConfigurationError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ObjectivePlan:
    mode: str
    precision: int
    scale_source: str
    effective_weights: dict[str, int]
    scales: dict[str, int]
    coefficients: dict[str, int]
    upper_bounds: dict[str, int]


def _component_weights(problem: SchedulingProblem) -> dict[str, int]:
    weights = problem.objective.weights
    return {
        "weightedTardiness": weights.weighted_tardiness,
        "makespan": weights.makespan,
        "setup": weights.setup,
        "overtimeProxy": weights.overtime,
        "workloadRange": weights.workload_imbalance,
        "exposureExcess": weights.risk_exposure_excess,
        "scheduleInstability": weights.schedule_instability,
    }


def _normalized_weights(problem: SchedulingProblem) -> dict[str, int]:
    raw = _component_weights(problem)
    active = tuple(
        component
        for component in COMPONENTS
        if component != "scheduleInstability" or problem.previous_schedule is not None
    )
    total = sum(raw[component] for component in active)
    if total <= 0:
        raise ObjectiveConfigurationError("The objective has no active positive-weight component.")
    floors = {
        component: raw[component] * 100 // total if component in active else 0
        for component in COMPONENTS
    }
    remainder = 100 - sum(floors.values())
    ranked = sorted(
        active,
        key=lambda component: (
            -(raw[component] * 100 % total),
            COMPONENTS.index(component),
        ),
    )
    for component in ranked[:remainder]:
        floors[component] += 1
    return floors


def _upper_bounds(validated: ValidatedProblem) -> dict[str, int]:
    problem = validated.problem
    horizon = problem.metadata.horizon_minutes
    weighted_tardiness = sum(
        max(0, horizon - order.due_minute) * problem.objective.priority_weights[order.priority]
        for order in problem.orders
    )
    setup = sum(
        max(candidate.setup for candidate in candidates)
        for candidates in validated.candidates_by_operation.values()
    )
    exposure = sum(
        max(candidate.duration for candidate in validated.candidates_by_operation[operation.id])
        * operation.risk_score
        for order in problem.orders
        for operation in order.operations
    )
    penalties = problem.objective.stability_penalties
    stability_per_operation = (
        penalties.machine_change
        + penalties.worker_change
        + horizon * penalties.start_shift_per_minute
        + penalties.unaffected_operation_change
    )
    return {
        "weightedTardiness": weighted_tardiness,
        "makespan": horizon,
        "setup": setup,
        "overtimeProxy": sum(worker.max_overtime_minutes for worker in problem.workers),
        "workloadRange": 10_000,
        "exposureExcess": exposure,
        "scheduleInstability": validated.operation_count * stability_per_operation,
    }


def _scales(validated: ValidatedProblem) -> tuple[dict[str, int], str]:
    problem = validated.problem
    try:
        baseline = schedule_baseline(problem, ScheduleAlgorithm.EDD)
    except InternalSolutionValidationError:
        upper = _upper_bounds(validated)
        return (
            {component: max(1, upper[component]) for component in COMPONENTS},
            "THEORETICAL_EDD_BASELINE_UNAVAILABLE",
        )
    if baseline.status == ScheduleStatus.FEASIBLE:
        metrics = baseline.metrics
        theoretical = _upper_bounds(validated)
        return (
            {
                "weightedTardiness": max(
                    1,
                    metrics.weighted_tardiness or theoretical["weightedTardiness"],
                ),
                "makespan": max(
                    1,
                    metrics.makespan_minutes or theoretical["makespan"],
                ),
                "setup": max(
                    1,
                    metrics.total_setup_minutes or theoretical["setup"],
                ),
                "overtimeProxy": max(
                    1, sum(worker.max_overtime_minutes for worker in problem.workers)
                ),
                "workloadRange": 10_000,
                "exposureExcess": max(
                    1, sum(worker.risk_exposure_limit for worker in problem.workers)
                ),
                "scheduleInstability": max(1, validated.operation_count * 1_000),
            },
            "SAME_SNAPSHOT_EDD_BASELINE",
        )
    upper = _upper_bounds(validated)
    return ({component: max(1, upper[component]) for component in COMPONENTS}, "THEORETICAL")


def build_objective_plan(validated: ValidatedProblem) -> ObjectivePlan:
    weights = _normalized_weights(validated.problem)
    scales, source = _scales(validated)
    upper_bounds = _upper_bounds(validated)
    precision = DEFAULT_PRECISION
    while True:
        coefficients = {
            component: (
                max(
                    1,
                    (weights[component] * precision * 2 + scales[component])
                    // (2 * scales[component]),
                )
                if weights[component] > 0
                else 0
            )
            for component in COMPONENTS
        }
        maximum_contribution = sum(
            coefficients[component] * upper_bounds[component] for component in COMPONENTS
        )
        if maximum_contribution <= CP_SAT_SAFE_INTEGER_LIMIT:
            break
        if precision == 1:
            raise ObjectiveConfigurationError(
                "The scaled objective exceeds the safe CP-SAT integer range."
            )
        precision = max(1, precision // 10)
    return ObjectivePlan(
        mode=validated.problem.objective.mode.value,
        precision=precision,
        scale_source=source,
        effective_weights=weights,
        scales=scales,
        coefficients=coefficients,
        upper_bounds=upper_bounds,
    )


def metric_definitions() -> dict[str, MetricDefinition]:
    return {
        "weightedTardiness": MetricDefinition(
            description="Order tardiness multiplied by configured priority weights.",
            unit="priority-weighted minute",
        ),
        "makespan": MetricDefinition(
            description="Maximum operation end offset from planning start.",
            unit="minute",
        ),
        "setup": MetricDefinition(
            description="Selected fixed setup duration.",
            unit="minute",
        ),
        "overtimeProxy": MetricDefinition(
            description=(
                "Assigned worker load above regular capacity; distinct from calendar overtime."
            ),
            unit="minute",
        ),
        "workloadRange": MetricDefinition(
            description="Maximum minus minimum active-worker utilization.",
            unit="basis point",
        ),
        "exposureExcess": MetricDefinition(
            description=(
                "Scheduling exposure index above configured worker thresholds; not medical."
            ),
            unit="exposure-index point",
        ),
        "scheduleInstability": MetricDefinition(
            description="Weighted changes from a prior schedule; implemented by recovery models.",
            unit="stability point",
        ),
        "exactOvertime": MetricDefinition(
            description="Assignment overlap with OVERTIME-classified calendar segments.",
            unit="minute",
        ),
        "workerUtilization": MetricDefinition(
            description="Assigned load divided by available calendar minutes.",
            unit="basis point",
        ),
        "workloadCv": MetricDefinition(
            description="Population coefficient of variation of active-worker utilization.",
            unit="basis point",
        ),
        "exposureIndex": MetricDefinition(
            description="Duration multiplied by operation risk category; not medical.",
            unit="exposure-index point",
        ),
        "regularLabourCost": MetricDefinition(
            description="Modelled regular minutes at configured worker rates and multiplier.",
            unit="paise",
        ),
        "overtimeLabourCost": MetricDefinition(
            description="Modelled exact overtime minutes at worker rates and multiplier.",
            unit="paise",
        ),
        "machineCost": MetricDefinition(
            description="Modelled machine busy minutes at configured machine rates.",
            unit="paise",
        ),
        "delayCost": MetricDefinition(
            description="Order tardiness multiplied by configured per-minute penalty.",
            unit="paise",
        ),
        "estimatedCost": MetricDefinition(
            description="Rounded regular labour, overtime labour, machine and delay cost estimate.",
            unit="paise",
        ),
    }


def build_objective_provenance(
    plan: ObjectivePlan,
    raw_components: dict[str, int],
) -> ObjectiveProvenance:
    contributions = {
        component: plan.coefficients[component] * raw_components[component]
        for component in COMPONENTS
    }
    return ObjectiveProvenance(
        mode=plan.mode,
        precision=plan.precision,
        scale_source=plan.scale_source,
        effective_weights=plan.effective_weights,
        scales=plan.scales,
        coefficients=plan.coefficients,
        raw_components=raw_components,
        weighted_contributions=contributions,
        total_weighted_objective=sum(contributions.values()),
        metric_definitions=metric_definitions(),
    )
