from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.enums import AvailabilityKind, ObjectiveMode, ScheduleAlgorithm
from app.domain.models import (
    AvailabilityInterval,
    Machine,
    Objective,
    ObjectiveWeights,
    ScheduledAssignment,
    SchedulingProblem,
    Worker,
)
from app.scheduling.baselines import InternalSolutionValidationError
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.objective import COMPONENTS, build_objective_plan
from app.scheduling.optimization.solver import optimize_schedule
from app.scheduling.result_validation import ResultIssue
from app.scheduling.validation import validate_problem

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "analytical"


def load_problem(name: str) -> SchedulingProblem:
    document = json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))
    problem = SchedulingProblem.model_validate(document["problem"])
    return problem.model_copy(update={"algorithm": ScheduleAlgorithm.CP_SAT})


@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (ObjectiveMode.DELIVERY_FIRST, (45, 25, 10, 5, 5, 5, 5)),
        (ObjectiveMode.HUMAN_FIRST, (20, 10, 5, 25, 20, 15, 5)),
        (ObjectiveMode.COST_FIRST, (25, 10, 20, 20, 5, 5, 15)),
        (ObjectiveMode.BALANCED, (30, 15, 10, 15, 10, 10, 10)),
        (ObjectiveMode.RECOVERY, (25, 10, 5, 10, 5, 5, 40)),
    ],
)
def test_objective_modes_apply_documented_default_weights(
    mode: ObjectiveMode,
    expected: tuple[int, ...],
) -> None:
    objective = Objective.model_validate({"mode": mode})

    assert tuple(objective.weights.model_dump().values()) == expected


def test_custom_objective_requires_explicit_weights() -> None:
    with pytest.raises(ValidationError, match="requires explicit weights"):
        Objective.model_validate({"mode": ObjectiveMode.CUSTOM})

    with pytest.raises(ValidationError, match="sum to 100"):
        ObjectiveWeights(weighted_tardiness=31)


def test_metrics_separate_overtime_proxy_from_exact_overlap_and_calculate_costs() -> None:
    problem = load_problem("10_risk_exposure.json")
    worker = problem.workers[0].model_copy(
        update={
            "availability": (
                AvailabilityInterval(start=0, end=30, kind=AvailabilityKind.REGULAR),
                AvailabilityInterval(start=30, end=60, kind=AvailabilityKind.OVERTIME),
            ),
            "regular_capacity_minutes": 50,
            "max_overtime_minutes": 10,
        }
    )
    problem = problem.model_copy(update={"workers": (worker,)})
    assignment = ScheduledAssignment(
        operation_id="operation-1",
        machine_id="machine-1",
        worker_id="worker-1",
        start=0,
        end=60,
        setup_minutes=10,
        processing_minutes=50,
    )

    metrics = calculate_schedule_metrics(problem, (assignment,))

    assert metrics.worker_overtime_proxy_minutes == {"worker-1": 10}
    assert metrics.worker_exact_overtime_minutes == {"worker-1": 30}
    assert metrics.total_overtime_proxy_minutes == 10
    assert metrics.total_exact_overtime_minutes == 30
    assert metrics.worker_exposure_index == {"worker-1": 300}
    assert metrics.worker_exposure_excess == {"worker-1": 240}
    assert metrics.regular_labour_cost_paise == 15_000
    assert metrics.overtime_labour_cost_paise == 22_500
    assert metrics.machine_cost_paise == 60_000
    assert metrics.delay_cost_paise == 0
    assert metrics.total_estimated_cost_paise == 97_500

    optimized = optimize_schedule(problem)
    overtime_diagnostic = next(
        item for item in optimized.diagnostics if item.code == "OVERTIME_MEASURES_DIFFER"
    )
    assert overtime_diagnostic.details == {
        "overtimeProxyMinutes": 10,
        "exactOvertimeMinutes": 30,
    }


def test_cost_components_round_half_up_to_integer_paise() -> None:
    problem = load_problem("01_single_operation.json")
    operation = problem.orders[0].operations[0]
    option = operation.machine_options[0].model_copy(
        update={"setup_minutes": 10, "processing_minutes": 20}
    )
    order = problem.orders[0].model_copy(
        update={"operations": (operation.model_copy(update={"machine_options": (option,)}),)}
    )
    worker = problem.workers[0].model_copy(update={"hourly_cost_paise": 1})
    machine = problem.machines[0].model_copy(update={"hourly_cost_paise": 1})
    problem = problem.model_copy(
        update={"orders": (order,), "workers": (worker,), "machines": (machine,)}
    )
    assignment = ScheduledAssignment(
        operation_id=operation.id,
        machine_id=machine.id,
        worker_id=worker.id,
        start=0,
        end=30,
        setup_minutes=10,
        processing_minutes=20,
    )

    metrics = calculate_schedule_metrics(problem, (assignment,))

    assert metrics.regular_labour_cost_paise == 1
    assert metrics.machine_cost_paise == 1
    assert metrics.total_estimated_cost_paise == 2


