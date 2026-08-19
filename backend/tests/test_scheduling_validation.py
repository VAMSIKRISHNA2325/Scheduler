from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.domain.models import AvailabilityInterval, SchedulingProblem
from app.scheduling.calendars import (
    MinuteInterval,
    complement_intervals,
    intersect_intervals,
    normalize_calendar,
    union_availability,
)
from app.scheduling.candidates import generate_candidates
from app.scheduling.validation import ProblemValidationError, validate_problem
from tests.helpers import minimal_problem, minimal_problem_payload


def test_calendar_half_open_normalization_union_intersection_and_gaps() -> None:
    intervals = (
        AvailabilityInterval(start=0, end=60, kind="REGULAR"),
        AvailabilityInterval(start=60, end=120, kind="REGULAR"),
        AvailabilityInterval(start=120, end=150, kind="OVERTIME"),
        AvailabilityInterval(start=180, end=210, kind="REGULAR"),
    )

    normalized = normalize_calendar(intervals)

    assert [(item.start, item.end, item.kind) for item in normalized] == [
        (0, 120, "REGULAR"),
        (120, 150, "OVERTIME"),
        (180, 210, "REGULAR"),
    ]
    assert union_availability(normalized) == (
        MinuteInterval(0, 150),
        MinuteInterval(180, 210),
    )
    assert complement_intervals(normalized, 240) == (
        MinuteInterval(150, 180),
        MinuteInterval(210, 240),
    )
    assert intersect_intervals(normalized, (MinuteInterval(100, 190),)) == (
        MinuteInterval(100, 150),
        MinuteInterval(180, 190),
    )


def test_overlapping_different_calendar_kinds_are_rejected() -> None:
    with pytest.raises(ValueError, match="must not overlap"):
        normalize_calendar(
            (
                AvailabilityInterval(start=0, end=60, kind="REGULAR"),
                AvailabilityInterval(start=50, end=90, kind="OVERTIME"),
            )
        )


def test_candidate_generation_excludes_unqualified_and_unavailable_workers() -> None:
    payload = minimal_problem_payload()
    payload["workers"].extend(
        [
            {
                "id": "worker-low-skill",
                "code": "W-02",
                "skills": {"CUT": 1},
                "certifications": ["SAFE"],
                "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
            },
            {
                "id": "worker-unavailable",
                "code": "W-03",
                "skills": {"CUT": 5},
                "certifications": ["SAFE"],
                "availability": [{"start": 0, "end": 30, "kind": "REGULAR"}],
            },
        ]
    )
    candidates = generate_candidates(SchedulingProblem.model_validate(payload))

    assert [item.worker_id for item in candidates["operation-1"]] == ["worker-1"]


def test_validation_reports_precise_no_candidate_reason() -> None:
    payload = minimal_problem_payload()
    payload["workers"][0]["skills"] = {"CUT": 1}

    with pytest.raises(ProblemValidationError) as raised:
        validate_problem(SchedulingProblem.model_validate(payload))

    issue = raised.value.issues[0]
    assert issue.code == "NO_FEASIBLE_MACHINE_WORKER_PAIR"
    assert issue.details["reason"] == "NO_QUALIFIED_WORKER"
    assert issue.details["operationId"] == "operation-1"
    assert issue.details["operationCode"] == "CUT"
    assert issue.details["orderId"] == "order-1"
    assert issue.details["orderCode"] == "O-01"
    assert issue.message == "Operation O-01/CUT has no feasible machine-worker candidate."
    assert "operation-1" not in issue.message


def test_due_after_horizon_warning_names_the_order_code_not_its_uuid() -> None:
    payload = minimal_problem_payload()
    payload["orders"][0]["dueMinute"] = 600

    validated = validate_problem(SchedulingProblem.model_validate(payload))

    warning = next(item for item in validated.warnings if item.code == "DUE_AFTER_HORIZON")
    assert warning.message == "Order O-01 is due after the planning horizon."
    assert warning.details["orderId"] == "order-1"
    assert warning.details["orderCode"] == "O-01"
    assert warning.details["dueMinute"] == 600
    assert warning.details["horizonMinutes"] == 480
    assert "order-1" not in warning.message


def test_order_without_operations_names_the_order_code() -> None:
    payload = minimal_problem_payload()
    payload["orders"][0]["operations"] = []

    with pytest.raises(ProblemValidationError) as raised:
        validate_problem(SchedulingProblem.model_validate(payload))

    issue = next(item for item in raised.value.issues if item.code == "INVALID_ROUTING")
    assert issue.message == "Order O-01 must contain at least one operation."
    assert issue.details["orderCode"] == "O-01"
    assert "order-1" not in issue.message


def test_operation_without_machine_option_names_order_and_operation_code() -> None:
    payload = minimal_problem_payload()
    payload["orders"][0]["operations"][0]["machineOptions"] = []

    with pytest.raises(ProblemValidationError) as raised:
        validate_problem(SchedulingProblem.model_validate(payload))

    issue = next(item for item in raised.value.issues if item.code == "NO_MACHINE_OPTION")
    assert issue.message == "Operation O-01/CUT has no machine option."
    assert issue.details["operationCode"] == "CUT"
    assert issue.details["orderCode"] == "O-01"
    assert "operation-1" not in issue.message


def test_unresolvable_machine_reference_reports_id_not_silently() -> None:
    payload = minimal_problem_payload()
    payload["orders"][0]["operations"][0]["machineOptions"].append(
        {"machineId": "machine-missing", "setupMinutes": 5, "processingMinutes": 10}
    )

    with pytest.raises(ProblemValidationError) as raised:
        validate_problem(SchedulingProblem.model_validate(payload))

    issue = next(item for item in raised.value.issues if item.code == "UNKNOWN_RESOURCE")
    assert "id machine-missing" in issue.message
    assert issue.details["orderCode"] == "O-01"
    assert issue.details["operationCode"] == "CUT"


def test_entity_limits_are_checked_before_duplicate_identifiers() -> None:
    problem = minimal_problem()
    oversized = problem.model_copy(update={"orders": tuple(problem.orders) * 51})

    with pytest.raises(ProblemValidationError) as raised:
        validate_problem(oversized)

    assert raised.value.issues[0].code == "PROBLEM_LIMIT_EXCEEDED"
    assert raised.value.issues[0].path == ("orders",)


def test_schema_rejects_invalid_identifier_interval_and_skill() -> None:
    payload = deepcopy(minimal_problem_payload())
    payload["machines"][0]["id"] = " invalid"
    payload["machines"][0]["availability"][0] = {
        "start": 20,
        "end": 20,
        "kind": "REGULAR",
    }
    payload["workers"][0]["skills"] = {"CUT": 6}

    with pytest.raises(ValidationError) as raised:
        SchedulingProblem.model_validate(payload)

    locations = {tuple(item["loc"]) for item in raised.value.errors()}
    assert ("machines", 0, "id") in locations
    assert ("machines", 0, "availability", 0) in locations
    assert ("workers", 0, "skills", "CUT") in locations
