from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.enums import ScheduleAlgorithm, UserRole
from app.main import create_app
from app.scheduling.baselines import InternalSolutionValidationError, schedule_baseline
from app.scheduling.optimization.solver import OptimizationResultValidationError
from app.scheduling.result_validation import ResultIssue
from app.services import baseline_scheduling
from tests.helpers import (
    JwtFactory,
    StaticPrincipalLoader,
    minimal_problem,
    minimal_problem_payload,
    principal,
)


def authenticated_client(role: UserRole) -> tuple[TestClient, dict[str, str]]:
    jwt_factory = JwtFactory()
    token, subject = jwt_factory.token()
    app = create_app(Settings())
    app.state.jwt_verifier = jwt_factory.verifier
    app.state.principal_loader = StaticPrincipalLoader(principal(subject, role))
    return TestClient(app), {"Authorization": f"Bearer {token}"}


def test_planner_can_validate_problem_without_invoking_solver() -> None:
    client, headers = authenticated_client(UserRole.PLANNER)

    first = client.post(
        "/api/v1/schedules/validate",
        json=minimal_problem_payload(),
        headers=headers,
    )
    second = client.post(
        "/api/v1/schedules/validate",
        json=minimal_problem_payload(),
        headers=headers,
    )

    assert first.status_code == 200
    assert first.json()["data"]["counts"] == {
        "orders": 1,
        "operations": 1,
        "machines": 1,
        "workers": 1,
        "candidates": 1,
    }
    assert (
        first.json()["data"]["canonicalPreviewHash"]
        == second.json()["data"]["canonicalPreviewHash"]
    )


