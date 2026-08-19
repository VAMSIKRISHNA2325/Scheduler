"""Environment-gated, idempotent Brandimarte MK03 seed for DEMO-JOBSHOP."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.errors import AppError
from app.research.fjsp.human_layer import (
    MK03_FACTORY_ID,
    HumanizedFjspDataset,
    synthesize_mk03,
)
from app.research.fjsp.parser import parse_fjsp
from app.services.master_data import release_order
from scripts.verify_schema import database_url, verify

MK03_PATH = Path(__file__).resolve().parents[1] / "research" / "datasets" / "mk03" / "mk03.txt"


def require_mk03_gate() -> None:
    """Fail closed unless this independently invoked seed was explicitly enabled."""
    if os.environ.get("MK03_SEED_ALLOWED", "false").lower() != "true":
        raise RuntimeError("MK03 seeding is disabled; set MK03_SEED_ALLOWED=true explicitly.")
    app_env = os.environ.get("APP_ENV", "development").lower()
    production_allowed = os.environ.get("MK03_SEED_ALLOW_PRODUCTION", "false").lower() == "true"
    if app_env == "production" and not production_allowed:
        raise RuntimeError(
            "Production MK03 seeding requires MK03_SEED_ALLOW_PRODUCTION=true in addition to "
            "the normal gate."
        )
    if os.environ.get("DEMO_FACTORY_CODE", "DEMO-JOBSHOP") != "DEMO-JOBSHOP":
        raise RuntimeError("The MK03 seed only targets DEMO_FACTORY_CODE=DEMO-JOBSHOP.")


def load_dataset() -> HumanizedFjspDataset:
    instance = parse_fjsp(MK03_PATH.read_text(encoding="utf-8"), name="mk03")
    return synthesize_mk03(instance)


def _assert_target_factory(connection: Connection) -> None:
    code = connection.execute(
        text("select code from public.factories where id = :factory_id and active"),
        {"factory_id": MK03_FACTORY_ID},
    ).scalar_one_or_none()
    if code != "DEMO-JOBSHOP":
        raise RuntimeError(
            "The active DEMO-JOBSHOP factory is missing; apply the canonical seed first."
        )


def _resolve_admin_user(engine: Engine, override: UUID | None) -> UUID:
    with engine.connect() as connection:
        result = connection.execute(
            text(
                """
                select p.id
                from public.profiles p
                join public.factory_members m on m.user_id = p.id
                where m.factory_id = :factory_id and m.role = 'ADMIN'
                  and m.active and p.active
                  and (cast(:override as uuid) is null or p.id = cast(:override as uuid))
                order by p.id
                limit 1
                """
            ),
            {"factory_id": MK03_FACTORY_ID, "override": override},
        ).scalar_one_or_none()
    if result is None:
        detail = " matching --admin-user-id" if override is not None else ""
        raise RuntimeError(
            f"No active DEMO-JOBSHOP ADMIN profile{detail} exists. Run seed_demo.py with "
            "configured Auth users first, or pass an existing admin profile UUID."
        )
    return UUID(str(result))


def _seed_master_data(connection: Connection, dataset: HumanizedFjspDataset) -> None:
    _assert_target_factory(connection)
    connection.execute(
        text(
            """
            insert into public.resource_calendars (
                id, factory_id, name, timezone, weekly_pattern, active
            ) values (
                md5(:key)::uuid, :factory_id, :name, :timezone,
                cast(:weekly_pattern as jsonb), true
            )
            on conflict (id) do update set
                name = excluded.name,
                timezone = excluded.timezone,
                weekly_pattern = excluded.weekly_pattern,
                active = true
            """
        ),
        {
            "key": dataset.calendar.key,
            "factory_id": MK03_FACTORY_ID,
            "name": dataset.calendar.name,
            "timezone": dataset.calendar.timezone,
            "weekly_pattern": json.dumps(dataset.calendar.weekly_pattern(), sort_keys=True),
        },
    )
    connection.execute(
        text(
            """
            insert into public.skills (id, factory_id, code, name, description, active)
            values (md5(:key)::uuid, :factory_id, :code, :name, :description, true)
            on conflict (id) do update set
                code = excluded.code,
                name = excluded.name,
                description = excluded.description,
                active = true
            """
        ),
        [
            {
                "key": skill.key,
                "factory_id": MK03_FACTORY_ID,
                "code": skill.code,
                "name": skill.name,
                "description": skill.description,
            }
            for skill in dataset.skills
        ],
    )
    connection.execute(
        text(
            """
            insert into public.machines (
                id, factory_id, machine_code, name, machine_type, calendar_id,
                hourly_cost_paise, default_setup_minutes, active, notes
            ) values (
                md5(:key)::uuid, :factory_id, :code, :name, :machine_type,
                md5(:calendar_key)::uuid, :hourly_cost, :setup_minutes, true,
                'MK03-SYNTHETIC-RESOURCE'
            )
            on conflict (id) do update set
                machine_code = excluded.machine_code,
                name = excluded.name,
                machine_type = excluded.machine_type,
                calendar_id = excluded.calendar_id,
                hourly_cost_paise = excluded.hourly_cost_paise,
                default_setup_minutes = excluded.default_setup_minutes,
                active = true,
                notes = excluded.notes
            """
        ),
        [
            {
                "key": machine.key,
                "factory_id": MK03_FACTORY_ID,
                "code": machine.code,
                "name": machine.name,
                "machine_type": machine.machine_type,
                "calendar_key": dataset.calendar.key,
                "hourly_cost": machine.hourly_cost_paise,
                "setup_minutes": machine.default_setup_minutes,
            }
            for machine in dataset.machines
        ],
    )
    connection.execute(
        text(
            """
            insert into public.workers (
                id, factory_id, worker_code, display_name, calendar_id,
                regular_capacity_minutes_per_day, max_overtime_minutes_per_day,
                hourly_cost_paise, risk_exposure_limit_per_day, active, notes
            ) values (
                md5(:key)::uuid, :factory_id, :code, :display_name,
                md5(:calendar_key)::uuid, :regular_capacity, :overtime_capacity,
                :hourly_cost, :risk_limit, true, 'MK03-SYNTHETIC-WORKER'
            )
            on conflict (id) do update set
                worker_code = excluded.worker_code,
                display_name = excluded.display_name,
                calendar_id = excluded.calendar_id,
                regular_capacity_minutes_per_day = excluded.regular_capacity_minutes_per_day,
                max_overtime_minutes_per_day = excluded.max_overtime_minutes_per_day,
                hourly_cost_paise = excluded.hourly_cost_paise,
                risk_exposure_limit_per_day = excluded.risk_exposure_limit_per_day,
                active = true,
                notes = excluded.notes
            """
        ),
        [
            {
                "key": worker.key,
                "factory_id": MK03_FACTORY_ID,
                "code": worker.code,
                "display_name": worker.display_name,
                "calendar_key": dataset.calendar.key,
                "regular_capacity": worker.regular_capacity_minutes_per_day,
                "overtime_capacity": worker.max_overtime_minutes_per_day,
                "hourly_cost": worker.hourly_cost_paise,
                "risk_limit": worker.risk_exposure_limit_per_day,
            }
            for worker in dataset.workers
        ],
    )
    skill_key_by_code = {skill.code: skill.key for skill in dataset.skills}
    connection.execute(
        text(
            """
            insert into public.worker_skills (
                factory_id, worker_id, skill_id, level, certified_until
            ) values (
                :factory_id, md5(:worker_key)::uuid, md5(:skill_key)::uuid,
                :level, :certified_until
            )
            on conflict (worker_id, skill_id) do update set
                level = excluded.level,
                certified_until = excluded.certified_until
            """
        ),
        [
            {
                "factory_id": MK03_FACTORY_ID,
                "worker_key": worker.key,
                "skill_key": skill_key_by_code[worker_skill.skill_code],
                "level": worker_skill.level,
                "certified_until": worker_skill.certified_until,
            }
            for worker in dataset.workers
            for worker_skill in worker.skills
        ],
    )
    connection.execute(
        text(
            """
            insert into public.products (
                id, factory_id, product_code, name, family_code, route_version, active
            ) values (
                md5(:key)::uuid, :factory_id, :code, :name, :family_code, 1, true
            )
            on conflict (id) do update set
                product_code = excluded.product_code,
                name = excluded.name,
                family_code = excluded.family_code,
                active = true
            """
        ),
        [
            {
                "key": product.key,
                "factory_id": MK03_FACTORY_ID,
                "code": product.code,
                "name": product.name,
                "family_code": product.family_code,
            }
            for product in dataset.products
        ],
    )
    connection.execute(
        text(
            """
            insert into public.product_operations (
                id, factory_id, product_id, sequence_no, operation_code, name,
                ergonomic_risk_score, notes
            ) values (
                md5(:key)::uuid, :factory_id, md5(:product_key)::uuid, :sequence_no,
                :code, :name, :risk_score, :notes
            )
            on conflict (id) do update set
                sequence_no = excluded.sequence_no,
                operation_code = excluded.operation_code,
                name = excluded.name,
                ergonomic_risk_score = excluded.ergonomic_risk_score,
                notes = excluded.notes
            """
        ),
        [
            {
                "key": operation.key,
                "factory_id": MK03_FACTORY_ID,
                "product_key": product.key,
                "sequence_no": operation.sequence_no,
                "code": operation.code,
                "name": operation.name,
                "risk_score": operation.ergonomic_risk_score,
                "notes": f"MK03-ARCHETYPE-T{operation.archetype_index:02d}",
            }
            for product in dataset.products
            for operation in product.operations
        ],
    )
    machine_key_by_code = {machine.code: machine.key for machine in dataset.machines}
    connection.execute(
        text(
            """
            insert into public.operation_machine_options (
                id, factory_id, product_operation_id, machine_id,
                setup_minutes, run_minutes_per_unit, active
            ) values (
                md5(:key)::uuid, :factory_id, md5(:operation_key)::uuid,
                md5(:machine_key)::uuid, :setup_minutes, :run_minutes, true
            )
            on conflict (id) do update set
                machine_id = excluded.machine_id,
                setup_minutes = excluded.setup_minutes,
                run_minutes_per_unit = excluded.run_minutes_per_unit,
                active = true
            """
        ),
        [
            {
                "key": option.key,
                "factory_id": MK03_FACTORY_ID,
                "operation_key": operation.key,
                "machine_key": machine_key_by_code[option.machine_code],
                "setup_minutes": option.setup_minutes,
                "run_minutes": option.run_minutes_per_unit,
            }
            for product in dataset.products
            for operation in product.operations
            for option in operation.machine_options
        ],
    )
    connection.execute(
        text(
            """
            insert into public.operation_skill_requirements (
                factory_id, product_operation_id, skill_id, minimum_level
            ) values (
                :factory_id, md5(:operation_key)::uuid, md5(:skill_key)::uuid,
                :minimum_level
            )
            on conflict (product_operation_id, skill_id) do update set
                minimum_level = excluded.minimum_level
            """
        ),
        [
            {
                "factory_id": MK03_FACTORY_ID,
                "operation_key": operation.key,
                "skill_key": skill_key_by_code[operation.skill_code],
                "minimum_level": operation.minimum_skill_level,
            }
            for product in dataset.products
            for operation in product.operations
        ],
    )
    product_key_by_code = {product.code: product.key for product in dataset.products}
    connection.execute(
        text(
            """
            insert into public.orders (
                id, factory_id, order_code, product_id, quantity, release_at,
                material_ready_at, due_at, priority, late_penalty_paise_per_minute,
                status, routing_version_snapshot, routing_snapshot, notes
            ) values (
                md5(:key)::uuid, :factory_id, :code, md5(:product_key)::uuid, 1,
                :release_at, :material_ready_at, :due_at, :priority, :late_penalty,
                'DRAFT', 1, '{}'::jsonb, :notes
            )
            on conflict (id) do update set
                order_code = excluded.order_code,
                product_id = excluded.product_id,
                quantity = excluded.quantity,
                release_at = excluded.release_at,
                material_ready_at = excluded.material_ready_at,
                due_at = excluded.due_at,
                priority = excluded.priority,
                late_penalty_paise_per_minute = excluded.late_penalty_paise_per_minute,
                notes = excluded.notes
            """
        ),
        [
            {
                "key": order.key,
                "factory_id": MK03_FACTORY_ID,
                "code": order.code,
                "product_key": product_key_by_code[order.product_code],
                "release_at": order.release_at,
                "material_ready_at": order.material_ready_at,
                "due_at": order.due_at,
                "priority": order.priority,
                "late_penalty": order.late_penalty_paise_per_minute,
                "notes": order.notes,
            }
            for order in dataset.orders
        ],
    )


def _release_orders(engine: Engine, dataset: HumanizedFjspDataset, admin_user_id: UUID) -> int:
    released = 0
    for order in dataset.orders:
        order_id = UUID(bytes=hashlib.md5(order.key.encode(), usedforsecurity=False).digest())
        try:
            release_order(
                engine,
                factory_id=MK03_FACTORY_ID,
                order_id=order_id,
                user_id=admin_user_id,
                request_id=uuid4(),
            )
            released += 1
        except AppError as error:
            if error.code != "ORDER_ALREADY_RELEASED":
                raise
    return released


def _target_ids(connection: Connection, table: str, code_column: str) -> list[UUID]:
    rows = connection.execute(
        text(
            f"select id from public.{table} "
            f"where factory_id = :factory_id and {code_column} like 'MK03-%'"
        ),
        {"factory_id": MK03_FACTORY_ID},
    ).scalars()
    return [UUID(str(item)) for item in rows]


def reset_mk03(engine: Engine) -> dict[str, int]:
    """Remove only MK03-prefixed data and schedule artifacts in reverse FK order."""
    deleted: dict[str, int] = {}
    with engine.begin() as connection:
        order_ids = _target_ids(connection, "orders", "order_code")
        product_ids = _target_ids(connection, "products", "product_code")
        worker_ids = _target_ids(connection, "workers", "worker_code")
        machine_ids = _target_ids(connection, "machines", "machine_code")
        skill_ids = _target_ids(connection, "skills", "code")
        calendar_ids = [
            UUID(str(item))
            for item in connection.execute(
                text(
                    "select id from public.resource_calendars "
                    "where factory_id = :factory_id and name like 'MK03-%'"
                ),
                {"factory_id": MK03_FACTORY_ID},
            ).scalars()
        ]
        operation_ids = (
            [
                UUID(str(item))
                for item in connection.execute(
                    text(
                        "select id from public.product_operations "
                        "where factory_id = :factory_id and product_id = any(:product_ids)"
                    ),
                    {"factory_id": MK03_FACTORY_ID, "product_ids": product_ids},
                ).scalars()
            ]
            if product_ids
            else []
        )
        schedule_ids = [
            UUID(str(item))
            for item in connection.execute(
                text(
                    """
                    with recursive targets(id) as (
                        select id from public.schedule_runs
                        where factory_id = :factory_id
                          and problem_snapshot::text like '%MK03-O%'
                        union
                        select child.id
                        from public.schedule_runs child
                        join targets parent on child.source_schedule_run_id = parent.id
                        where child.factory_id = :factory_id
                    )
                    select id from targets
                    """
                ),
                {"factory_id": MK03_FACTORY_ID},
            ).scalars()
        ]
        if schedule_ids:
            immutable_schedule_count = int(
                connection.execute(
                    text(
                        """
                        select count(*) from public.schedule_runs
                        where factory_id = :factory_id and id = any(:schedule_ids)
                          and status in (
                            'OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'TIME_LIMIT_NO_SOLUTION',
                            'MODEL_INVALID', 'FAILED', 'ARCHIVED'
                          )
                        """
                    ),
                    {"factory_id": MK03_FACTORY_ID, "schedule_ids": schedule_ids},
                ).scalar_one()
            )
            if immutable_schedule_count:
                raise RuntimeError(
                    "MK03 reset refused: completed schedule artifacts are immutable. Preserve "
                    "hosted evidence; for disposable local data, use `supabase db reset`."
                )

        def remove(label: str, statement: str, parameters: dict[str, object]) -> None:
            result = connection.execute(text(statement), parameters)
            deleted[label] = result.rowcount

        if schedule_ids:
            params: dict[str, object] = {
                "factory_id": MK03_FACTORY_ID,
                "schedule_ids": schedule_ids,
            }
            remove(
                "simulation_runs",
                "delete from public.simulation_runs where factory_id = :factory_id "
                "and schedule_run_id = any(:schedule_ids)",
                params,
            )
            remove(
                "disruptions",
                "delete from public.disruptions where factory_id = :factory_id "
                "and source_schedule_run_id = any(:schedule_ids)",
                params,
            )
            remove(
                "scheduled_operations",
                "delete from public.scheduled_operations where factory_id = :factory_id "
                "and schedule_run_id = any(:schedule_ids)",
                params,
            )
            remove(
                "schedule_metrics",
                "delete from public.schedule_metrics where factory_id = :factory_id "
                "and schedule_run_id = any(:schedule_ids)",
                params,
            )
            remove(
                "idempotency_records",
                "delete from public.idempotency_records where factory_id = :factory_id "
                "and (result_id = any(:schedule_ids) or idempotency_key like 'MK03-%')",
                params,
            )
            remove(
                "schedule_runs",
                "delete from public.schedule_runs where factory_id = :factory_id "
                "and id = any(:schedule_ids)",
                params,
            )
        if order_ids:
            order_params: dict[str, object] = {
                "factory_id": MK03_FACTORY_ID,
                "order_ids": order_ids,
            }
            remove(
                "order_operations",
                "delete from public.order_operations where factory_id = :factory_id "
                "and order_id = any(:order_ids)",
                order_params,
            )
            remove(
                "orders",
                "delete from public.orders where factory_id = :factory_id and id = any(:order_ids)",
                order_params,
            )
        if operation_ids:
            operation_params: dict[str, object] = {
                "factory_id": MK03_FACTORY_ID,
                "operation_ids": operation_ids,
            }
            remove(
                "operation_skill_requirements",
                "delete from public.operation_skill_requirements where factory_id = :factory_id "
                "and product_operation_id = any(:operation_ids)",
                operation_params,
            )
            remove(
                "operation_machine_options",
                "delete from public.operation_machine_options where factory_id = :factory_id "
                "and product_operation_id = any(:operation_ids)",
                operation_params,
            )
            remove(
                "product_operations",
                "delete from public.product_operations where factory_id = :factory_id "
                "and id = any(:operation_ids)",
                operation_params,
            )
        if product_ids:
            remove(
                "products",
                "delete from public.products where factory_id = :factory_id "
                "and id = any(:product_ids)",
                {"factory_id": MK03_FACTORY_ID, "product_ids": product_ids},
            )
        if worker_ids or skill_ids:
            remove(
                "worker_skills",
                "delete from public.worker_skills where factory_id = :factory_id "
                "and (worker_id = any(:worker_ids) or skill_id = any(:skill_ids))",
                {
                    "factory_id": MK03_FACTORY_ID,
                    "worker_ids": worker_ids,
                    "skill_ids": skill_ids,
                },
            )
        for label, table, ids in (
            ("workers", "workers", worker_ids),
            ("machines", "machines", machine_ids),
            ("skills", "skills", skill_ids),
        ):
            if ids:
                remove(
                    label,
                    f"delete from public.{table} where factory_id = :factory_id and id = any(:ids)",
                    {"factory_id": MK03_FACTORY_ID, "ids": ids},
                )
        if calendar_ids:
            remove(
                "calendar_exceptions",
                "delete from public.calendar_exceptions where factory_id = :factory_id "
                "and calendar_id = any(:calendar_ids)",
                {"factory_id": MK03_FACTORY_ID, "calendar_ids": calendar_ids},
            )
            remove(
                "resource_calendars",
                "delete from public.resource_calendars where factory_id = :factory_id "
                "and id = any(:calendar_ids)",
                {"factory_id": MK03_FACTORY_ID, "calendar_ids": calendar_ids},
            )
    return deleted


def seed_mk03(engine: Engine, dataset: HumanizedFjspDataset, admin_user_id: UUID) -> int:
    with engine.begin() as connection:
        _seed_master_data(connection, dataset)
    return _release_orders(engine, dataset, admin_user_id)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--admin-user-id", type=UUID)
    args = parser.parse_args()
    require_mk03_gate()
    dataset = load_dataset()
    if args.dry_run:
        print(
            "MK03 dry run passed: "
            f"{len(dataset.products)} jobs, {len(dataset.operations)} operations, "
            f"{dataset.machine_option_count} machine options, "
            f"{dataset.candidate_count} candidates, "
            f"{dataset.total_work_minutes} cheapest-option work minutes, "
            f"{dataset.workers[0].regular_capacity_minutes_per_day} regular minutes/worker, "
            f"{dataset.workers[0].risk_exposure_limit_per_day} risk limit/worker."
        )
        return 0

    engine = create_engine(database_url(), pool_pre_ping=False)
    try:
        # Production may intentionally contain only the factory/memberships after a controlled
        # purge. MK03 is independently verified below; unrelated canonical demo counts are not a
        # prerequisite, but schema, RLS, grants, indexes, metadata and migration integrity remain
        # required.
        verify(engine, seed_count_mode="skip")
        if args.reset:
            deleted = reset_mk03(engine)
            print(f"MK03 reset complete: {sum(deleted.values())} prefix-scoped rows removed.")
        admin_user_id = _resolve_admin_user(engine, args.admin_user_id)
        newly_released = seed_mk03(engine, dataset, admin_user_id)
    finally:
        engine.dispose()
    print(
        "MK03 seed complete: 1 calendar, 8 machines, 8 skills, 6 workers, "
        "15 products/orders, 150 released operations; "
        f"{newly_released} order(s) newly released and "
        f"{len(dataset.orders) - newly_released} already released."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
