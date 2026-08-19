from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domain.enums import (
    DisruptionType,
    ExplanationReasonCode,
    InterruptionPolicy,
    ObjectiveMode,
    OperationExecutionStatus,
    RepairMode,
    ScheduleStatus,
)
from app.domain.models import (
    Disruption,
    Objective,
    PreviousAssignment,
    PreviousSchedule,
    RecoverySettings,
    ReschedulingRequest,
    SchedulingProblem,
)
from app.scheduling.recovery.classification import RecoveryValidationError
from app.scheduling.recovery.engine import compare_repair_strategies, reschedule

FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "analytical"


def load_problem(name: str) -> SchedulingProblem:
    document = json.loads((FIXTURE_ROOT / name).read_text(encoding="utf-8"))
    return SchedulingProblem.model_validate(document["problem"])


def request_for(problem: SchedulingProblem, mode: RepairMode) -> ReschedulingRequest:
    return ReschedulingRequest(
        problem=problem.model_copy(
            update={"objective": Objective.model_validate({"mode": ObjectiveMode.RECOVERY})}
        ),
        recovery=RecoverySettings(repair_mode=mode),
    )


def test_disruption_type_requires_its_resource_and_interval_fields() -> None:
    with pytest.raises(ValidationError, match="machineId and endMinute"):
        Disruption(
            id="invalid-breakdown",
            type=DisruptionType.MACHINE_BREAKDOWN,
            start_minute=30,
        )

    with pytest.raises(ValidationError, match="workerId and endMinute"):
        Disruption(
            id="invalid-absence",
            type=DisruptionType.WORKER_ABSENCE,
            start_minute=30,
            end_minute=60,
        )


def test_material_delay_cannot_move_readiness_earlier() -> None:
    problem = load_problem("14_material_delay.json")
    order = problem.orders[0].model_copy(update={"material_ready_minute": 100})
    problem = problem.model_copy(update={"orders": (order,)})

    with pytest.raises(RecoveryValidationError, match="cannot move readiness earlier"):
        reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))


def test_out_of_horizon_disruption_uses_the_machine_business_code() -> None:
    problem = load_problem("12_machine_breakdown_repair.json")
    disruption = problem.disruptions[0].model_copy(
        update={"id": "internal-disruption-id", "start_minute": 481, "end_minute": 490}
    )
    problem = problem.model_copy(update={"disruptions": (disruption,)})

    with pytest.raises(RecoveryValidationError) as captured:
        reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert captured.value.code == "DISRUPTION_OUTSIDE_HORIZON"
    assert "machine M-01" in str(captured.value)
    assert "internal-disruption-id" not in str(captured.value)


@pytest.mark.parametrize(
    ("fixture", "disruption_type", "resource_field", "reason"),
    [
        (
            "12_machine_breakdown_repair.json",
            DisruptionType.MACHINE_BREAKDOWN,
            "machine_id",
            ExplanationReasonCode.MACHINE_BREAKDOWN_AVOIDANCE,
        ),
        (
            "13_worker_absence_reschedule.json",
            DisruptionType.WORKER_ABSENCE,
            "worker_id",
            ExplanationReasonCode.WORKER_ABSENCE_AVOIDANCE,
        ),
    ],
)
def test_resource_disruption_blocks_exact_half_open_window(
    fixture: str,
    disruption_type: DisruptionType,
    resource_field: str,
    reason: ExplanationReasonCode,
) -> None:
    problem = load_problem(fixture)
    disruption = problem.disruptions[0].model_copy(
        update={
            "type": disruption_type,
            "start_minute": 30,
            "end_minute": 120,
            "interruption_policy": None,
        }
    )
    problem = problem.model_copy(update={"disruptions": (disruption,)})

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert result.schedule.status == ScheduleStatus.OPTIMAL
    assert result.schedule.assignments[0].start == 120
    assert result.preview.directly_affected_operation_ids == ("operation-1",)
    change = next(item for item in result.changes if item.operation_id == "operation-1")
    assert reason in change.reason_codes
    assert resource_field in {"machine_id", "worker_id"}


