from __future__ import annotations

from app.domain.enums import OperationExecutionStatus
from app.domain.models import (
    PreviousAssignment,
    PreviousSchedule,
    ScheduledAssignment,
    ScheduleResult,
)
from app.scheduling.metrics import calculate_schedule_metrics
from app.scheduling.result_validation import validate_schedule_result
from tests.helpers import minimal_problem


def test_result_validator_accepts_valid_assignment() -> None:
    problem = minimal_problem()
    result = ScheduleResult.model_validate(
        {
            "schemaVersion": "1.0",
            "assignments": [
                {
                    "operationId": "operation-1",
                    "machineId": "machine-1",
                    "workerId": "worker-1",
                    "start": 0,
                    "end": 60,
                    "setupMinutes": 10,
                    "processingMinutes": 50,
                }
            ],
        }
    )
    result = result.model_copy(
        update={"metrics": calculate_schedule_metrics(problem, result.assignments)}
    )

    assert validate_schedule_result(problem, result) == ()


def test_result_validator_catches_intentionally_corrupted_result() -> None:
    problem = minimal_problem()
    result = ScheduleResult.model_validate(
        {
            "schemaVersion": "1.0",
            "assignments": [
                {
                    "operationId": "operation-1",
                    "machineId": "machine-1",
                    "workerId": "worker-1",
                    "start": 450,
                    "end": 475,
                    "setupMinutes": 10,
                    "processingMinutes": 50,
                }
            ],
        }
    )

    issues = validate_schedule_result(problem, result)
    codes = {issue.code for issue in issues}

    assert "DURATION_MISMATCH" in codes
    assert "DURATION_OPTION_MISMATCH" not in codes
    duration_issue = next(issue for issue in issues if issue.code == "DURATION_MISMATCH")
    assert duration_issue.message == (
        "Assignment end does not equal start plus duration for O-01/CUT."
    )
    assert "operation-1" not in duration_issue.message
    assert duration_issue.operation_id == "operation-1"


def test_completed_history_is_not_revalidated_against_future_recovery_bounds() -> None:
    problem = minimal_problem()
    assignment = PreviousAssignment(
        operation_id="operation-1",
        machine_id="machine-1",
        worker_id="worker-1",
        start=0,
        end=60,
        setup_minutes=10,
        processing_minutes=50,
        execution_status=OperationExecutionStatus.COMPLETED,
        frozen=True,
    )
    order = problem.orders[0].model_copy(
        update={"release_minute": 120, "material_ready_minute": 180}
    )
    problem = problem.model_copy(
        update={
            "metadata": problem.metadata.model_copy(update={"current_minute": 180}),
            "orders": (order,),
            "previous_schedule": PreviousSchedule(
                schedule_run_id="immutable-source",
                assignments=(assignment,),
            ),
        }
    )
    scheduled = ScheduledAssignment(
        operation_id=assignment.operation_id,
        machine_id=assignment.machine_id,
        worker_id=assignment.worker_id,
        start=assignment.start,
        end=assignment.end,
        setup_minutes=assignment.setup_minutes,
        processing_minutes=assignment.processing_minutes,
    )
    result = ScheduleResult(
        assignments=(scheduled,),
        metrics=calculate_schedule_metrics(problem, (scheduled,)),
    )

    assert validate_schedule_result(problem, result) == ()
