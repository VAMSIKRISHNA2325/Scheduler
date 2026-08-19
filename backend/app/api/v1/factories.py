"""Thin factory-scoped data and persisted scheduling routes."""

from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import Engine

from app.api.contracts import ApiMeta, SuccessEnvelope
from app.api.v1.persistence_models import (
    AuditEntry,
    CalendarExceptionDetail,
    CalendarExceptionWrite,
    CalendarWrite,
    FactoryDashboard,
    FactorySummary,
    ImportCommitRequest,
    ImportCommitResult,
    ImportPreviewRequest,
    ImportPreviewResult,
    MachineWrite,
    OrderDetail,
    OrderReleaseResult,
    OrderWrite,
    PersistedOperation,
    PersistedRecoveryComparison,
    PersistedSimulation,
    ProductDetail,
    ProductWrite,
    PublishResult,
    RecoveryCreateRequest,
    RecoveryPreviewResult,
    ResourceListItem,
    ResourceMutationResult,
    ScheduleCompareRequest,
    ScheduleComparison,
    ScheduleCreateRequest,
    ScheduleExecutionResult,
    ScheduleRunDetail,
    ScheduleRunSummary,
    ScheduleValidationResult,
    SimulationCreateRequest,
    SkillWrite,
    WorkerWrite,
)
from app.auth.dependencies import (
    get_database_engine,
    get_settings,
    require_any_role,
    require_factory_roles,
)
from app.auth.principal import CurrentPrincipal
from app.core.config import Settings
from app.domain.enums import UserRole
from app.services.execution_persistence import (
    get_persisted_simulation,
    preview_recovery,
    run_persisted_recovery,
    run_persisted_recovery_comparison,
    run_persisted_simulation,
)
from app.services.exports import export_schedule_operations
from app.services.factory_data import (
    ResourceName,
    get_dashboard,
    get_order_detail,
    get_product_detail,
    list_factories,
    list_resources,
)
from app.services.imports import ImportType, commit_import, csv_template, preview_import
from app.services.master_data import (
    create_calendar,
    create_calendar_exception,
    create_machine,
    create_order,
    create_product,
    create_skill,
    create_worker,
    deactivate_resource,
    list_calendar_exceptions,
    release_order,
    replace_product_routing,
    update_skill,
)
from app.services.schedule_orchestration import (
    archive_schedule,
    compare_schedules,
    get_schedule,
    list_audit_entries,
    list_schedules,
    publish_schedule,
    run_persisted_schedule,
    validate_persisted_schedule_request,
)

router = APIRouter(prefix="/factories", tags=["factories"])


def meta(request: Request, settings: Settings) -> ApiMeta:
    return ApiMeta(request_id=request.state.request_id, app_version=settings.app_version)


@router.get("", response_model=SuccessEnvelope[list[FactorySummary]])
def factories_index(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_any_role(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[list[FactorySummary]]:
    return SuccessEnvelope(data=list_factories(principal), meta=meta(request, settings))


@router.get("/{factory_id}", response_model=SuccessEnvelope[FactoryDashboard])
def factory_dashboard(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[FactoryDashboard]:
    return SuccessEnvelope(
        data=get_dashboard(engine, principal, factory_id),
        meta=meta(request, settings),
    )


def resource_response(
    request: Request,
    settings: Settings,
    engine: Engine,
    factory_id: UUID,
    resource: ResourceName,
    active: bool | None,
) -> SuccessEnvelope[list[ResourceListItem]]:
    return SuccessEnvelope(
        data=list_resources(engine, factory_id, resource, active=active),
        meta=meta(request, settings),
    )


@router.get("/{factory_id}/skills", response_model=SuccessEnvelope[list[ResourceListItem]])
def skills_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    active: bool | None = Query(default=None),
) -> SuccessEnvelope[list[ResourceListItem]]:
    return resource_response(request, settings, engine, factory_id, "skills", active)


@router.get("/{factory_id}/calendars", response_model=SuccessEnvelope[list[ResourceListItem]])
def calendars_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    active: bool | None = Query(default=None),
) -> SuccessEnvelope[list[ResourceListItem]]:
    return resource_response(request, settings, engine, factory_id, "calendars", active)


@router.get(
    "/{factory_id}/calendars/{calendar_id}/exceptions",
    response_model=SuccessEnvelope[list[CalendarExceptionDetail]],
)
def calendar_exceptions_index(
    request: Request,
    factory_id: UUID,
    calendar_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[list[CalendarExceptionDetail]]:
    return SuccessEnvelope(
        data=list_calendar_exceptions(engine, factory_id, calendar_id),
        meta=meta(request, settings),
    )


@router.post(
    "/{factory_id}/calendars/{calendar_id}/exceptions",
    response_model=SuccessEnvelope[CalendarExceptionDetail],
    status_code=201,
)
def calendar_exception_create(
    request: Request,
    factory_id: UUID,
    calendar_id: UUID,
    payload: CalendarExceptionWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[CalendarExceptionDetail]:
    return SuccessEnvelope(
        data=create_calendar_exception(
            engine,
            factory_id,
            calendar_id,
            principal.user_id,
            UUID(request.state.request_id),
            payload,
        ),
        meta=meta(request, settings),
    )


@router.get("/{factory_id}/machines", response_model=SuccessEnvelope[list[ResourceListItem]])
def machines_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    active: bool | None = Query(default=None),
) -> SuccessEnvelope[list[ResourceListItem]]:
    return resource_response(request, settings, engine, factory_id, "machines", active)


@router.get("/{factory_id}/workers", response_model=SuccessEnvelope[list[ResourceListItem]])
def workers_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    active: bool | None = Query(default=None),
) -> SuccessEnvelope[list[ResourceListItem]]:
    return resource_response(request, settings, engine, factory_id, "workers", active)


@router.get("/{factory_id}/products", response_model=SuccessEnvelope[list[ResourceListItem]])
def products_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    active: bool | None = Query(default=None),
) -> SuccessEnvelope[list[ResourceListItem]]:
    return resource_response(request, settings, engine, factory_id, "products", active)


