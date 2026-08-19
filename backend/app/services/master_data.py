"""Factory-scoped master-data mutations and immutable order release."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import IntegrityError

from app.api.v1.persistence_models import (
    CalendarExceptionDetail,
    CalendarExceptionWrite,
    CalendarWrite,
    MachineWrite,
    OrderReleaseResult,
    OrderWrite,
    ProductOperationWrite,
    ProductWrite,
    ResourceMutationResult,
    SkillWrite,
    WorkerWrite,
)
from app.core.errors import AppError


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def _not_found(resource: str) -> AppError:
    return AppError("NOT_FOUND", f"{resource} was not found in this factory.", 404)


def _integrity_error(exc: IntegrityError) -> AppError:
    message = str(exc.orig).lower()
    if "unique" in message or "duplicate" in message:
        return AppError("DUPLICATE_CODE", "A resource with that code already exists.", 409)
    if "foreign key" in message:
        return AppError(
            "REFERENCE_NOT_FOUND",
            "A referenced resource is missing, inactive, or belongs to another factory.",
            422,
        )
    return AppError("RESOURCE_CONFLICT", "The requested resource change conflicts with data.", 409)


def _audit(
    connection: Connection,
    *,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    action: str,
    entity_type: str,
    entity_id: UUID,
    summary: Mapping[str, Any] | None = None,
) -> None:
    connection.execute(
        text(
            """
            insert into public.audit_logs (
                factory_id, user_id, action, entity_type, entity_id, request_id, summary
            ) values (
                :factory_id, :user_id, :action, :entity_type, :entity_id, :request_id,
                cast(:summary as jsonb)
            )
            """
        ),
        {
            "factory_id": factory_id,
            "user_id": user_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "request_id": request_id,
            "summary": _json(summary or {}),
        },
    )


def _assert_reference(
    connection: Connection,
    factory_id: UUID,
    table: str,
    resource_id: UUID,
    *,
    active: bool = True,
) -> None:
    active_clause = " and active" if active else ""
    found = connection.execute(
        text(
            f"select 1 from public.{table} "
            f"where factory_id = :factory_id and id = :resource_id{active_clause}"
        ),
        {"factory_id": factory_id, "resource_id": resource_id},
    ).scalar_one_or_none()
    if found is None:
        raise _not_found(table.replace("_", " ").title())


def create_skill(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: SkillWrite,
) -> ResourceMutationResult:
    resource_id = uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    insert into public.skills (
                        id, factory_id, code, name, description, active
                    ) values (:id, :factory_id, :code, :name, :description, :active)
                    """
                ),
                {
                    "id": resource_id,
                    "factory_id": factory_id,
                    **payload.model_dump(),
                },
            )
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="SKILL_CREATED",
                entity_type="skill",
                entity_id=resource_id,
                summary={"code": payload.code},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=resource_id, active=payload.active)


def update_skill(
    engine: Engine,
    factory_id: UUID,
    skill_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: SkillWrite,
) -> ResourceMutationResult:
    try:
        with engine.begin() as connection:
            changed = connection.execute(
                text(
                    """
                    update public.skills
                    set code = :code, name = :name, description = :description, active = :active
                    where factory_id = :factory_id and id = :id
                    returning id
                    """
                ),
                {"factory_id": factory_id, "id": skill_id, **payload.model_dump()},
            ).scalar_one_or_none()
            if changed is None:
                raise _not_found("Skill")
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="SKILL_UPDATED",
                entity_type="skill",
                entity_id=skill_id,
                summary={"code": payload.code, "active": payload.active},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=skill_id, active=payload.active)


