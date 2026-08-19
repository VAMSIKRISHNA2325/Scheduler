"""Generate or check the 18 immutable analytical fixture documents."""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
from typing import Any

FIXTURE_DIRECTORY = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "analytical"


def base_problem() -> dict[str, Any]:
    return {
        "schemaVersion": "1.0",
        "metadata": {
            "schemaVersion": "1.0",
            "problemId": "fixture-problem",
            "planningStartUtc": "2026-08-10T00:00:00Z",
            "timezone": "Asia/Kolkata",
            "horizonMinutes": 480,
            "currentMinute": 0,
        },
        "algorithm": "HUMAN_CENTRIC_OPTIMIZED",
        "machines": [
            {
                "id": "machine-1",
                "code": "M-01",
                "hourlyCostPaise": 60000,
                "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
            }
        ],
        "workers": [
            {
                "id": "worker-1",
                "code": "W-01",
                "skills": {"CUT": 3},
                "certifications": ["SAFE"],
                "hourlyCostPaise": 30000,
                "regularCapacityMinutes": 480,
                "maxOvertimeMinutes": 0,
                "riskExposureLimit": 480,
                "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
            }
        ],
        "orders": [
            {
                "id": "order-1",
                "code": "O-01",
                "quantity": 1,
                "releaseMinute": 0,
                "materialReadyMinute": 0,
                "dueMinute": 240,
                "priority": 3,
                "latePenaltyPaisePerMinute": 100,
                "operations": [
                    {
                        "id": "operation-1",
                        "sequenceNo": 1,
                        "code": "CUT",
                        "riskScore": 2,
                        "requiredSkills": {"CUT": 2},
                        "requiredCertifications": ["SAFE"],
                        "machineOptions": [
                            {
                                "machineId": "machine-1",
                                "setupMinutes": 10,
                                "processingMinutes": 50,
                            }
                        ],
                    }
                ],
            }
        ],
        "solver": {
            "timeLimitSeconds": 20,
            "randomSeed": 12345,
            "searchWorkers": 1,
        },
    }


def second_operation(problem: dict[str, Any]) -> dict[str, Any]:
    operation = copy.deepcopy(problem["orders"][0]["operations"][0])
    operation.update({"id": "operation-2", "sequenceNo": 2, "code": "FINISH"})
    problem["orders"][0]["operations"].append(operation)
    return problem


def second_order(problem: dict[str, Any], *, urgent: bool = False) -> dict[str, Any]:
    order = copy.deepcopy(problem["orders"][0])
    order.update(
        {
            "id": "order-2",
            "code": "O-02",
            "priority": 5 if urgent else 2,
            "dueMinute": 120 if urgent else 300,
            "releaseMinute": 30 if urgent else 0,
        }
    )
    order["operations"][0].update({"id": "operation-2", "code": "CUT-2"})
    problem["orders"].append(order)
    return problem


def fixture(
    number: int,
    slug: str,
    purpose: str,
    problem: dict[str, Any],
    *,
    precheck_feasible: bool = True,
    candidate_count: int | None = 1,
    extra: dict[str, Any] | None = None,
) -> tuple[str, dict[str, Any]]:
    problem["metadata"]["problemId"] = f"fixture-{number:02d}-{slug}"
    document: dict[str, Any] = {
        "fixtureVersion": "1.0",
        "name": slug,
        "purpose": purpose,
        "expected": {
            "precheckFeasible": precheck_feasible,
            "candidateCount": candidate_count,
        },
        "problem": problem,
    }
    if extra:
        document.update(extra)
    return f"{number:02d}_{slug}.json", document


