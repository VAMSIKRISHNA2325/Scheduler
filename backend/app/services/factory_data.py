"""Read-only factory-scoped master/dashboard repository services."""

from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

from sqlalchemy import Engine, text

from app.api.v1.persistence_models import (
    FactoryDashboard,
    FactorySummary,
    MachineOptionWrite,
    OrderDetail,
    ProductDetail,
    ProductOperationWrite,
    ResourceListItem,
    SkillRequirementWrite,
)
from app.auth.principal import CurrentPrincipal
from app.core.errors import AppError

ResourceName = Literal["skills", "calendars", "machines", "workers", "products", "orders"]
RESOURCE_CONFIG: dict[ResourceName, tuple[str, str, str, tuple[str, ...]]] = {
    "skills": ("skills", "code", "name", ("description",)),
    "calendars": ("resource_calendars", "name", "name", ("timezone", "weekly_pattern")),
    "machines": (
        "machines",
        "machine_code",
        "name",
        ("machine_type", "calendar_id", "hourly_cost_paise", "default_setup_minutes"),
    ),
    "workers": (
        "workers",
        "worker_code",
        "display_name",
        (
            "calendar_id",
            "regular_capacity_minutes_per_day",
            "max_overtime_minutes_per_day",
            "hourly_cost_paise",
            "risk_exposure_limit_per_day",
        ),
    ),
    "products": ("products", "product_code", "name", ("family_code", "route_version")),
    "orders": (
        "orders",
        "order_code",
        "order_code",
        (
            "product_id",
            "quantity",
            "release_at",
            "material_ready_at",
            "due_at",
            "priority",
            "status",
        ),
    ),
}


def list_factories(principal: CurrentPrincipal) -> list[FactorySummary]:
    return [
        FactorySummary(
            id=item.factory_id,
            code=item.factory_code,
            name=item.factory_name,
            timezone=item.timezone,
            currency_code=item.currency_code,
            role=item.role.value,
            demo=item.factory_code == "DEMO-JOBSHOP",
        )
        for item in principal.memberships
    ]


def get_dashboard(
    engine: Engine, principal: CurrentPrincipal, factory_id: UUID
) -> FactoryDashboard:
    membership = principal.membership_for(factory_id)
    if membership is None:
        raise AppError("NOT_FOUND", "Factory was not found.", 404)
    with engine.connect() as connection:
        dashboard = (
            connection.execute(
                text(
                    """
                select
                    f.id,
                    f.code,
                    f.name,
                    f.timezone,
                    f.currency_code,
                    (
                        select count(*) from public.resource_calendars
                        where factory_id = f.id
                    ) as calendar_count,
                    (
                        select count(*) from public.machines
                        where factory_id = f.id
                    ) as machine_count,
                    (
                        select count(*) from public.workers
                        where factory_id = f.id
                    ) as worker_count,
                    (
                        select count(*) from public.products
                        where factory_id = f.id
                    ) as product_count,
                    (
                        select count(*) from public.orders
                        where factory_id = f.id
                    ) as order_count,
                    (
                        select count(*) from public.schedule_runs
                        where factory_id = f.id and status <> 'ARCHIVED'
                    ) as schedule_run_count,
                    (
                        select count(*) from public.disruptions
                        where factory_id = f.id
                    ) as disruption_count,
                    (
                        select status from public.schedule_runs
                        where factory_id = f.id and status <> 'ARCHIVED'
                        order by created_at desc, id desc
                        limit 1
                    ) as latest_schedule_status,
                    (
                        select id from public.schedule_runs
                        where factory_id = f.id and is_published and status <> 'ARCHIVED'
                        limit 1
                    ) as current_published_schedule_id
                from public.factories f
                where f.id = :factory_id and f.active
                """
                ),
                {"factory_id": factory_id},
            )
            .mappings()
            .one_or_none()
        )
    if dashboard is None:
        raise AppError("NOT_FOUND", "Factory was not found.", 404)
    return FactoryDashboard(
        factory=FactorySummary(
            id=dashboard["id"],
            code=dashboard["code"],
            name=dashboard["name"],
            timezone=dashboard["timezone"],
            currency_code=dashboard["currency_code"],
            role=membership.role.value,
            demo=dashboard["code"] == "DEMO-JOBSHOP",
        ),
        counts={
            "calendars": int(dashboard["calendar_count"]),
            "machines": int(dashboard["machine_count"]),
            "workers": int(dashboard["worker_count"]),
            "products": int(dashboard["product_count"]),
            "orders": int(dashboard["order_count"]),
            "schedule_runs": int(dashboard["schedule_run_count"]),
            "disruptions": int(dashboard["disruption_count"]),
        },
        current_published_schedule_id=dashboard["current_published_schedule_id"],
        latest_schedule_status=(
            str(dashboard["latest_schedule_status"])
            if dashboard["latest_schedule_status"] is not None
            else None
        ),
    )


