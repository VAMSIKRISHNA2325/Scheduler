from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.domain.models import ScheduleResult, SchedulingProblem
from app.scheduling.result_validation import validate_schedule_result
from app.scheduling.validation import ProblemValidationError, validate_problem

FIXTURE_DIRECTORY = Path(__file__).parent / "fixtures" / "analytical"


def load_documents() -> list[dict[str, Any]]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(FIXTURE_DIRECTORY.glob("*.json"))
    ]


def test_all_documented_analytical_fixtures_are_present_and_versioned() -> None:
    documents = load_documents()

    assert len(documents) == 18
    assert [document["name"] for document in documents] == [
        "single_operation",
        "precedence",
        "machine_competition",
        "alternative_machines",
        "unqualified_worker",
        "calendar_break",
        "due_date_tardiness",
        "overtime_limit",
        "balanced_load",
        "risk_exposure",
        "frozen_operation",
        "machine_breakdown_repair",
        "worker_absence_reschedule",
        "material_delay",
        "urgent_order",
        "no_candidate",
        "time_limit_status",
        "corrupted_result",
    ]
    assert all(document["fixtureVersion"] == "1.0" for document in documents)


@pytest.mark.parametrize("document", load_documents(), ids=lambda item: item["name"])
def test_fixture_precheck_matches_declared_expectation(document: dict[str, Any]) -> None:
    problem = SchedulingProblem.model_validate(document["problem"])
    expected = document["expected"]
    if not expected["precheckFeasible"]:
        with pytest.raises(ProblemValidationError):
            validate_problem(problem)
        return

    validated = validate_problem(problem)

    assert validated.candidate_count == expected["candidateCount"]


def test_corrupted_fixture_is_rejected_by_independent_result_validator() -> None:
    document = load_documents()[-1]
    problem = SchedulingProblem.model_validate(document["problem"])
    result = ScheduleResult.model_validate(document["corruptedResult"])

    codes = {issue.code for issue in validate_schedule_result(problem, result)}

    assert document["expectedResultError"] in codes