def create_calendar(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: CalendarWrite,
) -> ResourceMutationResult:
    calendar_id = uuid4()
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    insert into public.resource_calendars (
                        id, factory_id, name, timezone, weekly_pattern, active
                    ) values (
                        :id, :factory_id, :name, :timezone, cast(:weekly_pattern as jsonb), :active
                    )
                    """
                ),
                {
                    "id": calendar_id,
                    "factory_id": factory_id,
                    "name": payload.name,
                    "timezone": payload.timezone,
                    "weekly_pattern": _json(payload.weekly_pattern),
                    "active": payload.active,
                },
            )
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="CALENDAR_CREATED",
                entity_type="resource_calendar",
                entity_id=calendar_id,
                summary={"name": payload.name},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=calendar_id, active=payload.active)


def list_calendar_exceptions(
    engine: Engine, factory_id: UUID, calendar_id: UUID
) -> list[CalendarExceptionDetail]:
    with engine.connect() as connection:
        _assert_reference(connection, factory_id, "resource_calendars", calendar_id, active=False)
        rows = (
            connection.execute(
                text(
                    """
                    select id, calendar_id, action, start_at, end_at, reason_code, note
                    from public.calendar_exceptions
                    where factory_id = :factory_id and calendar_id = :calendar_id
                    order by start_at, end_at, id
                    """
                ),
                {"factory_id": factory_id, "calendar_id": calendar_id},
            )
            .mappings()
            .all()
        )
    return [CalendarExceptionDetail.model_validate(dict(row)) for row in rows]


def create_calendar_exception(
    engine: Engine,
    factory_id: UUID,
    calendar_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: CalendarExceptionWrite,
) -> CalendarExceptionDetail:
    if payload.end_at <= payload.start_at:
        raise AppError(
            "INVALID_INTERVAL",
            "Calendar exception end must be after start under half-open interval semantics.",
            422,
        )
    exception_id = uuid4()
    with engine.begin() as connection:
        _assert_reference(connection, factory_id, "resource_calendars", calendar_id, active=False)
        row = (
            connection.execute(
                text(
                    """
                    insert into public.calendar_exceptions (
                        id, factory_id, calendar_id, action, start_at, end_at, reason_code, note
                    ) values (
                        :id, :factory_id, :calendar_id, :action, :start_at, :end_at,
                        :reason_code, :note
                    )
                    returning id, calendar_id, action, start_at, end_at, reason_code, note
                    """
                ),
                {
                    "id": exception_id,
                    "factory_id": factory_id,
                    "calendar_id": calendar_id,
                    **payload.model_dump(),
                },
            )
            .mappings()
            .one()
        )
        _audit(
            connection,
            factory_id=factory_id,
            user_id=user_id,
            request_id=request_id,
            action="CALENDAR_EXCEPTION_CREATED",
            entity_type="calendar_exception",
            entity_id=exception_id,
            summary={"calendarId": calendar_id, "action": payload.action},
        )
    return CalendarExceptionDetail.model_validate(dict(row))


def create_machine(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: MachineWrite,
) -> ResourceMutationResult:
    machine_id = uuid4()
    try:
        with engine.begin() as connection:
            _assert_reference(connection, factory_id, "resource_calendars", payload.calendar_id)
            connection.execute(
                text(
                    """
                    insert into public.machines (
                        id, factory_id, machine_code, name, machine_type, calendar_id,
                        hourly_cost_paise, default_setup_minutes, notes, active
                    ) values (
                        :id, :factory_id, :code, :name, :machine_type, :calendar_id,
                        :hourly_cost_paise, :default_setup_minutes, :notes, :active
                    )
                    """
                ),
                {"id": machine_id, "factory_id": factory_id, **payload.model_dump()},
            )
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="MACHINE_CREATED",
                entity_type="machine",
                entity_id=machine_id,
                summary={"code": payload.code},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=machine_id, active=payload.active)


def create_worker(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: WorkerWrite,
) -> ResourceMutationResult:
    worker_id = uuid4()
    if len({item.skill_id for item in payload.skills}) != len(payload.skills):
        raise AppError("DUPLICATE_SKILL", "Worker skills must be unique.", 422)
    try:
        with engine.begin() as connection:
            _assert_reference(connection, factory_id, "resource_calendars", payload.calendar_id)
            for skill in payload.skills:
                _assert_reference(connection, factory_id, "skills", skill.skill_id)
            connection.execute(
                text(
                    """
                    insert into public.workers (
                        id, factory_id, worker_code, display_name, calendar_id,
                        regular_capacity_minutes_per_day, max_overtime_minutes_per_day,
                        hourly_cost_paise, risk_exposure_limit_per_day, notes, active
                    ) values (
                        :id, :factory_id, :code, :display_name, :calendar_id,
                        :regular_capacity_minutes, :max_overtime_minutes,
                        :hourly_cost_paise, :ergonomic_exposure_limit, :notes, :active
                    )
                    """
                ),
                {
                    "id": worker_id,
                    "factory_id": factory_id,
                    **payload.model_dump(exclude={"skills"}),
                },
            )
            for skill in payload.skills:
                connection.execute(
                    text(
                        """
                        insert into public.worker_skills (
                            factory_id, worker_id, skill_id, level, certified_until
                        ) values (:factory_id, :worker_id, :skill_id, :level, :certified_until)
                        """
                    ),
                    {
                        "factory_id": factory_id,
                        "worker_id": worker_id,
                        **skill.model_dump(),
                    },
                )
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="WORKER_CREATED",
                entity_type="worker",
                entity_id=worker_id,
                summary={"code": payload.code, "skillCount": len(payload.skills)},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=worker_id, active=payload.active)


def _validate_product_references(
    connection: Connection, factory_id: UUID, operations: Sequence[ProductOperationWrite]
) -> None:
    operation_codes = [item.operation_code for item in operations]
    if len(operation_codes) != len(set(operation_codes)):
        raise AppError("DUPLICATE_OPERATION", "Routing operation codes must be unique.", 422)
    for operation in operations:
        machine_ids = [item.machine_id for item in operation.machine_options]
        skill_ids = [item.skill_id for item in operation.skill_requirements]
        if len(machine_ids) != len(set(machine_ids)) or len(skill_ids) != len(set(skill_ids)):
            raise AppError(
                "DUPLICATE_ROUTING_REFERENCE",
                "Machine options and skill requirements must be unique per operation.",
                422,
            )
        for machine_id in machine_ids:
            _assert_reference(connection, factory_id, "machines", machine_id)
        for skill_id in skill_ids:
            _assert_reference(connection, factory_id, "skills", skill_id)


def _insert_routing(
    connection: Connection,
    factory_id: UUID,
    product_id: UUID,
    operations: Sequence[ProductOperationWrite],
) -> None:
    for sequence_no, operation in enumerate(operations, start=1):
        operation_id = uuid4()
        connection.execute(
            text(
                """
                insert into public.product_operations (
                    id, factory_id, product_id, sequence_no, operation_code, name,
                    ergonomic_risk_score, notes
                ) values (
                    :id, :factory_id, :product_id, :sequence_no, :operation_code, :name,
                    :ergonomic_risk_score, :notes
                )
                """
            ),
            {
                "id": operation_id,
                "factory_id": factory_id,
                "product_id": product_id,
                "sequence_no": sequence_no,
                "operation_code": operation.operation_code,
                "name": operation.name,
                "ergonomic_risk_score": operation.ergonomic_risk_score,
                "notes": operation.notes,
            },
        )
        for option in operation.machine_options:
            connection.execute(
                text(
                    """
                    insert into public.operation_machine_options (
                        factory_id, product_operation_id, machine_id,
                        setup_minutes, run_minutes_per_unit
                    ) values (
                        :factory_id, :operation_id, :machine_id,
                        :setup_minutes, :run_minutes_per_unit
                    )
                    """
                ),
                {"factory_id": factory_id, "operation_id": operation_id, **option.model_dump()},
            )
        for requirement in operation.skill_requirements:
            connection.execute(
                text(
                    """
                    insert into public.operation_skill_requirements (
                        factory_id, product_operation_id, skill_id, minimum_level
                    ) values (:factory_id, :operation_id, :skill_id, :minimum_level)
                    """
                ),
                {
                    "factory_id": factory_id,
                    "operation_id": operation_id,
                    **requirement.model_dump(),
                },
            )


def create_product(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: ProductWrite,
) -> ResourceMutationResult:
    product_id = uuid4()
    try:
        with engine.begin() as connection:
            _validate_product_references(connection, factory_id, payload.operations)
            connection.execute(
                text(
                    """
                    insert into public.products (
                        id, factory_id, product_code, name, family_code, route_version, active
                    ) values (:id, :factory_id, :code, :name, :family_code, 1, :active)
                    """
                ),
                {
                    "id": product_id,
                    "factory_id": factory_id,
                    "code": payload.code,
                    "name": payload.name,
                    "family_code": payload.family_code,
                    "active": payload.active,
                },
            )
            _insert_routing(connection, factory_id, product_id, payload.operations)
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="PRODUCT_CREATED",
                entity_type="product",
                entity_id=product_id,
                summary={"code": payload.code, "routeVersion": 1},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=product_id, version=1, active=payload.active)


def replace_product_routing(
    engine: Engine,
    factory_id: UUID,
    product_id: UUID,
    expected_version: int,
    user_id: UUID,
    request_id: UUID,
    payload: ProductWrite,
) -> ResourceMutationResult:
    try:
        with engine.begin() as connection:
            _validate_product_references(connection, factory_id, payload.operations)
            version = connection.execute(
                text(
                    """
                    update public.products
                    set product_code = :code, name = :name, family_code = :family_code,
                        active = :active, route_version = route_version + 1
                    where factory_id = :factory_id and id = :id
                      and route_version = :expected_version
                    returning route_version
                    """
                ),
                {
                    "factory_id": factory_id,
                    "id": product_id,
                    "expected_version": expected_version,
                    "code": payload.code,
                    "name": payload.name,
                    "family_code": payload.family_code,
                    "active": payload.active,
                },
            ).scalar_one_or_none()
            if version is None:
                exists = connection.execute(
                    text(
                        "select 1 from public.products where factory_id = :factory_id and id = :id"
                    ),
                    {"factory_id": factory_id, "id": product_id},
                ).scalar_one_or_none()
                if exists is None:
                    raise _not_found("Product")
                raise AppError(
                    "VERSION_CONFLICT",
                    "The product routing changed; reload it before saving.",
                    409,
                )
            parameters = {"factory_id": factory_id, "product_id": product_id}
            operation_ids = """
                select id from public.product_operations
                where factory_id = :factory_id and product_id = :product_id
            """
            connection.execute(
                text(
                    "delete from public.operation_skill_requirements "
                    f"where factory_id = :factory_id and product_operation_id in ({operation_ids})"
                ),
                parameters,
            )
            connection.execute(
                text(
                    "delete from public.operation_machine_options "
                    f"where factory_id = :factory_id and product_operation_id in ({operation_ids})"
                ),
                parameters,
            )
            connection.execute(
                text(
                    "delete from public.product_operations "
                    "where factory_id = :factory_id and product_id = :product_id"
                ),
                parameters,
            )
            _insert_routing(connection, factory_id, product_id, payload.operations)
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="PRODUCT_ROUTING_REPLACED",
                entity_type="product",
                entity_id=product_id,
                summary={"routeVersion": version, "operationCount": len(payload.operations)},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=product_id, version=version, active=payload.active)


def create_order(
    engine: Engine,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    payload: OrderWrite,
) -> ResourceMutationResult:
    if payload.due_at <= payload.release_at or payload.material_ready_at < payload.release_at:
        raise AppError(
            "INVALID_ORDER_TIMES",
            "Due time must follow release time and material-ready time cannot precede release.",
            422,
        )
    order_id = uuid4()
    try:
        with engine.begin() as connection:
            _assert_reference(connection, factory_id, "products", payload.product_id)
            version = connection.execute(
                text(
                    "select route_version from public.products "
                    "where factory_id = :factory_id and id = :product_id and active"
                ),
                {"factory_id": factory_id, "product_id": payload.product_id},
            ).scalar_one()
            connection.execute(
                text(
                    """
                    insert into public.orders (
                        id, factory_id, order_code, product_id, quantity, release_at,
                        material_ready_at, due_at, priority, late_penalty_paise_per_minute,
                        status, routing_version_snapshot, routing_snapshot, notes
                    ) values (
                        :id, :factory_id, :code, :product_id, :quantity, :release_at,
                        :material_ready_at, :due_at, :priority, :late_penalty_paise_per_minute,
                        'DRAFT', :route_version, '{}'::jsonb, :notes
                    )
                    """
                ),
                {
                    "id": order_id,
                    "factory_id": factory_id,
                    "route_version": version,
                    **payload.model_dump(),
                },
            )
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="ORDER_CREATED",
                entity_type="order",
                entity_id=order_id,
                summary={"code": payload.code, "status": "DRAFT"},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return ResourceMutationResult(id=order_id)


def _routing_rows(
    connection: Connection, factory_id: UUID, product_id: UUID
) -> list[dict[str, Any]]:
    operations = (
        connection.execute(
            text(
                """
            select id, sequence_no, operation_code, name, ergonomic_risk_score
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
    result: list[dict[str, Any]] = []
    for operation in operations:
        options = (
            connection.execute(
                text(
                    """
                select omo.machine_id, omo.setup_minutes, omo.run_minutes_per_unit
                from public.operation_machine_options omo
                join public.machines m on m.id = omo.machine_id and m.factory_id = omo.factory_id
                where omo.factory_id = :factory_id
                  and omo.product_operation_id = :operation_id and omo.active and m.active
                order by omo.machine_id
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
                select osr.skill_id, s.code as skill_code, osr.minimum_level
                from public.operation_skill_requirements osr
                join public.skills s on s.id = osr.skill_id and s.factory_id = osr.factory_id
                where osr.factory_id = :factory_id
                  and osr.product_operation_id = :operation_id and s.active
                order by s.code, osr.skill_id
                """
                ),
                {"factory_id": factory_id, "operation_id": operation["id"]},
            )
            .mappings()
            .all()
        )
        if not options or not requirements:
            raise AppError(
                "INVALID_ROUTING",
                "Every routing operation needs an active machine option and skill requirement.",
                422,
                {"operationCode": operation["operation_code"]},
            )
        qualified = connection.execute(
            text(
                """
                select count(*)
                from public.workers w
                where w.factory_id = :factory_id and w.active
                  and not exists (
                    select 1 from public.operation_skill_requirements req
                    where req.factory_id = :factory_id
                      and req.product_operation_id = :operation_id
                      and not exists (
                        select 1 from public.worker_skills ws
                        where ws.factory_id = :factory_id and ws.worker_id = w.id
                          and ws.skill_id = req.skill_id and ws.level >= req.minimum_level
                          and (ws.certified_until is null or ws.certified_until >= current_date)
                      )
                  )
                """
            ),
            {"factory_id": factory_id, "operation_id": operation["id"]},
        ).scalar_one()
        if int(qualified) == 0:
            raise AppError(
                "NO_QUALIFIED_WORKER",
                "A routing operation has no currently qualified active worker.",
                422,
                {"operationCode": operation["operation_code"]},
            )
        result.append(
            {
                "sequenceNo": operation["sequence_no"],
                "operationCode": operation["operation_code"],
                "name": operation["name"],
                "ergonomicRiskScore": operation["ergonomic_risk_score"],
                "machineOptions": [
                    {
                        "machineId": str(item["machine_id"]),
                        "setupMinutes": item["setup_minutes"],
                        "runMinutesPerUnit": item["run_minutes_per_unit"],
                    }
                    for item in options
                ],
                "skillRequirements": [
                    {
                        "skillId": str(item["skill_id"]),
                        "skillCode": item["skill_code"],
                        "minimumLevel": item["minimum_level"],
                    }
                    for item in requirements
                ],
            }
        )
    if not result:
        raise AppError("INVALID_ROUTING", "The product routing has no operations.", 422)
    return result