def test_touching_half_open_disruption_does_not_affect_source_interval() -> None:
    problem = load_problem("12_machine_breakdown_repair.json")

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert result.preview.directly_affected_operation_ids == ()
    assert (result.schedule.assignments[0].start, result.schedule.assignments[0].end) == (
        0,
        60,
    )
    assert result.changes[0].reason_codes == (ExplanationReasonCode.STABILITY_PRESERVED,)


def test_material_delay_moves_release_and_explanation_matches_change() -> None:
    problem = load_problem("14_material_delay.json")

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assignment = result.schedule.assignments[0]
    assert assignment.start == 90
    change = result.changes[0]
    assert change.start_shift_minutes == 90
    assert change.reason_codes == (ExplanationReasonCode.MATERIAL_NOT_READY,)
    assert "start moved from minute 0 to 90" in (change.explanation or "")
    assert result.stability.makespan_change_minutes == 90
    assert result.stability.future_makespan_minutes == 150
    assert result.stability.unaffected_change_count == 0


def test_urgent_order_is_new_affected_work_and_source_assignment_stays_fixed() -> None:
    problem = load_problem("15_urgent_order.json")
    previous = PreviousSchedule(
        schedule_run_id="source-run",
        assignments=(
            PreviousAssignment(
                operation_id="operation-1",
                machine_id="machine-1",
                worker_id="worker-1",
                start=0,
                end=60,
                setup_minutes=10,
                processing_minutes=50,
            ),
        ),
    )
    problem = problem.model_copy(update={"previous_schedule": previous})

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    by_operation = {item.operation_id: item for item in result.schedule.assignments}
    assert (by_operation["operation-1"].start, by_operation["operation-1"].end) == (0, 60)
    assert by_operation["operation-2"].start >= 60
    urgent_change = next(item for item in result.changes if item.operation_id == "operation-2")
    assert urgent_change.before is None
    assert urgent_change.reason_codes == (ExplanationReasonCode.URGENT_ORDER_INSERTED,)


def _completed_and_pending_problem() -> SchedulingProblem:
    problem = load_problem("02_precedence.json")
    metadata = problem.metadata.model_copy(update={"current_minute": 60})
    previous = PreviousSchedule(
        schedule_run_id="source-run",
        assignments=(
            PreviousAssignment(
                operation_id="operation-1",
                machine_id="machine-1",
                worker_id="worker-1",
                start=0,
                end=60,
                setup_minutes=10,
                processing_minutes=50,
                execution_status=OperationExecutionStatus.COMPLETED,
            ),
            PreviousAssignment(
                operation_id="operation-2",
                machine_id="machine-1",
                worker_id="worker-1",
                start=60,
                end=120,
                setup_minutes=10,
                processing_minutes=50,
            ),
        ),
    )
    disruption = Disruption(
        id="breakdown-1",
        type=DisruptionType.MACHINE_BREAKDOWN,
        machine_id="machine-1",
        start_minute=60,
        end_minute=120,
    )
    return problem.model_copy(
        update={
            "metadata": metadata,
            "previous_schedule": previous,
            "disruptions": (disruption,),
        }
    )


@pytest.mark.parametrize("mode", list(RepairMode))
def test_completed_operations_are_immutable_in_every_repair_mode(mode: RepairMode) -> None:
    result = reschedule(request_for(_completed_and_pending_problem(), mode))

    completed = next(
        item for item in result.schedule.assignments if item.operation_id == "operation-1"
    )
    assert (completed.machine_id, completed.worker_id, completed.start, completed.end) == (
        "machine-1",
        "worker-1",
        0,
        60,
    )
    assert "operation-1" in result.preview.frozen_operation_ids