def test_viewer_cannot_validate_and_browser_role_cannot_escalate() -> None:
    client, headers = authenticated_client(UserRole.VIEWER)
    headers["X-Role"] = "ADMIN"

    response = client.post(
        "/api/v1/schedules/validate",
        json=minimal_problem_payload(),
        headers=headers,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_domain_validation_error_preserves_precise_code_and_request_id() -> None:
    client, headers = authenticated_client(UserRole.ADMIN)
    payload = minimal_problem_payload()
    payload["workers"][0]["skills"] = {"CUT": 1}

    response = client.post(
        "/api/v1/schedules/validate",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "NO_FEASIBLE_MACHINE_WORKER_PAIR"
    assert response.json()["error"]["requestId"] == response.headers["X-Request-ID"]


def test_planner_can_run_feasible_baseline() -> None:
    client, headers = authenticated_client(UserRole.PLANNER)
    payload = minimal_problem_payload()
    payload["algorithm"] = "EDD"

    response = client.post(
        "/api/v1/schedules/baseline",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "FEASIBLE"
    assert response.json()["data"]["algorithm"] == "EDD"
    assert response.json()["data"]["metrics"]["makespanMinutes"] == 60


def test_baseline_endpoint_rejects_non_baseline_algorithm() -> None:
    client, headers = authenticated_client(UserRole.ADMIN)
    payload = minimal_problem_payload()
    payload["algorithm"] = "CP_SAT"

    response = client.post(
        "/api/v1/schedules/baseline",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_BASELINE_ALGORITHM"


def test_baseline_endpoint_rejects_invalid_internal_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, headers = authenticated_client(UserRole.ADMIN)

    def invalid_internal_result(_problem: object) -> None:
        raise InternalSolutionValidationError(
            (ResultIssue("MACHINE_OVERLAP", "Injected internal test failure."),)
        )

    monkeypatch.setattr(baseline_scheduling, "schedule_baseline", invalid_internal_result)
    response = client.post(
        "/api/v1/schedules/baseline",
        json=minimal_problem_payload(),
        headers=headers,
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_SOLUTION_VALIDATION_FAILED"
    assert response.json()["error"]["details"] == {"issueCodes": ["MACHINE_OVERLAP"]}


def test_planner_can_run_bounded_cp_sat_optimization() -> None:
    client, headers = authenticated_client(UserRole.PLANNER)
    payload = minimal_problem_payload()
    payload["algorithm"] = "CP_SAT"

    response = client.post(
        "/api/v1/schedules/optimize",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "OPTIMAL"
    assert response.json()["data"]["algorithm"] == "CP_SAT"
    assert response.json()["data"]["solver"]["rawStatus"] == "OPTIMAL"
    assert response.json()["data"]["solver"]["relativeGap"] == 0


def test_optimization_endpoint_rejects_wrong_algorithm_and_disruption() -> None:
    client, headers = authenticated_client(UserRole.ADMIN)
    wrong_algorithm = minimal_problem_payload()
    wrong_algorithm["algorithm"] = "EDD"

    wrong_response = client.post(
        "/api/v1/schedules/optimize",
        json=wrong_algorithm,
        headers=headers,
    )

    disrupted = minimal_problem_payload()
    disrupted["algorithm"] = "CP_SAT"
    disrupted["disruptions"] = [
        {
            "id": "breakdown-1",
            "type": "MACHINE_BREAKDOWN",
            "startMinute": 70,
            "endMinute": 90,
            "machineId": "machine-1",
        }
    ]
    disruption_response = client.post(
        "/api/v1/schedules/optimize",
        json=disrupted,
        headers=headers,
    )

    assert wrong_response.status_code == 422
    assert wrong_response.json()["error"]["code"] == "UNSUPPORTED_OPTIMIZATION_ALGORITHM"
    assert disruption_response.status_code == 422
    assert disruption_response.json()["error"]["code"] == "DISRUPTION_REQUIRES_RESCHEDULING"


def test_optimization_endpoint_rejects_invalid_internal_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, headers = authenticated_client(UserRole.ADMIN)
    payload = minimal_problem_payload()
    payload["algorithm"] = "CP_SAT"

    def invalid_internal_result(_problem: object) -> None:
        raise OptimizationResultValidationError(
            (ResultIssue("WORKER_OVERLAP", "Injected internal test failure."),)
        )

    monkeypatch.setattr("app.services.optimization.optimize_schedule", invalid_internal_result)
    response = client.post(
        "/api/v1/schedules/optimize",
        json=payload,
        headers=headers,
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_SOLUTION_VALIDATION_FAILED"
    assert response.json()["error"]["details"] == {"issueCodes": ["WORKER_OVERLAP"]}


def rescheduling_payload() -> dict[str, object]:
    problem = minimal_problem_payload()
    problem["previousSchedule"] = {
        "schemaVersion": "1.0",
        "scheduleRunId": "source-run",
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
            }
        ],
    }
    problem["disruptions"] = [
        {
            "id": "material-1",
            "type": "MATERIAL_DELAY",
            "orderId": "order-1",
            "startMinute": 90,
            "newMaterialReadyMinute": 90,
        }
    ]
    problem["objective"] = {"mode": "RECOVERY"}
    return {
        "schemaVersion": "1.0",
        "problem": problem,
        "recovery": {"repairMode": "LOCAL_REPAIR", "freezeWindowMinutes": 60},
    }


def test_planner_can_reschedule_and_compare_independent_strategies() -> None:
    client, headers = authenticated_client(UserRole.PLANNER)

    repaired = client.post(
        "/api/v1/schedules/reschedule",
        json=rescheduling_payload(),
        headers=headers,
    )
    compared = client.post(
        "/api/v1/schedules/reschedule/compare-strategies",
        json=rescheduling_payload(),
        headers=headers,
    )

    assert repaired.status_code == 200
    assert repaired.json()["data"]["schedule"]["assignments"][0]["start"] == 90
    assert repaired.json()["data"]["changes"][0]["reasonCodes"] == ["MATERIAL_NOT_READY"]
    assert compared.status_code == 200
    assert compared.json()["data"]["local"]["repairMode"] == "LOCAL_REPAIR"
    assert compared.json()["data"]["full"]["repairMode"] == "FULL_FUTURE"


def test_viewer_cannot_reschedule() -> None:
    client, headers = authenticated_client(UserRole.VIEWER)

    response = client.post(
        "/api/v1/schedules/reschedule",
        json=rescheduling_payload(),
        headers=headers,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def simulation_payload() -> dict[str, object]:
    problem = minimal_problem()
    schedule = schedule_baseline(problem, ScheduleAlgorithm.EDD)
    return {
        "schemaVersion": "1.0",
        "scenarioName": "API deterministic smoke",
        "problem": problem.model_dump(mode="json", by_alias=True),
        "schedule": schedule.model_dump(mode="json", by_alias=True),
        "configuration": {
            "schemaVersion": "1.0",
            "processingDistribution": "TRIANGULAR",
            "replications": 5,
            "baseSeed": 12345,
        },
        "includeReplicationDetails": True,
    }


def test_planner_can_run_bounded_seeded_simulation() -> None:
    client, headers = authenticated_client(UserRole.PLANNER)

    response = client.post(
        "/api/v1/simulations/run",
        json=simulation_payload(),
        headers=headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["replicationCount"] == 5
    summary = data["summaries"]["makespanMinutes"]
    assert summary["confidenceInterval95Low"] <= summary["mean"]
    assert summary["mean"] <= summary["confidenceInterval95High"]
    assert len(data["replications"]) == 5
    assert data["replications"][0]["processingSeed"] != data["replications"][1]["processingSeed"]


def test_viewer_cannot_run_simulation() -> None:
    client, headers = authenticated_client(UserRole.VIEWER)

    response = client.post(
        "/api/v1/simulations/run",
        json=simulation_payload(),
        headers=headers,
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