def list_resources(
    engine: Engine,
    factory_id: UUID,
    resource: ResourceName,
    *,
    active: bool | None = None,
    limit: int = 100,
) -> list[ResourceListItem]:
    table, code_column, name_column, attributes = RESOURCE_CONFIG[resource]
    has_active = resource != "orders"
    active_filter = "" if active is None or not has_active else " and active = :active"
    selected = ", ".join(
        (
            "id",
            f"{code_column} as resource_code",
            f"{name_column} as resource_name",
            "active" if has_active else "true as active",
            *attributes,
        )
    )
    statement = text(
        f"select {selected} from public.{table} "
        f"where factory_id = :factory_id{active_filter} "
        f"order by {code_column}, id limit :limit"
    )
    parameters: dict[str, Any] = {"factory_id": factory_id, "limit": limit}
    if active is not None and has_active:
        parameters["active"] = active
    with engine.connect() as connection:
        rows = connection.execute(statement, parameters).mappings().all()
    return [
        ResourceListItem(
            id=row["id"],
            code=str(row["resource_code"]),
            name=str(row["resource_name"]),
            active=row["active"],
            attributes={column: row[column] for column in attributes},
        )
        for row in rows
    ]


def get_product_detail(engine: Engine, factory_id: UUID, product_id: UUID) -> ProductDetail:
    with engine.connect() as connection:
        product = (
            connection.execute(
                text(
                    """
                    select id, product_code as code, name, family_code, route_version, active
                    from public.products
                    where factory_id = :factory_id and id = :product_id
                    """
                ),
                {"factory_id": factory_id, "product_id": product_id},
            )
            .mappings()
            .one_or_none()
        )
        if product is None:
            raise AppError("NOT_FOUND", "Product was not found.", 404)
        operation_rows = (
            connection.execute(
                text(
                    """
                    select id, operation_code, name, ergonomic_risk_score, notes
                    from public.product_operations
                    where factory_id = :factory_id and product_id = :product_id
                    order by sequence_no, id
                    """
                ),
                {"factory_id": factory_id, "product_id": product_id},
            )
            .mappings()
            .all()
        )
        operations: list[ProductOperationWrite] = []
        for operation in operation_rows:
            options = (
                connection.execute(
                    text(
                        """
                        select machine_id, setup_minutes, run_minutes_per_unit
                        from public.operation_machine_options
                        where factory_id = :factory_id and product_operation_id = :operation_id
                          and active
                        order by machine_id
                        """
                    ),
                    {"factory_id": factory_id, "operation_id": operation["id"]},
                )
                .mappings()
                .all()
            )
            requirements = (
                connection.execute(
                    text(
                        """
                        select skill_id, minimum_level
                        from public.operation_skill_requirements
                        where factory_id = :factory_id and product_operation_id = :operation_id
                        order by skill_id
                        """
                    ),
                    {"factory_id": factory_id, "operation_id": operation["id"]},
                )
                .mappings()
                .all()
            )
            operations.append(
                ProductOperationWrite(
                    operation_code=operation["operation_code"],
                    name=operation["name"],
                    ergonomic_risk_score=operation["ergonomic_risk_score"],
                    machine_options=tuple(
                        MachineOptionWrite.model_validate(dict(item)) for item in options
                    ),
                    skill_requirements=tuple(
                        SkillRequirementWrite.model_validate(dict(item)) for item in requirements
                    ),
                    notes=operation["notes"],
                )
            )
    return ProductDetail(**dict(product), operations=tuple(operations))


def get_order_detail(engine: Engine, factory_id: UUID, order_id: UUID) -> OrderDetail:
    with engine.connect() as connection:
        row = (
            connection.execute(
                text(
                    """
                    select id, order_code as code, product_id, quantity, release_at,
                        material_ready_at, due_at, priority, late_penalty_paise_per_minute,
                        notes, status, routing_version_snapshot, routing_snapshot
                    from public.orders
                    where factory_id = :factory_id and id = :order_id
                    """
                ),
                {"factory_id": factory_id, "order_id": order_id},
            )
            .mappings()
            .one_or_none()
        )
    if row is None:
        raise AppError("NOT_FOUND", "Order was not found.", 404)
    return OrderDetail.model_validate(dict(row))