def _in_progress_problem(policy: InterruptionPolicy | None) -> SchedulingProblem:
    problem = load_problem("01_single_operation.json")
    metadata = problem.metadata.model_copy(update={"current_minute": 30})
    previous = PreviousSchedule(
        schedule_run_id="source-run",
        assignments=(
            PreviousAssignment(
                operation_id="operation-1",
                machine_id="machine-1",
                worker_id="worker-1",
                start=0,
                end=60,
                setup_minutes=10,
                processing_minutes=50,
                remaining_processing_minutes=30,
                execution_status=OperationExecutionStatus.IN_PROGRESS,
            ),
        ),
    )
    disruption = Disruption(
        id="breakdown-1",
        type=DisruptionType.MACHINE_BREAKDOWN,
        machine_id="machine-1",
        start_minute=30,
        end_minute=90,
        interruption_policy=policy,
    )
    return problem.model_copy(
        update={
            "metadata": metadata,
            "previous_schedule": previous,
            "disruptions": (disruption,),
        }
    )


@pytest.mark.parametrize(
    ("policy", "expected_end", "expected_setup", "expected_processing"),
    [
        (InterruptionPolicy.RESUME_REMAINING_AFTER_RECOVERY, 120, 0, 30),
        (InterruptionPolicy.RESTART_FULL_OPERATION_AFTER_RECOVERY, 150, 10, 50),
    ],
)
def test_in_progress_interruption_policy_is_preserved_exactly(
    policy: InterruptionPolicy,
    expected_end: int,
    expected_setup: int,
    expected_processing: int,
) -> None:
    result = reschedule(request_for(_in_progress_problem(policy), RepairMode.LOCAL_REPAIR))

    assignment = result.schedule.assignments[0]
    assert (assignment.start, assignment.end) == (90, expected_end)
    assert assignment.setup_minutes == expected_setup
    assert assignment.processing_minutes == expected_processing
    assert result.execution_history[0].execution_status == OperationExecutionStatus.IN_PROGRESS


def test_unaffected_in_progress_policy_keeps_nonintersecting_interval_fixed() -> None:
    problem = _in_progress_problem(InterruptionPolicy.UNAFFECTED)
    disruption = problem.disruptions[0].model_copy(update={"start_minute": 60, "end_minute": 90})
    problem = problem.model_copy(update={"disruptions": (disruption,)})

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assignment = result.schedule.assignments[0]
    assert (assignment.start, assignment.end) == (0, 60)
    assert "operation-1" in result.preview.frozen_operation_ids


@pytest.mark.parametrize("policy", [None, InterruptionPolicy.UNAFFECTED])
def test_intersecting_in_progress_work_requires_explicit_action_policy(
    policy: InterruptionPolicy | None,
) -> None:
    with pytest.raises(RecoveryValidationError, match="select resume or restart") as captured:
        reschedule(request_for(_in_progress_problem(policy), RepairMode.LOCAL_REPAIR))

    assert "machine M-01" in str(captured.value)
    assert "operation O-01/CUT" in str(captured.value)
    assert "breakdown-1" not in str(captured.value)
    assert "operation-1" not in str(captured.value)


def test_resume_policy_requires_recorded_remaining_work() -> None:
    problem = _in_progress_problem(InterruptionPolicy.RESUME_REMAINING_AFTER_RECOVERY)
    previous = problem.previous_schedule
    assert previous is not None
    source = previous.assignments[0].model_copy(update={"remaining_processing_minutes": None})
    problem = problem.model_copy(
        update={"previous_schedule": previous.model_copy(update={"assignments": (source,)})}
    )

    with pytest.raises(RecoveryValidationError, match="remainingProcessingMinutes") as captured:
        reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert "operation O-01/CUT" in str(captured.value)
    assert "operation-1" not in str(captured.value)


def test_conflicting_interruption_policies_use_the_operation_business_code() -> None:
    problem = _in_progress_problem(InterruptionPolicy.RESUME_REMAINING_AFTER_RECOVERY)
    first = problem.disruptions[0]
    second = first.model_copy(
        update={
            "id": "breakdown-2",
            "interruption_policy": InterruptionPolicy.RESTART_FULL_OPERATION_AFTER_RECOVERY,
        }
    )
    problem = problem.model_copy(update={"disruptions": (first, second)})

    with pytest.raises(RecoveryValidationError) as captured:
        reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert captured.value.code == "INTERRUPTION_POLICY_CONFLICT"
    assert "operation O-01/CUT" in str(captured.value)
    assert "operation-1" not in str(captured.value)


