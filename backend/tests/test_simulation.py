from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from app.domain.enums import DisruptionType, ProcessingDistribution, ScheduleAlgorithm
from app.domain.models import (
    Disruption,
    SchedulingProblem,
    SimulationConfiguration,
    SimulationRequest,
)
from app.scheduling.baselines import schedule_baseline
from app.simulation.engine import SimulationExecutionError, run_simulation
from app.simulation.sampling import (
    replication_seeds,
    sample_processing_minutes,
)
from app.simulation.statistics import summarize

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "analytical"


def load_problem(name: str) -> SchedulingProblem:
    document = json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))
    return SchedulingProblem.model_validate(document["problem"])


def simulation_request(
    problem: SchedulingProblem,
    configuration: SimulationConfiguration,
    *,
    include_details: bool = True,
) -> SimulationRequest:
    schedule = schedule_baseline(problem, ScheduleAlgorithm.EDD)
    return SimulationRequest(
        scenario_name="analytical simulation",
        problem=problem,
        schedule=schedule,
        configuration=configuration,
        include_replication_details=include_details,
    )


def test_deterministic_simulation_matches_uncontended_plan_exactly() -> None:
    problem = load_problem("01_single_operation.json")
    request = simulation_request(problem, SimulationConfiguration(replications=1))

    result = run_simulation(request)

    replication = result.replications[0]
    operation = replication.operations[0]
    planned = request.schedule.assignments[0]
    assert (operation.actual_start, operation.actual_end) == (planned.start, planned.end)
    assert replication.metrics == request.schedule.metrics
    assert result.summaries["makespanMinutes"].mean == planned.end
    assert result.summaries["makespanMinutes"].confidence_interval_95_low is None
    assert result.warnings[0].code == "CONFIDENCE_INTERVAL_UNAVAILABLE"


def test_seeded_triangular_simulation_is_reproducible_with_paired_operation_streams() -> None:
    problem = load_problem("02_precedence.json")
    configuration = SimulationConfiguration(
        processing_distribution=ProcessingDistribution.TRIANGULAR,
        replications=5,
        base_seed=42,
    )
    request = simulation_request(problem, configuration)

    first = run_simulation(request)
    second = run_simulation(request)

    assert first.summaries == second.summaries
    assert [item.seed for item in first.replications] == [item.seed for item in second.replications]
    assert [item.operations for item in first.replications] == [
        item.operations for item in second.replications
    ]
    assert replication_seeds(42, 3) == replication_seeds(42, 3)
    assert replication_seeds(42, 3) != replication_seeds(43, 3)


def test_processing_samplers_respect_bounds_and_positive_lognormal_support() -> None:
    triangular = SimulationConfiguration(
        processing_distribution=ProcessingDistribution.TRIANGULAR,
        triangular_min_factor_bp=8_000,
        triangular_mode_factor_bp=10_000,
        triangular_max_factor_bp=13_000,
    )
    lognormal = SimulationConfiguration(
        processing_distribution=ProcessingDistribution.LOGNORMAL,
        processing_cv_bp=2_000,
    )

    triangular_values = [
        sample_processing_minutes(100, triangular, random.Random(seed)) for seed in range(100)
    ]
    lognormal_values = [
        sample_processing_minutes(100, lognormal, random.Random(seed)) for seed in range(100)
    ]

    assert min(triangular_values) >= 80
    assert max(triangular_values) <= 130
    assert all(item > 0 for item in lognormal_values)
    assert len(set(lognormal_values)) > 1


def test_fixed_breakdown_extends_end_and_reports_calendar_delay() -> None:
    problem = load_problem("01_single_operation.json")
    breakdown = Disruption(
        id="breakdown-1",
        type=DisruptionType.MACHINE_BREAKDOWN,
        machine_id="machine-1",
        start_minute=30,
        end_minute=90,
    )
    request = simulation_request(
        problem,
        SimulationConfiguration(fixed_disruptions=(breakdown,)),
    )

    result = run_simulation(request)

    operation = result.replications[0].operations[0]
    assert operation.actual_end == 120
    assert operation.actual_end >= operation.planned_end
    assert operation.calendar_delay_minutes == 60


def test_out_of_horizon_disruption_uses_the_machine_business_code() -> None:
    problem = load_problem("01_single_operation.json")
    breakdown = Disruption(
        id="internal-disruption-id",
        type=DisruptionType.MACHINE_BREAKDOWN,
        machine_id="machine-1",
        start_minute=481,
        end_minute=490,
    )
    request = simulation_request(
        problem,
        SimulationConfiguration(fixed_disruptions=(breakdown,)),
    )

    with pytest.raises(SimulationExecutionError) as captured:
        run_simulation(request)

    assert captured.value.code == "SIMULATION_DISRUPTION_OUTSIDE_HORIZON"
    assert "machine M-01" in str(captured.value)
    assert "internal-disruption-id" not in str(captured.value)


def test_fixed_material_delay_is_enforced() -> None:
    problem = load_problem("01_single_operation.json")
    material = Disruption(
        id="material-1",
        type=DisruptionType.MATERIAL_DELAY,
        order_id="order-1",
        start_minute=90,
        new_material_ready_minute=90,
    )
    request = simulation_request(
        problem,
        SimulationConfiguration(fixed_disruptions=(material,)),
    )

    result = run_simulation(request)

    operation = result.replications[0].operations[0]
    assert (operation.actual_start, operation.actual_end) == (90, 150)


def test_rework_increases_completion_on_same_resources() -> None:
    problem = load_problem("01_single_operation.json")
    request = simulation_request(
        problem,
        SimulationConfiguration(
            rework_probability_bp=10_000,
            rework_duration_factor_bp=5_000,
        ),
    )

    result = run_simulation(request)

    operation = result.replications[0].operations[0]
    assert operation.rework_count == 1
    assert operation.rework_minutes == 25
    assert operation.actual_end == 85


def test_variation_respects_physical_resource_queueing() -> None:
    problem = load_problem("03_machine_competition.json")
    request = simulation_request(
        problem,
        SimulationConfiguration(
            processing_distribution=ProcessingDistribution.TRIANGULAR,
            triangular_min_factor_bp=13_000,
            triangular_mode_factor_bp=13_000,
            triangular_max_factor_bp=13_000,
        ),
    )

    result = run_simulation(request)

    first, second = result.replications[0].operations
    assert first.actual_end <= second.actual_start
    assert second.resource_wait_minutes == 15


def test_student_t_summary_and_hidden_details_are_explicit() -> None:
    summary = summarize([1, 2, 3, 4, 5])
    assert summary.count == 5
    assert summary.mean == 3
    assert summary.standard_deviation == pytest.approx(1.58113883)
    assert summary.confidence_interval_95_low == pytest.approx(1.0368, abs=0.001)
    assert summary.confidence_interval_95_high == pytest.approx(4.9632, abs=0.001)

    problem = load_problem("01_single_operation.json")
    result = run_simulation(
        simulation_request(
            problem,
            SimulationConfiguration(replications=2),
            include_details=False,
        )
    )
    assert result.replication_count == 2
    assert result.replications == ()
    assert result.summaries["makespanMinutes"].count == 2
