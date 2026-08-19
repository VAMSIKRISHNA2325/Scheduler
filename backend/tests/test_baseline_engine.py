from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.domain.enums import ScheduleAlgorithm, ScheduleStatus
from app.domain.models import SchedulingProblem
from app.scheduling.baselines import schedule_baseline
from app.scheduling.result_validation import validate_schedule_result
from app.scheduling.validation import ProblemValidationError

FIXTURE_ROOT = Path(__file__).parent / "fixtures"


def load_problem(name: str) -> SchedulingProblem:
    document = json.loads((FIXTURE_ROOT / "analytical" / name).read_text(encoding="utf-8"))
    return SchedulingProblem.model_validate(document["problem"])


def test_each_dispatch_rule_has_its_documented_distinguishable_order() -> None:
    document = json.loads(
        (FIXTURE_ROOT / "baselines" / "dispatch_rule_ordering.json").read_text(encoding="utf-8")
    )
    problem = SchedulingProblem.model_validate(document["problem"])

    for algorithm_name, expected in document["expectedOperationOrder"].items():
        algorithm = ScheduleAlgorithm(algorithm_name)
        result = schedule_baseline(problem, algorithm)
        actual = [
            item.operation_id for item in sorted(result.assignments, key=lambda item: item.start)
        ]

        assert result.status == ScheduleStatus.FEASIBLE
        assert actual == expected
        assert validate_schedule_result(problem, result) == ()


@pytest.mark.parametrize(
    "algorithm",
    [
        ScheduleAlgorithm.FCFS,
        ScheduleAlgorithm.SPT,
        ScheduleAlgorithm.EDD,
        ScheduleAlgorithm.CRITICAL_RATIO,
    ],
)
def test_baseline_is_repeatable_and_satisfies_hard_constraints(
    algorithm: ScheduleAlgorithm,
) -> None:
    problem = load_problem("03_machine_competition.json")

    first = schedule_baseline(problem, algorithm)
    second = schedule_baseline(problem, algorithm)

    assert first == second
    assert first.status == ScheduleStatus.FEASIBLE
    assert validate_schedule_result(problem, first) == ()


def test_precedence_release_and_common_calendar_break_are_respected() -> None:
    precedence_problem = load_problem("02_precedence.json")
    precedence = schedule_baseline(precedence_problem, ScheduleAlgorithm.FCFS)
    first, second = precedence.assignments

    assert first.operation_id == "operation-1"
    assert second.operation_id == "operation-2"
    assert first.end <= second.start

    break_problem = load_problem("06_calendar_break.json")
    break_order = break_problem.orders[0].model_copy(
        update={"release_minute": 100, "material_ready_minute": 100}
    )
    break_problem = break_problem.model_copy(update={"orders": (break_order,)})
    after_break = schedule_baseline(break_problem, ScheduleAlgorithm.FCFS)

    assert (after_break.assignments[0].start, after_break.assignments[0].end) == (180, 240)


def test_alternative_machine_uses_earliest_stable_candidate() -> None:
    problem = load_problem("04_alternative_machines.json")

    result = schedule_baseline(problem, ScheduleAlgorithm.FCFS)

    assert result.assignments[0].machine_id == "machine-2"
    assert result.assignments[0].end == 45


def test_horizon_exhaustion_returns_structured_partial_non_feasible_result() -> None:
    problem = load_problem("03_machine_competition.json")
    metadata = problem.metadata.model_copy(update={"horizon_minutes": 90})
    machines = tuple(
        item.model_copy(
            update={
                "availability": tuple(
                    interval.model_copy(update={"end": min(interval.end, 90)})
                    for interval in item.availability
                )
            }
        )
        for item in problem.machines
    )
    workers = tuple(
        item.model_copy(
            update={
                "availability": tuple(
                    interval.model_copy(update={"end": min(interval.end, 90)})
                    for interval in item.availability
                )
            }
        )
        for item in problem.workers
    )
    constrained = problem.model_copy(
        update={"metadata": metadata, "machines": machines, "workers": workers}
    )

    result = schedule_baseline(constrained, ScheduleAlgorithm.FCFS)

    assert result.status == ScheduleStatus.INFEASIBLE
    assert len(result.assignments) == 1
    assert len(result.unscheduled_operation_ids) == 1
    assert result.diagnostics[0].code == "BASELINE_HORIZON_EXHAUSTED"


def test_no_candidate_is_rejected_before_scheduling() -> None:
    problem = load_problem("16_no_candidate.json")

    with pytest.raises(ProblemValidationError) as raised:
        schedule_baseline(problem, ScheduleAlgorithm.FCFS)

    assert raised.value.issues[0].code == "NO_FEASIBLE_MACHINE_WORKER_PAIR"


def test_baseline_metrics_match_manual_single_operation_calculation() -> None:
    problem = load_problem("07_due_date_tardiness.json")

    metrics = schedule_baseline(problem, ScheduleAlgorithm.FCFS).metrics

    assert metrics.makespan_minutes == 60
    assert metrics.total_setup_minutes == 10
    assert metrics.total_processing_minutes == 50
    assert metrics.total_tardiness_minutes == 30
    assert metrics.weighted_tardiness == 120
    assert metrics.machine_busy_minutes == {"machine-1": 60}
    assert metrics.worker_busy_minutes == {"worker-1": 60}
    assert metrics.machine_utilization_bp == {"machine-1": 1250}
    assert metrics.on_time_rate_bp == 0


def test_frozen_operation_is_preserved_exactly() -> None:
    problem = load_problem("11_frozen_operation.json")

    result = schedule_baseline(problem, ScheduleAlgorithm.FCFS)
    previous = problem.previous_schedule

    assert previous is not None
    assert result.assignments[0].model_dump(exclude={"model_config"}) == {
        "operation_id": previous.assignments[0].operation_id,
        "machine_id": previous.assignments[0].machine_id,
        "worker_id": previous.assignments[0].worker_id,
        "start": previous.assignments[0].start,
        "end": previous.assignments[0].end,
        "setup_minutes": previous.assignments[0].setup_minutes,
        "processing_minutes": previous.assignments[0].processing_minutes,
    }