def _local_infeasible_full_feasible_problem() -> SchedulingProblem:
    problem = load_problem("03_machine_competition.json")
    metadata = problem.metadata.model_copy(update={"horizon_minutes": 120})
    machine = problem.machines[0].model_copy(
        update={
            "availability": (problem.machines[0].availability[0].model_copy(update={"end": 120}),)
        }
    )
    worker = problem.workers[0].model_copy(
        update={
            "availability": (problem.workers[0].availability[0].model_copy(update={"end": 120}),),
            "regular_capacity_minutes": 120,
        }
    )
    order_1, order_2 = problem.orders
    order_1 = order_1.model_copy(update={"due_minute": 120})
    order_2 = order_2.model_copy(update={"due_minute": 120})
    previous = PreviousSchedule(
        schedule_run_id="source-run",
        assignments=(
            PreviousAssignment(
                operation_id="operation-2",
                machine_id="machine-1",
                worker_id="worker-1",
                start=0,
                end=60,
                setup_minutes=10,
                processing_minutes=50,
            ),
            PreviousAssignment(
                operation_id="operation-1",
                machine_id="machine-1",
                worker_id="worker-1",
                start=60,
                end=120,
                setup_minutes=10,
                processing_minutes=50,
            ),
        ),
    )
    disruption = Disruption(
        id="material-1",
        type=DisruptionType.MATERIAL_DELAY,
        order_id="order-2",
        start_minute=60,
        new_material_ready_minute=60,
    )
    return problem.model_copy(
        update={
            "metadata": metadata,
            "machines": (machine,),
            "workers": (worker,),
            "orders": (order_1, order_2),
            "previous_schedule": previous,
            "disruptions": (disruption,),
        }
    )


def test_local_infeasibility_is_not_silently_expanded_and_comparison_keeps_both() -> None:
    request = request_for(_local_infeasible_full_feasible_problem(), RepairMode.LOCAL_REPAIR)

    comparison = compare_repair_strategies(request)

    assert comparison.local.schedule.status == ScheduleStatus.INFEASIBLE
    assert comparison.local.schedule.diagnostics[-1].code == "LOCAL_REPAIR_INFEASIBLE"
    assert comparison.full.schedule.status in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}
    assert comparison.recommended_mode == RepairMode.FULL_FUTURE
    assert comparison.local is not comparison.full


def test_stability_metric_equals_cp_sat_raw_component_and_all_changes_are_explained() -> None:
    result = reschedule(
        request_for(load_problem("14_material_delay.json"), RepairMode.LOCAL_REPAIR)
    )

    assert result.schedule.objective_provenance is not None
    assert (
        result.stability.stability_penalty
        == result.schedule.objective_provenance.raw_components["scheduleInstability"]
    )
    assert all(item.reason_codes and item.explanation for item in result.changes if item.changed)


def test_affected_set_adds_downstream_operation_with_factual_reason() -> None:
    problem = load_problem("02_precedence.json")
    machine_1 = problem.machines[0]
    machine_2 = machine_1.model_copy(update={"id": "machine-2", "code": "M-02"})
    order = problem.orders[0]
    first, second = order.operations
    second_option = second.machine_options[0].model_copy(update={"machine_id": "machine-2"})
    order = order.model_copy(
        update={
            "operations": (
                first,
                second.model_copy(update={"machine_options": (second_option,)}),
            )
        }
    )
    previous = PreviousSchedule(
        schedule_run_id="source-run",
        assignments=(
            PreviousAssignment(
                operation_id="operation-1",
                machine_id="machine-1",
                worker_id="worker-1",
                start=0,
                end=60,
                setup_minutes=10,
                processing_minutes=50,
            ),
            PreviousAssignment(
                operation_id="operation-2",
                machine_id="machine-2",
                worker_id="worker-1",
                start=60,
                end=120,
                setup_minutes=10,
                processing_minutes=50,
            ),
        ),
    )
    disruption = Disruption(
        id="breakdown-1",
        type=DisruptionType.MACHINE_BREAKDOWN,
        machine_id="machine-1",
        start_minute=30,
        end_minute=60,
    )
    problem = problem.model_copy(
        update={
            "machines": (machine_1, machine_2),
            "orders": (order,),
            "previous_schedule": previous,
            "disruptions": (disruption,),
        }
    )

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert result.preview.directly_affected_operation_ids == ("operation-1",)
    assert result.preview.affected_operation_ids == ("operation-1", "operation-2")
    downstream = next(item for item in result.changes if item.operation_id == "operation-2")
    assert ExplanationReasonCode.DOWNSTREAM_PRECEDENCE_SHIFT in downstream.reason_codes


