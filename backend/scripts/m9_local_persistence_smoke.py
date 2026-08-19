"""Exercise real factory-scoped schedule persistence and transaction separation locally."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.v1.persistence_models import ScheduleCreateRequest
from app.core.config import Settings
from app.core.errors import AppError
from app.db.engine import build_engine
from app.domain.enums import ScheduleStatus
from app.domain.models import ScheduleResult
from app.main import create_app
from app.services.schedule_orchestration import run_persisted_schedule
from scripts.seed_demo import DEMO_FACTORY_ID, _configured_users, required_environment
from scripts.verify_schema import database_url


def role_token(role: str) -> str:
    api_url = required_environment("SUPABASE_URL").rstrip("/")
    publishable_key = required_environment("SUPABASE_PUBLISHABLE_KEY")
    email, password = _configured_users()[role]
    with httpx.Client(timeout=15.0) as client:
        response = client.post(
            f"{api_url}/auth/v1/token",
            params={"grant_type": "password"},
            headers={"apikey": publishable_key},
            json={"email": email, "password": password},
        )
        response.raise_for_status()
        return str(response.json()["access_token"])


def payload(order_ids: list[str], name: str = "M9 persisted EDD smoke") -> dict[str, Any]:
    return {
        "name": name,
        "orderIds": order_ids,
        "planningStartUtc": "2026-08-12T02:30:00Z",
        "horizonMinutes": 4320,
        "algorithm": "EDD",
        "objective": {"mode": "BALANCED"},
        "solver": {"timeLimitSeconds": 20, "searchWorkers": 1, "randomSeed": 42},
    }


def assert_no_connection_during_compute(
    engine: Engine,
    planner_id: UUID,
    order_ids: list[str],
) -> str:
    checked_out = 0
    concurrency_checked = False

    @event.listens_for(engine, "checkout")
    def checkout(*_args: Any) -> None:
        nonlocal checked_out
        checked_out += 1

    @event.listens_for(engine, "checkin")
    def checkin(*_args: Any) -> None:
        nonlocal checked_out
        checked_out -= 1

    request = ScheduleCreateRequest.model_validate(
        payload(order_ids, "M9 explicit transaction boundary")
    )

    def compute(problem: Any) -> Any:
        nonlocal concurrency_checked
        if checked_out != 0:
            raise RuntimeError("A database connection remained checked out during compute.")
        from app.scheduling.baselines import schedule_baseline

        try:
            run_persisted_schedule(
                engine,
                factory_id=DEMO_FACTORY_ID,
                user_id=planner_id,
                request_id=uuid4(),
                idempotency_key=f"m13-concurrency-{uuid4()}",
                request=request,
            )
        except AppError as error:
            if error.code != "SOLVE_CONCURRENCY_LIMIT" or error.status_code != 429:
                raise
            concurrency_checked = True
        else:
            raise RuntimeError("The per-user active-compute limit was not enforced.")
        if checked_out != 0:
            raise RuntimeError("Concurrency admission left a database connection checked out.")
        return schedule_baseline(problem, problem.algorithm)

    result = run_persisted_schedule(
        engine,
        factory_id=DEMO_FACTORY_ID,
        user_id=planner_id,
        request_id=uuid4(),
        idempotency_key=f"m9-boundary-{uuid4()}",
        request=request,
        compute=compute,
    )
    if (
        result.solver_status != ScheduleStatus.FEASIBLE
        or checked_out != 0
        or not concurrency_checked
    ):
        raise RuntimeError("Transaction-boundary schedule postcondition failed.")
    return str(result.run.id)


def assert_invalid_internal_result_is_rejected(
    engine: Engine,
    planner_id: UUID,
    order_ids: list[str],
) -> None:
    request = ScheduleCreateRequest.model_validate(payload(order_ids, "M9 invalid result guard"))

    def corrupt(problem: Any) -> ScheduleResult:
        from app.scheduling.baselines import schedule_baseline

        valid = schedule_baseline(problem, problem.algorithm)
        first = valid.assignments[0].model_copy(update={"machine_id": str(uuid4())})
        return valid.model_copy(update={"assignments": (first, *valid.assignments[1:])})

    result = run_persisted_schedule(
        engine,
        factory_id=DEMO_FACTORY_ID,
        user_id=planner_id,
        request_id=uuid4(),
        idempotency_key=f"m9-invalid-{uuid4()}",
        request=request,
        compute=corrupt,
    )
    if result.solver_status != ScheduleStatus.MODEL_INVALID:
        raise RuntimeError("Invalid internal result was not classified MODEL_INVALID.")
    with engine.connect() as connection:
        operation_count = connection.execute(
            text(
                "select count(*) from public.scheduled_operations "
                "where factory_id = :factory_id and schedule_run_id = :run_id"
            ),
            {"factory_id": DEMO_FACTORY_ID, "run_id": result.run.id},
        ).scalar_one()
        metric_count = connection.execute(
            text(
                "select count(*) from public.schedule_metrics "
                "where factory_id = :factory_id and schedule_run_id = :run_id"
            ),
            {"factory_id": DEMO_FACTORY_ID, "run_id": result.run.id},
        ).scalar_one()
    if operation_count or metric_count:
        raise RuntimeError("Invalid result left partial operations or metrics.")


def assert_authorization_matrix(
    client: TestClient,
    *,
    planner_headers: dict[str, str],
    viewer_headers: dict[str, str],
    admin_headers: dict[str, str],
    run_id: str,
    comparison_run_id: str,
    simulation_id: str,
    order_id: str,
    product_id: str,
    calendar_id: str,
    skill_id: str,
    schedule_payload: dict[str, Any],
    recovery_payload: dict[str, Any],
    simulation_payload: dict[str, Any],
) -> None:
    """Exercise the real database-backed role and tenant boundary across route families."""

    def require_status(
        method: str,
        path: str,
        headers: dict[str, str],
        expected: int,
        *,
        body: dict[str, Any] | None = None,
        label: str,
    ) -> None:
        arguments: dict[str, Any] = {"headers": headers}
        if body is not None:
            arguments["json"] = body
        response = client.request(method, path, **arguments)
        if response.status_code != expected:
            raise RuntimeError(
                f"{label}: expected HTTP {expected}, received {response.status_code}."
            )

    factory = str(DEMO_FACTORY_ID)
    viewer_reads = [
        ("GET", f"/api/v1/factories/{factory}"),
        ("GET", f"/api/v1/factories/{factory}/skills"),
        ("GET", f"/api/v1/factories/{factory}/calendars"),
        ("GET", f"/api/v1/factories/{factory}/calendars/{calendar_id}/exceptions"),
        ("GET", f"/api/v1/factories/{factory}/machines"),
        ("GET", f"/api/v1/factories/{factory}/workers"),
        ("GET", f"/api/v1/factories/{factory}/products"),
        ("GET", f"/api/v1/factories/{factory}/products/{product_id}"),
        ("GET", f"/api/v1/factories/{factory}/orders"),
        ("GET", f"/api/v1/factories/{factory}/orders/{order_id}"),
        ("GET", f"/api/v1/factories/{factory}/schedules"),
        ("GET", f"/api/v1/factories/{factory}/schedules/{run_id}"),
        ("GET", f"/api/v1/factories/{factory}/schedules/{run_id}/operations"),
        ("GET", f"/api/v1/factories/{factory}/schedules/{run_id}/export"),
        ("GET", f"/api/v1/factories/{factory}/simulations/{simulation_id}"),
    ]
    for method, path in viewer_reads:
        require_status(method, path, viewer_headers, 200, label=f"viewer read {path}")
    require_status(
        "POST",
        f"/api/v1/factories/{factory}/schedules/compare",
        viewer_headers,
        200,
        body={"runIds": [run_id, comparison_run_id]},
        label="viewer schedule comparison",
    )

    mutation_headers = {**viewer_headers, "Idempotency-Key": f"m13-viewer-{uuid4()}"}
    viewer_denials: list[tuple[str, str, dict[str, Any] | None, dict[str, str]]] = [
        ("POST", f"/api/v1/factories/{factory}/skills", {}, viewer_headers),
        ("PATCH", f"/api/v1/factories/{factory}/skills/{skill_id}", {}, viewer_headers),
        ("POST", f"/api/v1/factories/{factory}/calendars", {}, viewer_headers),
        (
            "POST",
            f"/api/v1/factories/{factory}/calendars/{calendar_id}/exceptions",
            {},
            viewer_headers,
        ),
        ("POST", f"/api/v1/factories/{factory}/machines", {}, viewer_headers),
        ("POST", f"/api/v1/factories/{factory}/workers", {}, viewer_headers),
        ("POST", f"/api/v1/factories/{factory}/products", {}, viewer_headers),
        (
            "PATCH",
            f"/api/v1/factories/{factory}/products/{product_id}",
            {},
            {**viewer_headers, "X-Expected-Version": "1"},
        ),
        ("POST", f"/api/v1/factories/{factory}/orders", {}, viewer_headers),
        ("POST", f"/api/v1/factories/{factory}/orders/{order_id}/release", None, viewer_headers),
        ("DELETE", f"/api/v1/factories/{factory}/skills/{skill_id}", None, viewer_headers),
        ("GET", f"/api/v1/factories/{factory}/imports/templates/orders", None, viewer_headers),
        ("POST", f"/api/v1/factories/{factory}/imports/preview", {}, viewer_headers),
        ("POST", f"/api/v1/factories/{factory}/imports/commit", {}, viewer_headers),
        (
            "POST",
            f"/api/v1/factories/{factory}/schedules/validate",
            schedule_payload,
            viewer_headers,
        ),
        ("POST", f"/api/v1/factories/{factory}/schedules", schedule_payload, mutation_headers),
        (
            "POST",
            f"/api/v1/factories/{factory}/schedules/{run_id}/disruptions/preview",
            recovery_payload,
            viewer_headers,
        ),
        (
            "POST",
            f"/api/v1/factories/{factory}/schedules/{run_id}/reschedule",
            recovery_payload,
            mutation_headers,
        ),
        (
            "POST",
            f"/api/v1/factories/{factory}/schedules/{run_id}/reschedule/compare-strategies",
            recovery_payload,
            mutation_headers,
        ),
        (
            "POST",
            f"/api/v1/factories/{factory}/schedules/{run_id}/simulations",
            simulation_payload,
            mutation_headers,
        ),
        ("POST", f"/api/v1/factories/{factory}/schedules/{run_id}/publish", None, viewer_headers),
        ("GET", f"/api/v1/factories/{factory}/audit", None, viewer_headers),
    ]
    for method, path, body, request_headers in viewer_denials:
        require_status(
            method,
            path,
            request_headers,
            403,
            body=body,
            label=f"viewer denial {path}",
        )

    require_status(
        "GET",
        f"/api/v1/factories/{factory}/audit",
        planner_headers,
        403,
        label="planner audit denial",
    )
    require_status(
        "GET",
        f"/api/v1/factories/{factory}/audit",
        admin_headers,
        200,
        label="admin audit read",
    )

    other_factory = str(uuid4())
    for method, path in viewer_reads:
        cross_path = path.replace(factory, other_factory, 1)
        require_status(
            method,
            cross_path,
            planner_headers,
            403,
            label=f"cross-factory read {cross_path}",
        )
    for method, path, body, request_headers in viewer_denials[:-1]:
        cross_path = path.replace(factory, other_factory, 1)
        cross_headers = {**request_headers, **planner_headers}
        require_status(
            method,
            cross_path,
            cross_headers,
            403,
            body=body,
            label=f"cross-factory mutation {cross_path}",
        )
    require_status(
        "GET",
        f"/api/v1/factories/{other_factory}/audit",
        admin_headers,
        403,
        label="cross-factory admin audit",
    )


def main() -> int:
    api_url = required_environment("SUPABASE_URL").rstrip("/")
    token = role_token("PLANNER")
    database = database_url()
    app = create_app(
        Settings(
            app_env="test",
            database_url=database,
            supabase_url=api_url,
            supabase_jwks_url=f"{api_url}/auth/v1/.well-known/jwks.json",
            supabase_jwt_issuer=f"{api_url}/auth/v1",
        )
    )
    client = TestClient(app)
    headers = {"Authorization": f"Bearer {token}"}
    factories = client.get("/api/v1/factories", headers=headers)
    factories.raise_for_status()
    if factories.json()["data"][0]["id"] != str(DEMO_FACTORY_ID):
        raise RuntimeError("Authorized factory list mismatch.")
    dashboard = client.get(f"/api/v1/factories/{DEMO_FACTORY_ID}", headers=headers)
    dashboard.raise_for_status()
    orders = client.get(f"/api/v1/factories/{DEMO_FACTORY_ID}/orders", headers=headers)
    orders.raise_for_status()
    all_orders = orders.json()["data"]
    if len(all_orders) < 4:
        raise RuntimeError("The local demo needs four released orders for urgent-order recovery.")
    order_ids = [item["id"] for item in all_orders[:3]]
    urgent_order_id = all_orders[3]["id"]
    create_headers = {**headers, "Idempotency-Key": "m9-api-stable-key"}
    created = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules",
        headers=create_headers,
        json=payload(order_ids),
    )
    created.raise_for_status()
    first_data = created.json()["data"]
    if first_data["solverStatus"] != "FEASIBLE" or len(first_data["run"]["operations"]) == 0:
        raise RuntimeError("Persisted API schedule did not contain a feasible atomic result.")
    persisted_metrics = first_data["run"]["metrics"]
    if (
        not persisted_metrics["orderCompletionMinutes"]
        or not persisted_metrics["workerBusyMinutes"]
    ):
        raise RuntimeError("Persisted schedule lost its order/worker metric breakdown.")
    cp_sat_payload = payload(order_ids[:1], "M11 persisted CP-SAT identity")
    cp_sat_payload["algorithm"] = "CP_SAT"
    cp_sat_payload["solver"] = {"timeLimitSeconds": 5, "searchWorkers": 1, "randomSeed": 42}
    cp_sat = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules",
        headers={**headers, "Idempotency-Key": f"m11-cp-sat-{uuid4()}"},
        json=cp_sat_payload,
    )
    cp_sat.raise_for_status()
    cp_sat_data = cp_sat.json()["data"]
    if cp_sat_data["run"]["algorithm"] != "CP_SAT":
        raise RuntimeError("CP-SAT run was mislabelled after persistence.")
    comparison = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/compare",
        headers=headers,
        json={"runIds": [first_data["run"]["id"], cp_sat_data["run"]["id"]]},
    )
    comparison.raise_for_status()
    if len(comparison.json()["data"]["runs"]) != 2:
        raise RuntimeError("Schedule comparison did not return both persisted runs.")
    repeated = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules",
        headers=create_headers,
        json=payload(order_ids),
    )
    repeated.raise_for_status()
    if repeated.json()["data"]["run"]["id"] != first_data["run"]["id"]:
        raise RuntimeError("Idempotent replay created another schedule run.")
    if not repeated.json()["data"]["reusedIdempotencyKey"]:
        raise RuntimeError("Idempotent replay was not labelled as reused.")
    conflict = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules",
        headers=create_headers,
        json=payload(order_ids, "different payload"),
    )
    if conflict.status_code != 409 or conflict.json()["error"]["code"] != "IDEMPOTENCY_KEY_REUSED":
        raise RuntimeError("Same-key/different-request conflict was not enforced.")
    source_operation = first_data["run"]["operations"][0]
    simulation_headers = {**headers, "Idempotency-Key": f"m9-simulation-{uuid4()}"}
    simulation_payload = {
        "scenarioName": "M9 deterministic persistence smoke",
        "configuration": {
            "processingDistribution": "DETERMINISTIC",
            "replications": 2,
            "baseSeed": 9876,
        },
        "includeReplicationDetails": True,
    }
    simulation = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/simulations",
        headers=simulation_headers,
        json=simulation_payload,
    )
    simulation.raise_for_status()
    simulation_data = simulation.json()["data"]
    if (
        simulation_data["status"] != "COMPLETE"
        or len(simulation_data["result"]["replications"]) != 2
    ):
        raise RuntimeError("Bounded simulation result was not persisted with seed details.")
    simulation_replay = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/simulations",
        headers=simulation_headers,
        json=simulation_payload,
    )
    simulation_replay.raise_for_status()
    if not simulation_replay.json()["data"]["reusedIdempotencyKey"]:
        raise RuntimeError("Persisted simulation was not idempotent.")

    recovery_target = max(first_data["run"]["operations"], key=lambda item: item["start"])
    recovery_minute = recovery_target["start"]
    recovery_end = max(recovery_target["end"] + 30, recovery_minute + 60)
    recovery_payload = {
        "name": "M9 linked recovery smoke",
        "currentMinute": recovery_minute,
        "disruptions": [
            {
                "id": f"breakdown-{uuid4()}",
                "type": "MACHINE_BREAKDOWN",
                "startMinute": recovery_minute,
                "endMinute": recovery_end,
                "machineId": recovery_target["machineId"],
                "interruptionPolicy": "RESTART_FULL_OPERATION_AFTER_RECOVERY",
            }
        ],
        "recovery": {
            "repairMode": "LOCAL_REPAIR",
            "freezeWindowMinutes": 0,
            "comparisonToleranceBp": 1000,
        },
    }
    recovery_preview = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/disruptions/preview",
        headers=headers,
        json=recovery_payload,
    )
    recovery_preview.raise_for_status()
    preview_data = recovery_preview.json()["data"]["preview"]
    if recovery_target["operationId"] not in preview_data["directlyAffectedOperationIds"]:
        raise RuntimeError("Machine breakdown preview omitted its directly affected operation.")

    worker_preview_payload = {
        **recovery_payload,
        "name": "M12 worker absence preview",
        "disruptions": [
            {
                "id": f"absence-{uuid4()}",
                "type": "WORKER_ABSENCE",
                "startMinute": recovery_minute,
                "endMinute": recovery_end,
                "workerId": recovery_target["workerId"],
                "interruptionPolicy": "RESUME_REMAINING_AFTER_RECOVERY",
            }
        ],
    }
    worker_preview = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/disruptions/preview",
        headers=headers,
        json=worker_preview_payload,
    )
    worker_preview.raise_for_status()
    if not worker_preview.json()["data"]["preview"]["directlyAffectedOperationIds"]:
        raise RuntimeError("Worker absence preview did not expose direct impact.")

    material_preview_payload = {
        **recovery_payload,
        "name": "M12 material delay preview",
        "currentMinute": 0,
        "disruptions": [
            {
                "id": f"material-{uuid4()}",
                "type": "MATERIAL_DELAY",
                "startMinute": 0,
                "orderId": source_operation["orderId"],
                "newMaterialReadyMinute": max(
                    item["end"] for item in first_data["run"]["operations"]
                )
                + 300,
            }
        ],
    }
    material_preview = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/disruptions/preview",
        headers=headers,
        json=material_preview_payload,
    )
    material_preview.raise_for_status()
    if not material_preview.json()["data"]["preview"]["directlyAffectedOperationIds"]:
        raise RuntimeError("Material delay preview did not expose direct impact.")

    urgent_preview_payload = {
        **recovery_payload,
        "name": "M12 urgent order preview",
        "currentMinute": 0,
        "disruptions": [
            {
                "id": f"urgent-{uuid4()}",
                "type": "URGENT_ORDER",
                "startMinute": 0,
                "orderId": urgent_order_id,
            }
        ],
    }
    urgent_preview = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/disruptions/preview",
        headers=headers,
        json=urgent_preview_payload,
    )
    urgent_preview.raise_for_status()
    urgent_data = urgent_preview.json()["data"]["preview"]
    if (
        len(urgent_data["classifications"]) <= len(first_data["run"]["operations"])
        or not urgent_data["directlyAffectedOperationIds"]
    ):
        raise RuntimeError("Urgent-order preview did not merge and classify the added order.")

    recovered = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/reschedule",
        headers={**headers, "Idempotency-Key": f"m9-recovery-{uuid4()}"},
        json=recovery_payload,
    )
    if recovered.is_error:
        raise RuntimeError(f"Persisted recovery failed: {recovered.text}")
    recovered.raise_for_status()
    if recovered.json()["data"]["run"]["sourceScheduleRunId"] != first_data["run"]["id"]:
        raise RuntimeError("Recovery run was not linked to its immutable source schedule.")
    if not recovered.json()["data"]["run"]["diagnostics"].get("metricBreakdown"):
        raise RuntimeError("Recovery persistence lost its metric breakdown evidence.")

    recovery_comparison = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{first_data['run']['id']}/reschedule/compare-strategies",
        headers={**headers, "Idempotency-Key": f"m12-compare-{uuid4()}"},
        json={**recovery_payload, "name": "M12 persisted strategy comparison"},
    )
    if recovery_comparison.is_error:
        raise RuntimeError(f"Persisted recovery comparison failed: {recovery_comparison.text}")
    recovery_comparison.raise_for_status()
    comparison_data = recovery_comparison.json()["data"]
    local_run = comparison_data["local"]["run"]
    full_run = comparison_data["full"]["run"]
    if (
        local_run["id"] == full_run["id"]
        or local_run["sourceScheduleRunId"] != first_data["run"]["id"]
        or full_run["sourceScheduleRunId"] != first_data["run"]["id"]
        or comparison_data["recommendedMode"] not in {"LOCAL_REPAIR", "FULL_FUTURE"}
        or not comparison_data["recommendationReason"]
    ):
        raise RuntimeError("Recovery comparison was not persisted as two linked immutable runs.")
    completed_ids = {
        item["operationId"]
        for item in first_data["run"]["operations"]
        if item["end"] <= recovery_minute
    }
    source_by_id = {
        item["operationId"]: (item["machineId"], item["workerId"], item["start"], item["end"])
        for item in first_data["run"]["operations"]
    }
    for candidate in (local_run, full_run):
        candidate_by_id = {
            item["operationId"]: (
                item["machineId"],
                item["workerId"],
                item["start"],
                item["end"],
            )
            for item in candidate["operations"]
        }
        if any(candidate_by_id.get(item) != source_by_id[item] for item in completed_ids):
            raise RuntimeError("A persisted recovery comparison changed completed work.")
    cross_factory = client.get(f"/api/v1/factories/{uuid4()}/orders", headers=headers)
    if cross_factory.status_code != 403:
        raise RuntimeError("Cross-factory path access was not denied.")
    denied_mutation = client.post(
        f"/api/v1/factories/{uuid4()}/skills",
        headers=headers,
        json={"code": "DENIED", "name": "Denied cross-factory skill"},
    )
    if denied_mutation.status_code != 403:
        raise RuntimeError("Cross-factory mutation was not denied before service execution.")

    suffix = uuid4().hex[:8].upper()
    skill_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/skills",
        headers=headers,
        json={"code": f"S{suffix}", "name": "M9 smoke skill"},
    )
    skill_response.raise_for_status()
    skill_id = skill_response.json()["data"]["id"]
    duplicate_skill = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/skills",
        headers=headers,
        json={"code": f"S{suffix}", "name": "Duplicate"},
    )
    if duplicate_skill.status_code != 409:
        raise RuntimeError("Duplicate master-data codes were not mapped to a conflict.")
    weekly_pattern = {
        day: ([{"start": "08:00", "end": "18:00", "kind": "REGULAR"}] if day != "sunday" else [])
        for day in (
            "monday",
            "tuesday",
            "wednesday",
            "thursday",
            "friday",
            "saturday",
            "sunday",
        )
    }
    calendar_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/calendars",
        headers=headers,
        json={
            "name": f"M9 smoke calendar {suffix}",
            "timezone": "Asia/Kolkata",
            "weeklyPattern": weekly_pattern,
        },
    )
    calendar_response.raise_for_status()
    calendar_id = calendar_response.json()["data"]["id"]
    exception_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/calendars/{calendar_id}/exceptions",
        headers=headers,
        json={
            "action": "BLOCK",
            "startAt": "2026-08-12T06:30:00Z",
            "endAt": "2026-08-12T07:30:00Z",
            "reasonCode": "M9_SMOKE",
        },
    )
    exception_response.raise_for_status()
    exception_list = client.get(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/calendars/{calendar_id}/exceptions",
        headers=headers,
    )
    exception_list.raise_for_status()
    if len(exception_list.json()["data"]) != 1:
        raise RuntimeError("Calendar exception was not returned by the factory-scoped detail API.")
    machine_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/machines",
        headers=headers,
        json={
            "code": f"M{suffix}",
            "name": "M9 smoke machine",
            "machineType": "SMOKE",
            "calendarId": calendar_id,
            "hourlyCostPaise": 1000,
        },
    )
    machine_response.raise_for_status()
    machine_id = machine_response.json()["data"]["id"]
    worker_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/workers",
        headers=headers,
        json={
            "code": f"W{suffix}",
            "displayName": "M9 smoke worker",
            "calendarId": calendar_id,
            "regularCapacityMinutes": 600,
            "maxOvertimeMinutes": 0,
            "hourlyCostPaise": 1000,
            "ergonomicExposureLimit": 1000,
            "skills": [{"skillId": skill_id, "level": 3}],
        },
    )
    worker_response.raise_for_status()
    product_payload = {
        "code": f"P{suffix}",
        "name": "M9 smoke product",
        "operations": [
            {
                "operationCode": "OP10",
                "name": "Smoke operation",
                "ergonomicRiskScore": 2,
                "machineOptions": [
                    {"machineId": machine_id, "setupMinutes": 1, "runMinutesPerUnit": 2}
                ],
                "skillRequirements": [{"skillId": skill_id, "minimumLevel": 2}],
            }
        ],
    }
    product_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/products",
        headers=headers,
        json=product_payload,
    )
    product_response.raise_for_status()
    product_id = product_response.json()["data"]["id"]
    product_detail = client.get(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/products/{product_id}", headers=headers
    )
    product_detail.raise_for_status()
    if len(product_detail.json()["data"]["operations"]) != 1:
        raise RuntimeError("Product detail did not return its ordered routing.")
    replaced = client.patch(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/products/{product_id}",
        headers={**headers, "X-Expected-Version": "1"},
        json=product_payload,
    )
    replaced.raise_for_status()
    if replaced.json()["data"]["version"] != 2:
        raise RuntimeError("Routing replacement did not increment its optimistic version.")
    stale_replace = client.patch(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/products/{product_id}",
        headers={**headers, "X-Expected-Version": "1"},
        json=product_payload,
    )
    if stale_replace.status_code != 409:
        raise RuntimeError("A stale routing edit did not return VERSION_CONFLICT.")
    order_response = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/orders",
        headers=headers,
        json={
            "code": f"O{suffix}",
            "productId": product_id,
            "quantity": 3,
            "releaseAt": "2026-08-12T02:30:00Z",
            "materialReadyAt": "2026-08-12T02:30:00Z",
            "dueAt": "2026-08-13T02:30:00Z",
            "priority": 3,
        },
    )
    order_response.raise_for_status()
    created_order_id = order_response.json()["data"]["id"]
    released = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/orders/{created_order_id}/release",
        headers=headers,
    )
    released.raise_for_status()
    if released.json()["data"]["operationCount"] != 1:
        raise RuntimeError("Order release did not create its immutable operation snapshot.")
    order_detail = client.get(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/orders/{created_order_id}", headers=headers
    )
    order_detail.raise_for_status()
    if (
        order_detail.json()["data"]["routingVersionSnapshot"] != 2
        or len(order_detail.json()["data"]["routingSnapshot"]["operations"]) != 1
    ):
        raise RuntimeError("Released order detail did not expose the immutable routing snapshot.")
    validation = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/validate",
        headers=headers,
        json=payload([created_order_id], "M9 validation preview"),
    )
    validation.raise_for_status()
    if validation.json()["data"]["operationCount"] != 1:
        raise RuntimeError(
            "Database-backed schedule validation returned the wrong operation count."
        )

    invalid_preview = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/imports/preview",
        headers=headers,
        json={
            "importType": "skills",
            "csvText": "code,name,description,active\r\nBAD, ,invalid,true\r\n",
        },
    )
    invalid_preview.raise_for_status()
    if invalid_preview.json()["data"]["valid"]:
        raise RuntimeError("Invalid CSV import was accepted.")
    import_code = f"I{suffix}"
    valid_preview = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/imports/preview",
        headers=headers,
        json={
            "importType": "skills",
            "csvText": (
                "code,name,description,active\r\n"
                f"{import_code},Imported skill,atomic smoke,true\r\n"
            ),
        },
    )
    valid_preview.raise_for_status()
    import_token = valid_preview.json()["data"]["importToken"]
    committed = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/imports/commit",
        headers=headers,
        json={"importToken": import_token, "confirm": True},
    )
    committed.raise_for_status()
    if committed.json()["data"]["created"] != 1:
        raise RuntimeError("Valid CSV import was not committed atomically.")
    reused_import = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/imports/commit",
        headers=headers,
        json={"importToken": import_token, "confirm": True},
    )
    if reused_import.status_code != 409:
        raise RuntimeError("Import preview token was not single-use.")
    run_id = first_data["run"]["id"]
    published = client.post(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{run_id}/publish",
        headers=headers,
    )
    published.raise_for_status()
    exported = client.get(
        f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{run_id}/export",
        headers=headers,
    )
    exported.raise_for_status()
    if not exported.content.startswith(b"\xef\xbb\xbf") or b"\r\n" not in exported.content:
        raise RuntimeError("CSV export is missing UTF-8 BOM/CRLF safeguards.")

    products = client.get(f"/api/v1/factories/{DEMO_FACTORY_ID}/products", headers=headers)
    products.raise_for_status()
    product_id = products.json()["data"][0]["id"]
    assert_authorization_matrix(
        client,
        planner_headers=headers,
        viewer_headers={"Authorization": f"Bearer {role_token('VIEWER')}"},
        admin_headers={"Authorization": f"Bearer {role_token('ADMIN')}"},
        run_id=run_id,
        comparison_run_id=cp_sat_data["run"]["id"],
        simulation_id=simulation_data["id"],
        order_id=all_orders[0]["id"],
        product_id=product_id,
        calendar_id=calendar_id,
        skill_id=skill_id,
        schedule_payload=payload(order_ids),
        recovery_payload=recovery_payload,
        simulation_payload=simulation_payload,
    )

    engine = build_engine(Settings(database_url=database))
    try:
        planner_email, _ = _configured_users()["PLANNER"]
        with engine.connect() as connection:
            planner_id = connection.execute(
                text(
                    """
                    select fm.user_id
                    from public.factory_members fm
                    join auth.users au on au.id = fm.user_id
                    where fm.factory_id = :factory_id
                      and fm.role = 'PLANNER'
                      and fm.active
                      and lower(au.email) = :email
                    """
                ),
                {"factory_id": DEMO_FACTORY_ID, "email": planner_email},
            ).scalar_one()
        boundary_run_id = assert_no_connection_during_compute(engine, planner_id, order_ids[:1])
        assert_invalid_internal_result_is_rejected(engine, planner_id, order_ids[:1])
        republished = client.post(
            f"/api/v1/factories/{DEMO_FACTORY_ID}/schedules/{boundary_run_id}/publish",
            headers=headers,
        )
        republished.raise_for_status()
        with engine.connect() as connection:
            published_rows = (
                connection.execute(
                    text(
                        "select id from public.schedule_runs "
                        "where factory_id = :factory_id and is_published"
                    ),
                    {"factory_id": DEMO_FACTORY_ID},
                )
                .scalars()
                .all()
            )
        if published_rows != [UUID(boundary_run_id)]:
            raise RuntimeError("Exactly-one published schedule invariant failed.")
    finally:
        engine.dispose()
    print(
        "M9 local persistence smoke passed: scope, CRUD/release/import, canonical schedule, "
        "idempotency, invalid-result rollback, transaction separation, linked recovery, "
        "all four M12 disruption previews, immutable local/full comparison, persisted "
        "simulation, publication, safe CSV export, active-compute rejection, and the "
        "viewer/planner/admin plus cross-factory authorization matrix."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