def release_order(
    engine: Engine,
    factory_id: UUID,
    order_id: UUID,
    user_id: UUID,
    request_id: UUID,
) -> OrderReleaseResult:
    try:
        with engine.begin() as connection:
            order = (
                connection.execute(
                    text(
                        """
                    select id, product_id, status
                    from public.orders
                    where factory_id = :factory_id and id = :order_id
                    for update
                    """
                    ),
                    {"factory_id": factory_id, "order_id": order_id},
                )
                .mappings()
                .one_or_none()
            )
            if order is None:
                raise _not_found("Order")
            if str(order["status"]) != "DRAFT":
                raise AppError("ORDER_ALREADY_RELEASED", "The order is already released.", 409)
            product = connection.execute(
                text(
                    """
                    select route_version from public.products
                    where factory_id = :factory_id and id = :product_id and active
                    """
                ),
                {"factory_id": factory_id, "product_id": order["product_id"]},
            ).scalar_one_or_none()
            if product is None:
                raise AppError("INVALID_ROUTING", "The product is inactive or missing.", 422)
            routing = _routing_rows(connection, factory_id, order["product_id"])
            routing_snapshot = {
                "schemaVersion": "1.0",
                "productId": str(order["product_id"]),
                "routeVersion": product,
                "operations": routing,
            }
            connection.execute(
                text(
                    """
                    update public.orders
                    set status = 'RELEASED', routing_version_snapshot = :version,
                        routing_snapshot = cast(:snapshot as jsonb)
                    where factory_id = :factory_id and id = :order_id
                    """
                ),
                {
                    "factory_id": factory_id,
                    "order_id": order_id,
                    "version": product,
                    "snapshot": _json(routing_snapshot),
                },
            )
            for operation in routing:
                connection.execute(
                    text(
                        """
                        insert into public.order_operations (
                            factory_id, order_id, sequence_no, operation_code, operation_name,
                            ergonomic_risk_score, machine_options_snapshot,
                            skill_requirements_snapshot
                        ) values (
                            :factory_id, :order_id, :sequence_no, :operation_code,
                            :operation_name, :risk_score, cast(:machine_options as jsonb),
                            cast(:skill_requirements as jsonb)
                        )
                        """
                    ),
                    {
                        "factory_id": factory_id,
                        "order_id": order_id,
                        "sequence_no": operation["sequenceNo"],
                        "operation_code": operation["operationCode"],
                        "operation_name": operation["name"],
                        "risk_score": operation["ergonomicRiskScore"],
                        "machine_options": _json(operation["machineOptions"]),
                        "skill_requirements": _json(operation["skillRequirements"]),
                    },
                )
            _audit(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                request_id=request_id,
                action="ORDER_RELEASED",
                entity_type="order",
                entity_id=order_id,
                summary={"routeVersion": product, "operationCount": len(routing)},
            )
    except IntegrityError as exc:
        raise _integrity_error(exc) from exc
    return OrderReleaseResult(
        order_id=order_id,
        routing_version=int(product),
        operation_count=len(routing),
    )


def deactivate_resource(
    engine: Engine,
    factory_id: UUID,
    resource: str,
    resource_id: UUID,
    user_id: UUID,
    request_id: UUID,
) -> None:
    allowed = {"skills", "resource_calendars", "machines", "workers", "products"}
    if resource not in allowed:
        raise ValueError("Unsupported deactivation resource.")
    with engine.begin() as connection:
        changed = connection.execute(
            text(
                f"update public.{resource} set active = false "
                "where factory_id = :factory_id and id = :id returning id"
            ),
            {"factory_id": factory_id, "id": resource_id},
        ).scalar_one_or_none()
        if changed is None:
            raise _not_found(resource.replace("_", " ").title())
        _audit(
            connection,
            factory_id=factory_id,
            user_id=user_id,
            request_id=request_id,
            action="RESOURCE_DEACTIVATED",
            entity_type=resource,
            entity_id=resource_id,
        )
