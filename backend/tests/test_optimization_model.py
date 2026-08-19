from __future__ import annotations

import json
from pathlib import Path

import pytest
from ortools.sat.python import cp_model

from app.domain.enums import ScheduleAlgorithm, ScheduleStatus
from app.domain.models import SchedulingProblem
from app.scheduling.optimization.builder import (
    CP_SAT_SAFE_INTEGER_LIMIT,
    ModelOverflowError,
    build_model,
    estimate_objective_upper_bound,
)
from app.scheduling.optimization.solver import (
    UnsupportedOptimizationAlgorithm,
    UnsupportedOptimizationDisruption,
    map_cp_sat_status,
    optimize_schedule,
)
from app.scheduling.result_validation import validate_schedule_result
from app.scheduling.target_fixture import build_target_problem
from app.scheduling.validation import ProblemValidationError, validate_problem

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "analytical"


def load_problem(name: str) -> SchedulingProblem:
    document = json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))
    problem = SchedulingProblem.model_validate(document["problem"])
    return problem.model_copy(update={"algorithm": ScheduleAlgorithm.CP_SAT})


def test_optimization_accepts_the_default_human_centric_algorithm() -> None:
    """`load_problem` above overrides algorithm to CP_SAT, masking this path: production
    schedule runs default to HUMAN_CENTRIC_OPTIMIZED and orchestration routes it here too."""
    document = json.loads((FIXTURE_ROOT / "01_single_operation.json").read_text(encoding="utf-8"))
    problem = SchedulingProblem.model_validate(document["problem"])
    assert problem.algorithm == ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED

    result = optimize_schedule(problem)

    assert result.status in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}


def test_optimization_optional_candidates_exactly_one_and_metadata() -> None:
    problem = load_problem("04_alternative_machines.json")
    validated = validate_problem(problem)
    artifacts = build_model(validated)

    assert len(artifacts.operation_variables["operation-1"].presence) == 2

    result = optimize_schedule(problem)

    assert result.status == ScheduleStatus.OPTIMAL
    assert len(result.assignments) == 1
    assert result.assignments[0].machine_id == "machine-2"
    assert result.solver is not None
    assert result.solver.raw_status == "OPTIMAL"
    assert result.solver.candidate_count == 2
    assert result.solver.objective_value is not None
    assert result.solver.best_objective_bound == result.solver.objective_value
    assert result.solver.relative_gap == 0
    assert validate_schedule_result(problem, result) == ()


@pytest.mark.parametrize(
    "name",
    [
        "01_single_operation.json",
        "02_precedence.json",
        "03_machine_competition.json",
        "04_alternative_machines.json",
        "05_unqualified_worker.json",
        "06_calendar_break.json",
        "07_due_date_tardiness.json",
        "08_overtime_limit.json",
        "09_balanced_load.json",
        "10_risk_exposure.json",
        "11_frozen_operation.json",
        "17_time_limit_status.json",
        "18_corrupted_result.json",
    ],
)
def test_optimization_analytical_fixtures_are_feasible_and_independently_validated(
    name: str,
) -> None:
    problem = load_problem(name)

    result = optimize_schedule(problem)

    assert result.status in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}
    assert len(result.assignments) == sum(len(order.operations) for order in problem.orders)
    assert validate_schedule_result(problem, result) == ()


def test_optimization_respects_precedence_resource_no_overlap_and_blocked_calendar() -> None:
    precedence_problem = load_problem("02_precedence.json")
    precedence = optimize_schedule(precedence_problem)
    by_operation = {item.operation_id: item for item in precedence.assignments}
    assert by_operation["operation-1"].end <= by_operation["operation-2"].start

    competition = optimize_schedule(load_problem("03_machine_competition.json"))
    ordered = sorted(competition.assignments, key=lambda item: item.start)
    assert ordered[0].end <= ordered[1].start

    break_problem = load_problem("06_calendar_break.json")
    delayed_order = break_problem.orders[0].model_copy(
        update={"release_minute": 100, "material_ready_minute": 100}
    )
    break_problem = break_problem.model_copy(update={"orders": (delayed_order,)})
    after_break = optimize_schedule(break_problem)
    assert (after_break.assignments[0].start, after_break.assignments[0].end) == (180, 240)