def documents() -> list[tuple[str, dict[str, Any]]]:
    items: list[tuple[str, dict[str, Any]]] = []
    items.append(fixture(1, "single_operation", "One order and one operation.", base_problem()))
    items.append(
        fixture(
            2,
            "precedence",
            "Two operations with a continuous precedence chain.",
            second_operation(base_problem()),
            candidate_count=2,
        )
    )
    items.append(
        fixture(
            3,
            "machine_competition",
            "Two orders competing for one machine.",
            second_order(base_problem()),
            candidate_count=2,
        )
    )

    alternative = base_problem()
    alternative["machines"].append(
        {
            "id": "machine-2",
            "code": "M-02",
            "hourlyCostPaise": 70000,
            "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
        }
    )
    alternative["orders"][0]["operations"][0]["machineOptions"].append(
        {"machineId": "machine-2", "setupMinutes": 5, "processingMinutes": 40}
    )
    items.append(
        fixture(
            4,
            "alternative_machines",
            "Alternative machines with different fixed durations.",
            alternative,
            candidate_count=2,
        )
    )

    unqualified = base_problem()
    unqualified["workers"].append(
        {
            "id": "worker-2",
            "code": "W-02",
            "skills": {"CUT": 1},
            "certifications": ["SAFE"],
            "regularCapacityMinutes": 480,
            "riskExposureLimit": 480,
            "availability": [{"start": 0, "end": 480, "kind": "REGULAR"}],
        }
    )
    items.append(
        fixture(
            5,
            "unqualified_worker",
            "Unqualified worker is excluded from candidates.",
            unqualified,
        )
    )

    breaks = base_problem()
    break_calendar = [
        {"start": 0, "end": 120, "kind": "REGULAR"},
        {"start": 180, "end": 480, "kind": "REGULAR"},
    ]
    breaks["machines"][0]["availability"] = copy.deepcopy(break_calendar)
    breaks["workers"][0]["availability"] = copy.deepcopy(break_calendar)
    items.append(
        fixture(
            6,
            "calendar_break",
            "Worker and machine share a blocked break interval.",
            breaks,
        )
    )

    tardy = base_problem()
    tardy["orders"][0]["dueMinute"] = 30
    items.append(fixture(7, "due_date_tardiness", "Due date forces tardiness.", tardy))

    overtime = base_problem()
    overtime["workers"][0]["regularCapacityMinutes"] = 50
    overtime["workers"][0]["maxOvertimeMinutes"] = 10
    overtime["workers"][0]["availability"] = [
        {"start": 0, "end": 50, "kind": "REGULAR"},
        {"start": 50, "end": 60, "kind": "OVERTIME"},
    ]
    overtime["machines"][0]["availability"] = [{"start": 0, "end": 60, "kind": "REGULAR"}]
    items.append(
        fixture(8, "overtime_limit", "Worker reaches the hard overtime capacity.", overtime)
    )

    balanced = base_problem()
    balanced["workers"].append(
        {
            **copy.deepcopy(balanced["workers"][0]),
            "id": "worker-2",
            "code": "W-02",
        }
    )
    items.append(
        fixture(
            9,
            "balanced_load",
            "Two interchangeable qualified workers expose load balancing.",
            balanced,
            candidate_count=2,
        )
    )

    risk = base_problem()
    risk["workers"][0]["riskExposureLimit"] = 60
    risk["orders"][0]["operations"][0]["riskScore"] = 5
    items.append(fixture(10, "risk_exposure", "Risk exposure penalty fixture.", risk))

    frozen = base_problem()
    frozen["previousSchedule"] = {
        "schemaVersion": "1.0",
        "scheduleRunId": "prior-run-1",
        "assignments": [
            {
                "operationId": "operation-1",
                "machineId": "machine-1",
                "workerId": "worker-1",
                "start": 0,
                "end": 60,
                "setupMinutes": 10,
                "processingMinutes": 50,
                "executionStatus": "PENDING",
                "frozen": True,
            }
        ],
    }
    items.append(fixture(11, "frozen_operation", "Frozen prior assignment.", frozen))

    breakdown = copy.deepcopy(frozen)
    breakdown["disruptions"] = [
        {
            "id": "disruption-1",
            "type": "MACHINE_BREAKDOWN",
            "startMinute": 60,
            "endMinute": 120,
            "machineId": "machine-1",
            "interruptionPolicy": "UNAFFECTED",
        }
    ]
    items.append(
        fixture(
            12,
            "machine_breakdown_repair",
            "Machine breakdown local repair input.",
            breakdown,
        )
    )

    absence = copy.deepcopy(frozen)
    absence["disruptions"] = [
        {
            "id": "disruption-1",
            "type": "WORKER_ABSENCE",
            "startMinute": 60,
            "endMinute": 120,
            "workerId": "worker-1",
        }
    ]
    items.append(
        fixture(
            13,
            "worker_absence_reschedule",
            "Worker absence full-reschedule input.",
            absence,
        )
    )

    delayed = copy.deepcopy(frozen)
    delayed["disruptions"] = [
        {
            "id": "disruption-1",
            "type": "MATERIAL_DELAY",
            "startMinute": 90,
            "orderId": "order-1",
            "newMaterialReadyMinute": 90,
        }
    ]
    items.append(fixture(14, "material_delay", "Material-ready delay input.", delayed))

    urgent = second_order(base_problem(), urgent=True)
    urgent["disruptions"] = [
        {
            "id": "disruption-1",
            "type": "URGENT_ORDER",
            "startMinute": 30,
            "orderId": "order-2",
        }
    ]
    items.append(
        fixture(
            15,
            "urgent_order",
            "Urgent released order input.",
            urgent,
            candidate_count=2,
        )
    )

    infeasible = base_problem()
    infeasible["workers"][0]["skills"] = {"CUT": 1}
    items.append(
        fixture(
            16,
            "no_candidate",
            "Operation has no qualified machine-worker candidate.",
            infeasible,
            precheck_feasible=False,
            candidate_count=0,
        )
    )

    time_limit = base_problem()
    time_limit["solver"]["timeLimitSeconds"] = 1
    items.append(
        fixture(
            17,
            "time_limit_status",
            "Explicit status-mapping fixture with a one-second solve limit.",
            time_limit,
            extra={"expectedSolverStatusCase": "TIME_LIMIT_NO_SOLUTION"},
        )
    )

    corrupted_result = {
        "schemaVersion": "1.0",
        "assignments": [
            {
                "operationId": "operation-1",
                "machineId": "machine-1",
                "workerId": "worker-1",
                "start": 0,
                "end": 59,
                "setupMinutes": 10,
                "processingMinutes": 50,
            }
        ],
    }
    items.append(
        fixture(
            18,
            "corrupted_result",
            "Independent result validator must reject the supplied result.",
            base_problem(),
            extra={
                "corruptedResult": corrupted_result,
                "expectedResultError": "DURATION_MISMATCH",
            },
        )
    )
    return items


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--print-patch", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--first", type=int, default=1, help=argparse.SUPPRESS)
    parser.add_argument("--last", type=int, default=18, help=argparse.SUPPRESS)
    args = parser.parse_args()
    expected = {
        name: render(document)
        for name, document in documents()
        if args.first <= int(name[:2]) <= args.last
    }
    if args.print_patch:
        print("*** Begin Patch")
        for name, content in expected.items():
            print(f"*** Add File: {FIXTURE_DIRECTORY / name}")
            for line in content.splitlines():
                print(f"+{line}")
        print("*** End Patch")
        return 0
    if args.check:
        actual_names = {path.name for path in FIXTURE_DIRECTORY.glob("*.json")}
        if actual_names != set(expected):
            return 1
        return int(
            any(
                (FIXTURE_DIRECTORY / name).read_text(encoding="utf-8") != content
                for name, content in expected.items()
            )
        )
    FIXTURE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    for name, content in expected.items():
        (FIXTURE_DIRECTORY / name).write_text(content, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