def test_feasible_strategy_comparison_uses_one_visible_coefficient_set() -> None:
    request = request_for(load_problem("14_material_delay.json"), RepairMode.LOCAL_REPAIR)

    comparison = compare_repair_strategies(request)

    assert comparison.comparison_coefficients
    assert comparison.local_comparable_objective is not None
    assert comparison.full_comparable_objective is not None
    for result, comparable in (
        (comparison.local, comparison.local_comparable_objective),
        (comparison.full, comparison.full_comparable_objective),
    ):
        assert result.schedule.objective_provenance is not None
        assert comparable == sum(
            comparison.comparison_coefficients[component] * raw
            for component, raw in result.schedule.objective_provenance.raw_components.items()
        )


def test_planned_maintenance_uses_the_machine_unavailability_path() -> None:
    problem = load_problem("12_machine_breakdown_repair.json")
    disruption = problem.disruptions[0].model_copy(
        update={
            "type": DisruptionType.PLANNED_MAINTENANCE,
            "start_minute": 30,
            "end_minute": 120,
            "interruption_policy": None,
        }
    )
    problem = problem.model_copy(update={"disruptions": (disruption,)})

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert result.schedule.assignments[0].start == 120
    assert ExplanationReasonCode.MACHINE_BREAKDOWN_AVOIDANCE in result.changes[0].reason_codes


def test_rework_operation_is_new_movable_work_with_explicit_reason() -> None:
    problem = load_problem("15_urgent_order.json")
    previous = PreviousSchedule(
        schedule_run_id="source-run",
        assignments=(
            PreviousAssignment(
                operation_id="operation-1",
                machine_id="machine-1",
                worker_id="worker-1",
                start=0,
                end=60,
                setup_minutes=10,
                processing_minutes=50,
            ),
        ),
    )
    disruption = Disruption(
        id="rework-1",
        type=DisruptionType.REWORK,
        operation_id="operation-2",
        start_minute=30,
    )
    problem = problem.model_copy(
        update={"previous_schedule": previous, "disruptions": (disruption,)}
    )

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    change = next(item for item in result.changes if item.operation_id == "operation-2")
    assert change.before is None
    assert change.reason_codes == (ExplanationReasonCode.REWORK_INSERTED,)


def test_diagnostic_relaxation_probes_do_not_replace_standard_infeasible_result() -> None:
    problem = _local_infeasible_full_feasible_problem().model_copy(
        update={"diagnostic_relaxation": True}
    )

    result = reschedule(request_for(problem, RepairMode.LOCAL_REPAIR))

    assert result.schedule.status == ScheduleStatus.INFEASIBLE
    assert result.schedule.diagnostics[-1].code == "LOCAL_REPAIR_INFEASIBLE"
    assert [item.code for item in result.relaxation_diagnostics] == [
        "DIAGNOSTIC_ALLOW_EXTRA_OVERTIME",
        "DIAGNOSTIC_EXTEND_HORIZON",
        "DIAGNOSTIC_UNFREEZE_PENDING",
        "DIAGNOSTIC_FULL_FUTURE",
    ]
    assert result.relaxation_diagnostics[-1].details["restoresFeasibility"] is True
