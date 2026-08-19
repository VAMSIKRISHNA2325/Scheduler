"""Environment-gated deterministic demo Auth, membership, schedule, and disruptions."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import Engine, create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.domain.canonical import canonical_json, canonical_sha256
from app.domain.enums import ScheduleAlgorithm, ScheduleStatus
from app.domain.models import SchedulingProblem
from app.scheduling.baselines import schedule_baseline
from app.scheduling.result_validation import validate_schedule_result
from scripts.verify_schema import database_url, verify

DEMO_FACTORY_ID = UUID("3cc30b88-9bee-0897-fefc-3c6567c12786")
DEMO_SCHEDULE_ID = UUID("3f9395a2-82bb-0403-a710-4c3940e13af3")
PLANNING_START = datetime(2026, 8, 12, 2, 30, tzinfo=UTC)
DEMO_ROLES = ("ADMIN", "PLANNER", "VIEWER")


def required_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Required demo-seed configuration is missing: {name}")
    return value


def require_seed_gate() -> None:
    if os.environ.get("DEMO_SEED_ALLOWED", "false").lower() != "true":
        raise RuntimeError("Demo seeding is disabled; set DEMO_SEED_ALLOWED=true explicitly.")
    app_env = os.environ.get("APP_ENV", "development").lower()
    production_allowed = os.environ.get("DEMO_SEED_ALLOW_PRODUCTION", "false").lower() == "true"
    if app_env == "production" and not production_allowed:
        raise RuntimeError(
            "Production demo seeding requires DEMO_SEED_ALLOW_PRODUCTION=true "
            "in addition to the normal gate."
        )
    if os.environ.get("DEMO_FACTORY_CODE", "DEMO-JOBSHOP") != "DEMO-JOBSHOP":
        raise RuntimeError("This deterministic seed only targets DEMO_FACTORY_CODE=DEMO-JOBSHOP.")


def admin_headers(secret_key: str) -> dict[str, str]:
    return {"apikey": secret_key, "Authorization": f"Bearer {secret_key}"}


def _configured_users() -> dict[str, tuple[str, str]]:
    result: dict[str, tuple[str, str]] = {}
    for role in DEMO_ROLES:
        email = required_environment(f"DEMO_{role}_EMAIL").strip().lower()
        password = required_environment(f"DEMO_{role}_PASSWORD")
        if "@" not in email or len(password) < 8:
            raise RuntimeError(f"Invalid demo {role.lower()} email/password configuration.")
        result[role] = (email, password)
    if len({email for email, _ in result.values()}) != len(DEMO_ROLES):
        raise RuntimeError("Demo role emails must be distinct.")
    return result


def _existing_auth_users(client: httpx.Client, api_url: str, secret_key: str) -> dict[str, UUID]:
    response = client.get(
        f"{api_url}/auth/v1/admin/users",
        params={"page": 1, "per_page": 1000},
        headers=admin_headers(secret_key),
    )
    response.raise_for_status()
    payload = response.json()
    users = payload.get("users", []) if isinstance(payload, dict) else []
    return {
        str(user["email"]).lower(): UUID(str(user["id"]))
        for user in users
        if isinstance(user, dict) and user.get("email") and user.get("id")
    }


def ensure_auth_users(
    api_url: str,
    secret_key: str,
    users: Mapping[str, tuple[str, str]],
    *,
    reset_password: bool,
) -> dict[str, UUID]:
    with httpx.Client(timeout=15.0) as client:
        existing = _existing_auth_users(client, api_url, secret_key)
        identities: dict[str, UUID] = {}
        for role, (email, password) in users.items():
            user_id = existing.get(email)
            if user_id is None:
                response = client.post(
                    f"{api_url}/auth/v1/admin/users",
                    headers=admin_headers(secret_key),
                    json={
                        "email": email,
                        "password": password,
                        "email_confirm": True,
                        "user_metadata": {"display_name": f"Demo {role.title()}"},
                    },
                )
                response.raise_for_status()
                payload = response.json()
                user_id = UUID(str(payload["id"]))
            elif reset_password:
                response = client.put(
                    f"{api_url}/auth/v1/admin/users/{user_id}",
                    headers=admin_headers(secret_key),
                    json={"password": password, "email_confirm": True},
                )
                response.raise_for_status()
            identities[role] = user_id
        return identities


def ensure_memberships(engine: Engine, identities: Mapping[str, UUID]) -> None:
    with engine.begin() as connection:
        factory = connection.execute(
            text(
                "select id from public.factories "
                "where id = :id and code = 'DEMO-JOBSHOP' and active"
            ),
            {"id": DEMO_FACTORY_ID},
        ).scalar_one_or_none()
        if factory is None:
            raise RuntimeError("Credential-free Supabase seed has not created DEMO-JOBSHOP.")
        for role, user_id in identities.items():
            connection.execute(
                text(
                    """
                    insert into public.factory_members (factory_id, user_id, role, active)
                    values (:factory_id, :user_id, cast(:role as public.factory_role), true)
                    on conflict (factory_id, user_id) do update
                    set role = excluded.role, active = true, updated_at = statement_timestamp()
                    """
                ),
                {"factory_id": DEMO_FACTORY_ID, "user_id": user_id, "role": role},
            )


def _minute_offset(value: datetime) -> int:
    return int((value - PLANNING_START).total_seconds() // 60)


def _three_day_availability(*, mill_maintenance: bool = False) -> list[dict[str, Any]]:
    intervals: list[dict[str, Any]] = []
    for day_start in (0, 1440, 2880):
        regular_end = day_start + 300
        if mill_maintenance and day_start == 2880:
            regular_end = day_start + 240
        intervals.extend(
            [
                {"start": day_start, "end": regular_end, "kind": "REGULAR"},
                {"start": day_start + 360, "end": day_start + 480, "kind": "REGULAR"},
                {"start": day_start + 480, "end": day_start + 660, "kind": "OVERTIME"},
            ]
        )
    return intervals


def load_demo_problem(engine: Engine) -> SchedulingProblem:
    with engine.connect() as connection:
        machines = (
            connection.execute(
                text(
                    """
                select id, machine_code, machine_type, hourly_cost_paise
                from public.machines where factory_id = :factory_id and active
                order by machine_code
                """
                ),
                {"factory_id": DEMO_FACTORY_ID},
            )
            .mappings()
            .all()
        )
        workers = (
            connection.execute(
                text(
                    """
                select id, worker_code, hourly_cost_paise, regular_capacity_minutes_per_day,
                       max_overtime_minutes_per_day, risk_exposure_limit_per_day
                from public.workers where factory_id = :factory_id and active
                order by worker_code
                """
                ),
                {"factory_id": DEMO_FACTORY_ID},
            )
            .mappings()
            .all()
        )
        worker_skills = (
            connection.execute(
                text(
                    """
                select ws.worker_id, s.code, ws.level
                from public.worker_skills ws
                join public.skills s on s.id = ws.skill_id and s.factory_id = ws.factory_id
                where ws.factory_id = :factory_id and s.active
                order by ws.worker_id, s.code
                """
                ),
                {"factory_id": DEMO_FACTORY_ID},
            )
            .mappings()
            .all()
        )
        orders = (
            connection.execute(
                text(
                    """
                select id, order_code, quantity, release_at, material_ready_at, due_at,
                       priority, late_penalty_paise_per_minute
                from public.orders where factory_id = :factory_id and status = 'RELEASED'
                order by order_code
                """
                ),
                {"factory_id": DEMO_FACTORY_ID},
            )
            .mappings()
            .all()
        )
        operations = (
            connection.execute(
                text(
                    """
                select id, order_id, sequence_no, operation_code, ergonomic_risk_score,
                       machine_options_snapshot, skill_requirements_snapshot
                from public.order_operations where factory_id = :factory_id
                order by order_id, sequence_no
                """
                ),
                {"factory_id": DEMO_FACTORY_ID},
            )
            .mappings()
            .all()
        )

    skills_by_worker: dict[UUID, dict[str, int]] = {}
    for skill in worker_skills:
        skills_by_worker.setdefault(skill["worker_id"], {})[skill["code"]] = skill["level"]
    operations_by_order: dict[UUID, list[Mapping[str, Any]]] = {}
    for operation in operations:
        operations_by_order.setdefault(operation["order_id"], []).append(dict(operation))
    worker_availability = _three_day_availability()
    payload = {
        "schemaVersion": "1.0",
        "metadata": {
            "schemaVersion": "1.0",
            "problemId": "demo-seed-2026-08-12",
            "scheduleRunId": str(DEMO_SCHEDULE_ID),
            "planningStartUtc": PLANNING_START.isoformat().replace("+00:00", "Z"),
            "timezone": "Asia/Kolkata",
            "horizonMinutes": 4320,
            "currentMinute": 0,
        },
        "algorithm": "EDD",
        "machines": [
            {
                "id": str(machine["id"]),
                "code": machine["machine_code"],
                "machineType": machine["machine_type"],
                "hourlyCostPaise": machine["hourly_cost_paise"],
                "availability": _three_day_availability(
                    mill_maintenance=machine["machine_code"] == "MILL-01"
                ),
            }
            for machine in machines
        ],
        "workers": [
            {
                "id": str(worker["id"]),
                "code": worker["worker_code"],
                "skills": skills_by_worker[worker["id"]],
                "certifications": [],
                "hourlyCostPaise": worker["hourly_cost_paise"],
                "regularCapacityMinutes": worker["regular_capacity_minutes_per_day"] * 3,
                "maxOvertimeMinutes": worker["max_overtime_minutes_per_day"] * 3,
                "riskExposureLimit": worker["risk_exposure_limit_per_day"] * 3,
                "availability": worker_availability,
            }
            for worker in workers
        ],
        "orders": [
            {
                "id": str(order["id"]),
                "code": order["order_code"],
                "quantity": order["quantity"],
                "releaseMinute": _minute_offset(order["release_at"]),
                "materialReadyMinute": _minute_offset(order["material_ready_at"]),
                "dueMinute": _minute_offset(order["due_at"]),
                "priority": order["priority"],
                "latePenaltyPaisePerMinute": order["late_penalty_paise_per_minute"],
                "operations": [
                    {
                        "id": str(operation["id"]),
                        "sequenceNo": operation["sequence_no"],
                        "code": operation["operation_code"],
                        "riskScore": operation["ergonomic_risk_score"],
                        "requiredSkills": {
                            requirement["skillCode"]: requirement["minimumLevel"]
                            for requirement in operation["skill_requirements_snapshot"]
                        },
                        "requiredCertifications": [],
                        "machineOptions": [
                            {
                                "machineId": option["machineId"],
                                "setupMinutes": option["setupMinutes"],
                                "processingMinutes": (
                                    option["runMinutesPerUnit"] * order["quantity"]
                                ),
                            }
                            for option in operation["machine_options_snapshot"]
                        ],
                    }
                    for operation in operations_by_order[order["id"]]
                ],
            }
            for order in orders
        ],
        "solver": {"timeLimitSeconds": 20, "searchWorkers": 1, "randomSeed": 12345},
    }
    return SchedulingProblem.model_validate(payload)


def _average(values: Mapping[str, int]) -> int:
    return round(sum(values.values()) / len(values)) if values else 0


def persist_demo_schedule_and_disruptions(
    engine: Engine,
    problem: SchedulingProblem,
    admin_user_id: UUID,
) -> bool:
    with engine.connect() as connection:
        exists = connection.execute(
            text("select 1 from public.schedule_runs where id = :id"), {"id": DEMO_SCHEDULE_ID}
        ).scalar_one_or_none()
    if exists:
        return False

    result = schedule_baseline(problem, ScheduleAlgorithm.EDD)
    if result.status != ScheduleStatus.FEASIBLE:
        raise RuntimeError(f"Deterministic demo schedule is not feasible: {result.status.value}")
    validation = validate_schedule_result(problem, result)
    if validation:
        raise RuntimeError("Independent validation rejected the deterministic demo schedule.")

    operation_index = {
        operation.id: (order.id, operation.sequence_no, operation.risk_score)
        for order in problem.orders
        for operation in order.operations
    }
    snapshot_json = canonical_json(problem)
    metrics = result.metrics
    with engine.begin() as connection:
        connection.execute(
            text(
                """
                insert into public.schedule_runs (
                    id, factory_id, created_by_user_id, name, algorithm, objective_mode, status,
                    planning_start_at, horizon_minutes, schema_version, algorithm_version,
                    objective_version, input_hash, problem_snapshot, parameters, objective_weights,
                    random_seed, search_workers
                ) values (
                    :id, :factory_id, :user_id, 'Generated deterministic demo EDD schedule',
                    'EDD', 'BALANCED', 'SOLVING', :planning_start, :horizon, '1.0',
                    'baseline-1.0', 'objective-1.0', :input_hash, cast(:snapshot as jsonb),
                    cast(:parameters as jsonb), cast(:weights as jsonb), 12345, 1
                )
                """
            ),
            {
                "id": DEMO_SCHEDULE_ID,
                "factory_id": DEMO_FACTORY_ID,
                "user_id": admin_user_id,
                "planning_start": PLANNING_START,
                "horizon": problem.metadata.horizon_minutes,
                "input_hash": canonical_sha256(problem),
                "snapshot": snapshot_json,
                "parameters": json.dumps({"algorithm": "EDD", "deterministicTieBreak": True}),
                "weights": json.dumps(
                    problem.objective.weights.model_dump(mode="json", by_alias=True)
                ),
            },
        )
        for assignment in result.assignments:
            order_id, sequence_no, risk_score = operation_index[assignment.operation_id]
            connection.execute(
                text(
                    """
                    insert into public.scheduled_operations (
                        id, factory_id, schedule_run_id, order_id, order_operation_id,
                        machine_id, worker_id, sequence_no, planned_start_minute,
                        planned_end_minute, setup_minutes, processing_minutes, risk_score
                    ) values (
                        md5(:artifact_key)::uuid, :factory_id, :run_id, :order_id,
                        :operation_id, :machine_id, :worker_id, :sequence_no, :start,
                        :end, :setup, :processing, :risk_score
                    )
                    """
                ),
                {
                    "artifact_key": f"demo-scheduled-{assignment.operation_id}",
                    "factory_id": DEMO_FACTORY_ID,
                    "run_id": DEMO_SCHEDULE_ID,
                    "order_id": order_id,
                    "operation_id": assignment.operation_id,
                    "machine_id": assignment.machine_id,
                    "worker_id": assignment.worker_id,
                    "sequence_no": sequence_no,
                    "start": assignment.start,
                    "end": assignment.end,
                    "setup": assignment.setup_minutes,
                    "processing": assignment.processing_minutes,
                    "risk_score": risk_score,
                },
            )
        connection.execute(
            text(
                """
                insert into public.schedule_metrics (
                    schedule_run_id, factory_id, makespan_minutes, total_tardiness_minutes,
                    weighted_tardiness_score, late_penalty_paise, on_time_orders, total_orders,
                    on_time_rate_bp, total_setup_minutes, total_processing_minutes,
                    machine_utilisation_mean_bp, machine_utilisation_max_bp,
                    worker_utilisation_mean_bp, worker_utilisation_max_bp,
                    worker_utilisation_range_bp, worker_utilisation_cv_bp,
                    scheduled_overtime_minutes, risk_exposure_total,
                    risk_exposure_max_worker, risk_exposure_excess,
                    estimated_regular_labour_cost_paise, estimated_overtime_cost_paise,
                    estimated_machine_cost_paise, estimated_total_cost_paise
                ) values (
                    :run_id, :factory_id, :makespan, :tardiness, :weighted_tardiness,
                    :late_cost, :on_time, :orders, :on_time_rate, :setup, :processing,
                    :machine_mean, :machine_max, :worker_mean, :worker_max, :worker_range,
                    :worker_cv, :overtime, :risk_total, :risk_max, :risk_excess,
                    :regular_cost, :overtime_cost, :machine_cost, :total_cost
                )
                """
            ),
            {
                "run_id": DEMO_SCHEDULE_ID,
                "factory_id": DEMO_FACTORY_ID,
                "makespan": metrics.makespan_minutes,
                "tardiness": metrics.total_tardiness_minutes,
                "weighted_tardiness": metrics.weighted_tardiness,
                "late_cost": metrics.delay_cost_paise,
                "on_time": metrics.on_time_orders,
                "orders": metrics.completed_orders,
                "on_time_rate": metrics.on_time_rate_bp,
                "setup": metrics.total_setup_minutes,
                "processing": metrics.total_processing_minutes,
                "machine_mean": _average(metrics.machine_utilization_bp),
                "machine_max": max(metrics.machine_utilization_bp.values(), default=0),
                "worker_mean": _average(metrics.worker_utilization_bp),
                "worker_max": max(metrics.worker_utilization_bp.values(), default=0),
                "worker_range": metrics.workload_range_bp,
                "worker_cv": metrics.workload_cv_bp,
                "overtime": metrics.total_exact_overtime_minutes,
                "risk_total": metrics.total_exposure_index,
                "risk_max": metrics.maximum_worker_exposure_index,
                "risk_excess": metrics.total_exposure_excess,
                "regular_cost": metrics.regular_labour_cost_paise,
                "overtime_cost": metrics.overtime_labour_cost_paise,
                "machine_cost": metrics.machine_cost_paise,
                "total_cost": metrics.total_estimated_cost_paise,
            },
        )
        connection.execute(
            text(
                """
                update public.schedule_runs
                set status = 'FEASIBLE', solver_status_detail = 'DETERMINISTIC_EDD',
                    completed_at = statement_timestamp()
                where id = :id
                """
            ),
            {"id": DEMO_SCHEDULE_ID},
        )

        first_machine = UUID(problem.machines[0].id)
        second_machine = UUID(problem.machines[1].id)
        first_worker = UUID(problem.workers[0].id)
        first_order = UUID(problem.orders[0].id)
        scenarios: tuple[
            tuple[
                str,
                str,
                int,
                int | None,
                UUID | None,
                UUID | None,
                UUID | None,
                dict[str, Any],
            ],
            ...,
        ] = (
            (
                "machine-breakdown",
                "MACHINE_BREAKDOWN",
                120,
                240,
                first_machine,
                None,
                None,
                {"scenarioCode": "BREAKDOWN-120", "durationMinutes": 120},
            ),
            (
                "worker-absence",
                "WORKER_ABSENCE",
                180,
                300,
                None,
                first_worker,
                None,
                {"scenarioCode": "ABSENCE-120", "durationMinutes": 120},
            ),
            (
                "material-delay",
                "MATERIAL_DELAY",
                60,
                None,
                None,
                None,
                first_order,
                {"scenarioCode": "MATERIAL-180", "newMaterialReadyMinute": 180},
            ),
            (
                "planned-maintenance",
                "PLANNED_MAINTENANCE",
                360,
                420,
                second_machine,
                None,
                None,
                {"scenarioCode": "MAINTENANCE-60", "durationMinutes": 60},
            ),
        )
        for (
            code,
            disruption_type,
            start,
            end,
            disruption_machine_id,
            disruption_worker_id,
            disruption_order_id,
            payload,
        ) in scenarios:
            connection.execute(
                text(
                    """
                    insert into public.disruptions (
                        id, factory_id, source_schedule_run_id, created_by_user_id, type,
                        effective_start_at, effective_end_at, machine_id, worker_id, order_id,
                        payload, interruption_policy, note
                    ) values (
                        md5(:key)::uuid, :factory_id, :run_id, :user_id,
                        cast(:type as public.disruption_type),
                        :start_at, :end_at, :machine_id, :worker_id, :order_id,
                        cast(:payload as jsonb), 'KEEP_RUNNING_IF_UNAFFECTED',
                        'Deterministic demonstration scenario'
                    )
                    """
                ),
                {
                    "key": f"demo-disruption-{code}",
                    "factory_id": DEMO_FACTORY_ID,
                    "run_id": DEMO_SCHEDULE_ID,
                    "user_id": admin_user_id,
                    "type": disruption_type,
                    "start_at": PLANNING_START + timedelta(minutes=start),
                    "end_at": None if end is None else PLANNING_START + timedelta(minutes=end),
                    "machine_id": disruption_machine_id,
                    "worker_id": disruption_worker_id,
                    "order_id": disruption_order_id,
                    "payload": json.dumps(payload, sort_keys=True),
                },
            )
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--reset-password", action="store_true")
    args = parser.parse_args()
    require_seed_gate()
    users = _configured_users()
    if args.dry_run:
        print(
            "Demo seed dry run passed: 3 Auth identities, 1 factory, "
            "and generated schedule are configured."
        )
        return 0

    api_url = required_environment("SUPABASE_URL").rstrip("/")
    secret_key = required_environment("SUPABASE_SECRET_KEY")
    engine = create_engine(database_url(), pool_pre_ping=False)
    try:
        verify(engine)
        identities = ensure_auth_users(
            api_url,
            secret_key,
            users,
            reset_password=args.reset_password,
        )
        ensure_memberships(engine, identities)
        problem = load_demo_problem(engine)
        created_schedule = persist_demo_schedule_and_disruptions(
            engine,
            problem,
            identities["ADMIN"],
        )
        with engine.connect() as connection:
            membership_count = connection.execute(
                text(
                    "select count(*) from public.factory_members "
                    "where factory_id = :factory_id and active"
                ),
                {"factory_id": DEMO_FACTORY_ID},
            ).scalar_one()
            disruption_count = connection.execute(
                text("select count(*) from public.disruptions where factory_id = :factory_id"),
                {"factory_id": DEMO_FACTORY_ID},
            ).scalar_one()
        if membership_count < 3 or disruption_count != 4:
            raise RuntimeError("Demo membership/disruption postconditions failed.")
    finally:
        engine.dispose()
    print(
        "Demo seed complete: 3 redacted Auth roles, 30 orders, 132 operations, "
        f"1 {'new ' if created_schedule else 'existing '}validated schedule, "
        "4 disruption scenarios."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