def test_optimization_preserves_frozen_assignment_exactly() -> None:
    problem = load_problem("11_frozen_operation.json")
    previous = problem.previous_schedule

    result = optimize_schedule(problem)

    assert previous is not None
    assert result.assignments[0].operation_id == previous.assignments[0].operation_id
    assert result.assignments[0].machine_id == previous.assignments[0].machine_id
    assert result.assignments[0].worker_id == previous.assignments[0].worker_id
    assert result.assignments[0].start == previous.assignments[0].start
    assert result.assignments[0].end == previous.assignments[0].end


def test_optimization_proves_worker_capacity_infeasible_without_fake_assignment() -> None:
    problem = load_problem("03_machine_competition.json")
    constrained_worker = problem.workers[0].model_copy(
        update={"regular_capacity_minutes": 60, "max_overtime_minutes": 0}
    )
    problem = problem.model_copy(update={"workers": (constrained_worker,)})

    result = optimize_schedule(problem)

    assert result.status == ScheduleStatus.INFEASIBLE
    assert result.assignments == ()
    assert len(result.unscheduled_operation_ids) == 2
    assert result.solver is not None
    assert result.solver.raw_status == "INFEASIBLE"


def test_optimization_rejects_no_candidate_and_defers_disruption_workflow() -> None:
    with pytest.raises(ProblemValidationError):
        optimize_schedule(load_problem("16_no_candidate.json"))

    for name in (
        "12_machine_breakdown_repair.json",
        "13_worker_absence_reschedule.json",
        "14_material_delay.json",
        "15_urgent_order.json",
    ):
        with pytest.raises(UnsupportedOptimizationDisruption):
            optimize_schedule(load_problem(name))


def test_optimization_rejects_baseline_only_algorithms() -> None:
    problem = load_problem("01_single_operation.json").model_copy(
        update={"algorithm": ScheduleAlgorithm.EDD}
    )

    with pytest.raises(UnsupportedOptimizationAlgorithm):
        optimize_schedule(problem)


def test_optimization_maps_every_cp_sat_status_truthfully() -> None:
    assert map_cp_sat_status(cp_model.OPTIMAL) == ScheduleStatus.OPTIMAL
    assert map_cp_sat_status(cp_model.FEASIBLE) == ScheduleStatus.FEASIBLE
    assert map_cp_sat_status(cp_model.INFEASIBLE) == ScheduleStatus.INFEASIBLE
    assert map_cp_sat_status(cp_model.MODEL_INVALID) == ScheduleStatus.MODEL_INVALID
    assert map_cp_sat_status(cp_model.UNKNOWN) == ScheduleStatus.TIME_LIMIT_NO_SOLUTION


def test_optimization_objective_bound_is_safe_and_overflow_guard_fails_closed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validated = validate_problem(load_problem("04_alternative_machines.json"))

    assert estimate_objective_upper_bound(validated) < CP_SAT_SAFE_INTEGER_LIMIT
    monkeypatch.setattr(
        "app.scheduling.optimization.builder.CP_SAT_SAFE_INTEGER_LIMIT",
        1,
    )
    with pytest.raises(ModelOverflowError):
        estimate_objective_upper_bound(validated)


def test_optimization_target_fixture_has_bounded_documented_shape() -> None:
    problem = build_target_problem(time_limit_seconds=1)
    validated = validate_problem(problem)

    assert validated.operation_count == 150
    assert validated.candidate_count == 300
    assert len(problem.machines) == 5
    assert len(problem.workers) == 10
    assert problem.solver.time_limit_seconds == 1
