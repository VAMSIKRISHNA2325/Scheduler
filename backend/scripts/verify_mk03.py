"""Verify the separately invoked MK03 seed without counting other demo rows."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.research.fjsp.human_layer import MK03_FACTORY_ID
from scripts.verify_schema import database_url

EXPECTED_COUNTS = {
    "resource_calendars": 1,
    "machines": 8,
    "skills": 8,
    "workers": 6,
    "worker_skills": 24,
    "products": 15,
    "product_operations": 150,
    "operation_machine_options": 451,
    "operation_skill_requirements": 150,
    "orders": 15,
    "order_operations": 150,
}


def _count(engine: Engine, statement: str) -> int:
    with engine.connect() as connection:
        return int(
            connection.execute(text(statement), {"factory_id": MK03_FACTORY_ID}).scalar_one()
        )


def verify_mk03(engine: Engine) -> dict[str, Any]:
    """Fail closed unless every MK03-prefixed row and released snapshot is present."""
    statements = {
        "resource_calendars": """
            select count(*) from public.resource_calendars
            where factory_id = :factory_id and name like 'MK03-%'
        """,
        "machines": """
            select count(*) from public.machines
            where factory_id = :factory_id and machine_code like 'MK03-%'
        """,
        "skills": """
            select count(*) from public.skills
            where factory_id = :factory_id and code like 'MK03-%'
        """,
        "workers": """
            select count(*) from public.workers
            where factory_id = :factory_id and worker_code like 'MK03-%'
        """,
        "worker_skills": """
            select count(*)
            from public.worker_skills ws
            join public.workers w on w.id = ws.worker_id and w.factory_id = ws.factory_id
            join public.skills s on s.id = ws.skill_id and s.factory_id = ws.factory_id
            where ws.factory_id = :factory_id
              and w.worker_code like 'MK03-%' and s.code like 'MK03-%'
        """,
        "products": """
            select count(*) from public.products
            where factory_id = :factory_id and product_code like 'MK03-%'
        """,
        "product_operations": """
            select count(*)
            from public.product_operations po
            join public.products p on p.id = po.product_id and p.factory_id = po.factory_id
            where po.factory_id = :factory_id and p.product_code like 'MK03-%'
              and po.operation_code like 'MK03-%'
        """,
        "operation_machine_options": """
            select count(*)
            from public.operation_machine_options option
            join public.product_operations po
              on po.id = option.product_operation_id and po.factory_id = option.factory_id
            join public.products p on p.id = po.product_id and p.factory_id = po.factory_id
            join public.machines m
              on m.id = option.machine_id and m.factory_id = option.factory_id
            where option.factory_id = :factory_id and p.product_code like 'MK03-%'
              and m.machine_code like 'MK03-%'
        """,
        "operation_skill_requirements": """
            select count(*)
            from public.operation_skill_requirements requirement
            join public.product_operations po
              on po.id = requirement.product_operation_id
             and po.factory_id = requirement.factory_id
            join public.products p on p.id = po.product_id and p.factory_id = po.factory_id
            join public.skills s
              on s.id = requirement.skill_id and s.factory_id = requirement.factory_id
            where requirement.factory_id = :factory_id and p.product_code like 'MK03-%'
              and s.code like 'MK03-%'
        """,
        "orders": """
            select count(*) from public.orders
            where factory_id = :factory_id and order_code like 'MK03-%'
        """,
        "order_operations": """
            select count(*)
            from public.order_operations oo
            join public.orders o on o.id = oo.order_id and o.factory_id = oo.factory_id
            where oo.factory_id = :factory_id and o.order_code like 'MK03-%'
              and oo.operation_code like 'MK03-%'
        """,
    }
    counts = {name: _count(engine, statement) for name, statement in statements.items()}
    drift = {
        name: {"expected": EXPECTED_COUNTS[name], "actual": count}
        for name, count in counts.items()
        if count != EXPECTED_COUNTS[name]
    }
    if drift:
        raise RuntimeError(f"MK03 prefix-scoped count drift: {drift}")

    released_with_snapshot = _count(
        engine,
        """
        select count(*) from public.orders
        where factory_id = :factory_id and order_code like 'MK03-%'
          and status = 'RELEASED' and routing_snapshot <> '{}'::jsonb
        """,
    )
    operations_with_snapshots = _count(
        engine,
        """
        select count(*)
        from public.order_operations oo
        join public.orders o on o.id = oo.order_id and o.factory_id = oo.factory_id
        where oo.factory_id = :factory_id and o.order_code like 'MK03-%'
          and jsonb_typeof(oo.machine_options_snapshot) = 'array'
          and jsonb_array_length(oo.machine_options_snapshot) > 0
          and jsonb_typeof(oo.skill_requirements_snapshot) = 'array'
          and jsonb_array_length(oo.skill_requirements_snapshot) = 1
        """,
    )
    qualified_operations = _count(
        engine,
        """
        select count(*)
        from public.product_operations po
        join public.products p on p.id = po.product_id and p.factory_id = po.factory_id
        where po.factory_id = :factory_id and p.product_code like 'MK03-%'
          and 3 = (
            select count(*)
            from public.workers w
            where w.factory_id = po.factory_id and w.worker_code like 'MK03-%' and w.active
              and not exists (
                select 1
                from public.operation_skill_requirements requirement
                where requirement.product_operation_id = po.id
                  and not exists (
                    select 1
                    from public.worker_skills ws
                    where ws.worker_id = w.id and ws.skill_id = requirement.skill_id
                      and ws.level >= requirement.minimum_level
                      and (ws.certified_until is null or ws.certified_until >= current_date)
                  )
              )
          )
        """,
    )
    candidate_count = _count(
        engine,
        """
        select sum(jsonb_array_length(oo.machine_options_snapshot) * 3)::integer
        from public.order_operations oo
        join public.orders o on o.id = oo.order_id and o.factory_id = oo.factory_id
        where oo.factory_id = :factory_id and o.order_code like 'MK03-%'
        """,
    )
    if released_with_snapshot != 15:
        raise RuntimeError(
            "Expected 15 released MK03 orders with routing snapshots, "
            f"found {released_with_snapshot}."
        )
    if operations_with_snapshots != 150:
        raise RuntimeError(
            "Expected 150 MK03 order operations with non-empty machine and singleton skill "
            f"snapshots, found {operations_with_snapshots}."
        )
    if qualified_operations != 150:
        raise RuntimeError(
            "Expected exactly three currently qualified synthetic workers for all 150 MK03 "
            f"operations, found {qualified_operations} compliant operations."
        )
    if candidate_count != 1_353:
        raise RuntimeError(f"Expected 1,353 MK03 scheduling candidates, found {candidate_count}.")
    return {
        "counts": counts,
        "releasedWithSnapshot": released_with_snapshot,
        "operationsWithSnapshots": operations_with_snapshots,
        "qualifiedOperations": qualified_operations,
        "candidateCount": candidate_count,
    }


def main() -> int:
    engine = create_engine(database_url(), pool_pre_ping=False)
    try:
        result = verify_mk03(engine)
    finally:
        engine.dispose()
    counts = result["counts"]
    print(
        "MK03 verified: "
        f"{counts['products']} products, {counts['orders']} released orders, "
        f"{counts['order_operations']} operations, "
        f"{counts['operation_machine_options']} options, "
        f"{result['candidateCount']} candidates."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