def test_workload_range_and_coefficient_of_variation_match_manual_fixture() -> None:
    problem = load_problem("09_balanced_load.json")
    assignment = ScheduledAssignment(
        operation_id="operation-1",
        machine_id="machine-1",
        worker_id="worker-1",
        start=0,
        end=60,
        setup_minutes=10,
        processing_minutes=50,
    )

    metrics = calculate_schedule_metrics(problem, (assignment,))

    assert metrics.worker_utilization_bp == {"worker-1": 1_250, "worker-2": 0}
    assert metrics.workload_range_bp == 1_250
    assert metrics.workload_cv_bp == 10_000


def _tradeoff_problem(mode: ObjectiveMode) -> SchedulingProblem:
    problem = load_problem("03_machine_competition.json")
    machine_1 = problem.machines[0].model_copy(
        update={
            "availability": (AvailabilityInterval(start=0, end=300, kind=AvailabilityKind.REGULAR),)
        }
    )
    machine_2 = Machine(
        id="machine-2",
        code="M-02",
        hourly_cost_paise=machine_1.hourly_cost_paise,
        availability=machine_1.availability,
    )
    worker_1 = problem.workers[0].model_copy(
        update={
            "availability": machine_1.availability,
            "regular_capacity_minutes": 300,
            "risk_exposure_limit": 1_000,
        }
    )
    worker_2 = Worker(
        id="worker-2",
        code="W-02",
        skills=worker_1.skills,
        certifications=worker_1.certifications,
        hourly_cost_paise=worker_1.hourly_cost_paise,
        regular_capacity_minutes=180,
        max_overtime_minutes=0,
        risk_exposure_limit=1_000,
        availability=(AvailabilityInterval(start=120, end=300, kind=AvailabilityKind.REGULAR),),
    )
    first_order, second_order = problem.orders
    second_operation = second_order.operations[0]
    second_option = second_operation.machine_options[0].model_copy(
        update={"machine_id": machine_2.id}
    )
    second_order = second_order.model_copy(
        update={
            "due_minute": 300,
            "operations": (
                second_operation.model_copy(update={"machine_options": (second_option,)}),
            ),
        }
    )
    metadata = problem.metadata.model_copy(update={"horizon_minutes": 300})
    return problem.model_copy(
        update={
            "metadata": metadata,
            "machines": (machine_1, machine_2),
            "workers": (worker_1, worker_2),
            "orders": (first_order, second_order),
            "objective": Objective.model_validate({"mode": mode}),
        }
    )


def test_objective_mode_can_change_assignment_on_designed_tradeoff_fixture() -> None:
    delivery = optimize_schedule(_tradeoff_problem(ObjectiveMode.DELIVERY_FIRST))
    human = optimize_schedule(_tradeoff_problem(ObjectiveMode.HUMAN_FIRST))
    cost = optimize_schedule(_tradeoff_problem(ObjectiveMode.COST_FIRST))
    balanced = optimize_schedule(_tradeoff_problem(ObjectiveMode.BALANCED))

    assert {item.worker_id for item in delivery.assignments} == {"worker-1"}
    assert {item.worker_id for item in human.assignments} == {"worker-1", "worker-2"}
    assert {item.worker_id for item in cost.assignments} == {"worker-1"}
    assert {item.worker_id for item in balanced.assignments} == {"worker-1"}
    assert delivery.metrics.makespan_minutes < human.metrics.makespan_minutes
    assert delivery.metrics.workload_range_bp > human.metrics.workload_range_bp
    assert cost.metrics.makespan_minutes == delivery.metrics.makespan_minutes
    assert balanced.metrics.workload_range_bp == delivery.metrics.workload_range_bp


def test_optimizer_returns_complete_reproducible_objective_provenance() -> None:
    problem = load_problem("10_risk_exposure.json")
    result = optimize_schedule(problem)
    repeated = optimize_schedule(problem)

    assert result.objective_provenance is not None
    assert repeated.objective_provenance == result.objective_provenance
    provenance = result.objective_provenance
    assert set(provenance.raw_components) == set(COMPONENTS)
    assert sum(provenance.effective_weights.values()) == 100
    assert provenance.effective_weights["scheduleInstability"] == 0
    assert provenance.scale_source == "SAME_SNAPSHOT_EDD_BASELINE"
    assert provenance.scales["weightedTardiness"] > 1
    assert provenance.raw_components["exposureExcess"] == 240
    assert provenance.total_weighted_objective == sum(provenance.weighted_contributions.values())
    assert provenance.weighted_contributions == {
        component: provenance.coefficients[component] * provenance.raw_components[component]
        for component in COMPONENTS
    }
    assert result.solver is not None
    assert result.solver.objective_value == provenance.total_weighted_objective
    assert "not medical" in provenance.metric_definitions["exposureExcess"].description


def test_objective_scaling_records_theoretical_fallback_when_edd_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    problem = load_problem("01_single_operation.json")

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise InternalSolutionValidationError(
            (ResultIssue("NO_BASELINE_SLOT", "No EDD slot exists for normalization."),)
        )

    monkeypatch.setattr("app.scheduling.objective.schedule_baseline", unavailable)

    plan = build_objective_plan(validate_problem(problem))

    assert plan.scale_source == "THEORETICAL_EDD_BASELINE_UNAVAILABLE"
    assert all(plan.scales[component] >= 1 for component in COMPONENTS)