@router.get("/{factory_id}/products/{product_id}", response_model=SuccessEnvelope[ProductDetail])
def product_detail(
    request: Request,
    factory_id: UUID,
    product_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[ProductDetail]:
    return SuccessEnvelope(
        data=get_product_detail(engine, factory_id, product_id), meta=meta(request, settings)
    )


@router.get("/{factory_id}/orders", response_model=SuccessEnvelope[list[ResourceListItem]])
def orders_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    active: bool | None = Query(default=None),
) -> SuccessEnvelope[list[ResourceListItem]]:
    del active
    return resource_response(request, settings, engine, factory_id, "orders", None)


@router.get("/{factory_id}/orders/{order_id}", response_model=SuccessEnvelope[OrderDetail])
def order_detail(
    request: Request,
    factory_id: UUID,
    order_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[OrderDetail]:
    return SuccessEnvelope(
        data=get_order_detail(engine, factory_id, order_id), meta=meta(request, settings)
    )


@router.post(
    "/{factory_id}/skills",
    response_model=SuccessEnvelope[ResourceMutationResult],
    status_code=201,
)
def skill_create(
    request: Request,
    factory_id: UUID,
    payload: SkillWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = create_skill(
        engine, factory_id, principal.user_id, UUID(request.state.request_id), payload
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.patch(
    "/{factory_id}/skills/{skill_id}", response_model=SuccessEnvelope[ResourceMutationResult]
)
def skill_update(
    request: Request,
    factory_id: UUID,
    skill_id: UUID,
    payload: SkillWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = update_skill(
        engine,
        factory_id,
        skill_id,
        principal.user_id,
        UUID(request.state.request_id),
        payload,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/calendars",
    response_model=SuccessEnvelope[ResourceMutationResult],
    status_code=201,
)
def calendar_create(
    request: Request,
    factory_id: UUID,
    payload: CalendarWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = create_calendar(
        engine, factory_id, principal.user_id, UUID(request.state.request_id), payload
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/machines",
    response_model=SuccessEnvelope[ResourceMutationResult],
    status_code=201,
)
def machine_create(
    request: Request,
    factory_id: UUID,
    payload: MachineWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = create_machine(
        engine, factory_id, principal.user_id, UUID(request.state.request_id), payload
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/workers",
    response_model=SuccessEnvelope[ResourceMutationResult],
    status_code=201,
)
def worker_create(
    request: Request,
    factory_id: UUID,
    payload: WorkerWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = create_worker(
        engine, factory_id, principal.user_id, UUID(request.state.request_id), payload
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/products",
    response_model=SuccessEnvelope[ResourceMutationResult],
    status_code=201,
)
def product_create(
    request: Request,
    factory_id: UUID,
    payload: ProductWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = create_product(
        engine, factory_id, principal.user_id, UUID(request.state.request_id), payload
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.patch(
    "/{factory_id}/products/{product_id}",
    response_model=SuccessEnvelope[ResourceMutationResult],
)
def product_routing_replace(
    request: Request,
    factory_id: UUID,
    product_id: UUID,
    payload: ProductWrite,
    # Deliberately not the standard `If-Match` header: that name is a reserved HTTP
    # conditional-request header that intermediaries (observed: Vercel's edge) are entitled to
    # intercept and answer themselves against their own ETag, never forwarding the request to
    # this handler. Our version check is an application-level concern, so it gets a header name
    # no infrastructure layer has a standard reason to act on.
    expected_version: Annotated[int, Header(alias="X-Expected-Version", ge=1)],
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = replace_product_routing(
        engine,
        factory_id,
        product_id,
        expected_version,
        principal.user_id,
        UUID(request.state.request_id),
        payload,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/orders",
    response_model=SuccessEnvelope[ResourceMutationResult],
    status_code=201,
)
def order_create(
    request: Request,
    factory_id: UUID,
    payload: OrderWrite,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ResourceMutationResult]:
    result = create_order(
        engine, factory_id, principal.user_id, UUID(request.state.request_id), payload
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/orders/{order_id}/release",
    response_model=SuccessEnvelope[OrderReleaseResult],
)
def order_release(
    request: Request,
    factory_id: UUID,
    order_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[OrderReleaseResult]:
    result = release_order(
        engine, factory_id, order_id, principal.user_id, UUID(request.state.request_id)
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.delete("/{factory_id}/schedules/{run_id}", status_code=204)
def schedule_archive(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.ADMIN)),
    ],
) -> Response:
    archive_schedule(
        engine,
        factory_id=factory_id,
        run_id=run_id,
        user_id=principal.user_id,
        request_id=UUID(request.state.request_id),
    )
    return Response(status_code=204)


@router.delete("/{factory_id}/{resource}/{resource_id}", status_code=204)
def resource_deactivate(
    request: Request,
    factory_id: UUID,
    resource: Literal["skills", "resource_calendars", "machines", "workers", "products"],
    resource_id: UUID,
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> Response:
    deactivate_resource(
        engine,
        factory_id,
        resource,
        resource_id,
        principal.user_id,
        UUID(request.state.request_id),
    )
    return Response(status_code=204)


@router.get("/{factory_id}/imports/templates/{import_type}")
def import_template(
    factory_id: UUID,
    import_type: ImportType,
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> Response:
    del factory_id
    return Response(
        content=csv_template(import_type),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{import_type}-template.csv"'},
    )


@router.post(
    "/{factory_id}/imports/preview",
    response_model=SuccessEnvelope[ImportPreviewResult],
)
def import_preview(
    request: Request,
    factory_id: UUID,
    payload: ImportPreviewRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ImportPreviewResult]:
    result = preview_import(engine, factory_id, principal.user_id, payload)
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/imports/commit",
    response_model=SuccessEnvelope[ImportCommitResult],
)
def import_commit(
    request: Request,
    factory_id: UUID,
    payload: ImportCommitRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ImportCommitResult]:
    result = commit_import(
        engine,
        factory_id,
        principal.user_id,
        UUID(request.state.request_id),
        payload.import_token,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/schedules/validate",
    response_model=SuccessEnvelope[ScheduleValidationResult],
)
def validate_factory_schedule(
    request: Request,
    factory_id: UUID,
    payload: ScheduleCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[ScheduleValidationResult]:
    result = validate_persisted_schedule_request(engine, factory_id=factory_id, request=payload)
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/schedules",
    response_model=SuccessEnvelope[ScheduleExecutionResult],
    status_code=201,
)
def create_factory_schedule(
    request: Request,
    factory_id: UUID,
    payload: ScheduleCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN)),
    ],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=160)],
) -> SuccessEnvelope[ScheduleExecutionResult]:
    result = run_persisted_schedule(
        engine,
        factory_id=factory_id,
        user_id=principal.user_id,
        request_id=UUID(request.state.request_id),
        idempotency_key=idempotency_key,
        request=payload,
        maximum_active_per_user=settings.max_active_solves_per_user,
        maximum_active_per_factory=settings.max_active_solves_per_factory,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.get("/{factory_id}/schedules", response_model=SuccessEnvelope[list[ScheduleRunSummary]])
def schedules_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[list[ScheduleRunSummary]]:
    return SuccessEnvelope(data=list_schedules(engine, factory_id), meta=meta(request, settings))


@router.post(
    "/{factory_id}/schedules/compare",
    response_model=SuccessEnvelope[ScheduleComparison],
)
def schedules_compare(
    request: Request,
    factory_id: UUID,
    payload: ScheduleCompareRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[ScheduleComparison]:
    return SuccessEnvelope(
        data=compare_schedules(engine, factory_id, payload.run_ids),
        meta=meta(request, settings),
    )


@router.get(
    "/{factory_id}/schedules/{run_id}",
    response_model=SuccessEnvelope[ScheduleRunDetail],
)
def schedule_detail(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[ScheduleRunDetail]:
    return SuccessEnvelope(
        data=get_schedule(engine, factory_id, run_id), meta=meta(request, settings)
    )


@router.get(
    "/{factory_id}/schedules/{run_id}/operations",
    response_model=SuccessEnvelope[list[PersistedOperation]],
)
def schedule_operations(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[list[PersistedOperation]]:
    detail = get_schedule(engine, factory_id, run_id)
    return SuccessEnvelope(data=detail.operations, meta=meta(request, settings))


@router.post(
    "/{factory_id}/schedules/{run_id}/disruptions/preview",
    response_model=SuccessEnvelope[RecoveryPreviewResult],
)
def recovery_preview(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    payload: RecoveryCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
) -> SuccessEnvelope[RecoveryPreviewResult]:
    return SuccessEnvelope(
        data=preview_recovery(engine, factory_id, run_id, payload),
        meta=meta(request, settings),
    )


@router.post(
    "/{factory_id}/schedules/{run_id}/reschedule",
    response_model=SuccessEnvelope[ScheduleExecutionResult],
    status_code=201,
)
def persisted_recovery_create(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    payload: RecoveryCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=160)],
) -> SuccessEnvelope[ScheduleExecutionResult]:
    result = run_persisted_recovery(
        engine,
        factory_id=factory_id,
        source_run_id=run_id,
        user_id=principal.user_id,
        request_id=UUID(request.state.request_id),
        idempotency_key=idempotency_key,
        request=payload,
        maximum_active_per_user=settings.max_active_solves_per_user,
        maximum_active_per_factory=settings.max_active_solves_per_factory,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/schedules/{run_id}/reschedule/compare-strategies",
    response_model=SuccessEnvelope[PersistedRecoveryComparison],
    status_code=201,
)
def persisted_recovery_compare(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    payload: RecoveryCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=160)],
) -> SuccessEnvelope[PersistedRecoveryComparison]:
    result = run_persisted_recovery_comparison(
        engine,
        factory_id=factory_id,
        source_run_id=run_id,
        user_id=principal.user_id,
        request_id=UUID(request.state.request_id),
        idempotency_key=idempotency_key,
        request=payload,
        maximum_active_per_user=settings.max_active_solves_per_user,
        maximum_active_per_factory=settings.max_active_solves_per_factory,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.post(
    "/{factory_id}/schedules/{run_id}/simulations",
    response_model=SuccessEnvelope[PersistedSimulation],
    status_code=201,
)
def persisted_simulation_create(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    payload: SimulationCreateRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal, Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN))
    ],
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=160)],
) -> SuccessEnvelope[PersistedSimulation]:
    result = run_persisted_simulation(
        engine,
        factory_id=factory_id,
        schedule_run_id=run_id,
        user_id=principal.user_id,
        idempotency_key=idempotency_key,
        request=payload,
        maximum_active_per_user=settings.max_active_solves_per_user,
        maximum_active_per_factory=settings.max_active_solves_per_factory,
    )
    return SuccessEnvelope(data=result, meta=meta(request, settings))


@router.get(
    "/{factory_id}/simulations/{simulation_id}",
    response_model=SuccessEnvelope[PersistedSimulation],
)
def persisted_simulation_detail(
    request: Request,
    factory_id: UUID,
    simulation_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[PersistedSimulation]:
    return SuccessEnvelope(
        data=get_persisted_simulation(engine, factory_id, simulation_id),
        meta=meta(request, settings),
    )


@router.post(
    "/{factory_id}/schedules/{run_id}/publish",
    response_model=SuccessEnvelope[PublishResult],
)
def publish_factory_schedule(
    request: Request,
    factory_id: UUID,
    run_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.PLANNER, UserRole.ADMIN)),
    ],
) -> SuccessEnvelope[PublishResult]:
    publish_schedule(
        engine,
        factory_id=factory_id,
        run_id=run_id,
        user_id=principal.user_id,
        request_id=UUID(request.state.request_id),
    )
    return SuccessEnvelope(data=PublishResult(schedule_run_id=run_id), meta=meta(request, settings))


@router.get("/{factory_id}/schedules/{run_id}/export")
def schedule_export(
    factory_id: UUID,
    run_id: UUID,
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[
        CurrentPrincipal,
        Depends(require_factory_roles(UserRole.VIEWER, UserRole.PLANNER, UserRole.ADMIN)),
    ],
    format: Literal["csv"] = Query(default="csv"),
) -> Response:
    del format
    content = export_schedule_operations(engine, factory_id, run_id)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="schedule-{run_id}-operations.csv"'},
    )


@router.get("/{factory_id}/audit", response_model=SuccessEnvelope[list[AuditEntry]])
def audit_index(
    request: Request,
    factory_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    engine: Annotated[Engine, Depends(get_database_engine)],
    _principal: Annotated[CurrentPrincipal, Depends(require_factory_roles(UserRole.ADMIN))],
    limit: int = Query(default=100, ge=1, le=100),
) -> SuccessEnvelope[list[AuditEntry]]:
    return SuccessEnvelope(
        data=list_audit_entries(engine, factory_id, limit=limit),
        meta=meta(request, settings),
    )
