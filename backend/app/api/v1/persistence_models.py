"""Factory-scoped persistence API contracts."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.api.contracts import ApiModel
from app.domain.enums import RepairMode, ScheduleAlgorithm, ScheduleStatus
from app.domain.models import (
    AffectedSetPreview,
    Disruption,
    Objective,
    RecoverySettings,
    ScheduleMetrics,
    SimulationConfiguration,
    SimulationResult,
    SolverSettings,
)


class FactorySummary(ApiModel):
    id: UUID
    code: str
    name: str
    timezone: str
    currency_code: str
    role: str
    demo: bool


class FactoryDashboard(ApiModel):
    factory: FactorySummary
    counts: dict[str, int]
    current_published_schedule_id: UUID | None = None
    latest_schedule_status: str | None = None


class ResourceListItem(ApiModel):
    id: UUID
    code: str
    name: str
    active: bool
    attributes: dict[str, Any] = Field(default_factory=dict)


class SkillWrite(ApiModel):
    code: str = Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9._/-]*$")
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2_000)
    active: bool = True


class CalendarWrite(ApiModel):
    name: str = Field(min_length=1, max_length=120)
    timezone: str = Field(min_length=1, max_length=64)
    weekly_pattern: dict[str, list[dict[str, str]]]
    active: bool = True


class CalendarExceptionWrite(ApiModel):
    action: Literal["BLOCK", "ADD_REGULAR", "ADD_OVERTIME"]
    start_at: datetime
    end_at: datetime
    reason_code: str | None = Field(default=None, max_length=64)
    note: str | None = Field(default=None, max_length=2_000)

    @field_validator("start_at", "end_at")
    @classmethod
    def timestamps_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("Calendar exception timestamps must be timezone-aware.")
        return value


class CalendarExceptionDetail(CalendarExceptionWrite):
    id: UUID
    calendar_id: UUID


class MachineWrite(ApiModel):
    code: str = Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9._/-]*$")
    name: str = Field(min_length=1, max_length=120)
    machine_type: str = Field(min_length=1, max_length=80)
    calendar_id: UUID
    hourly_cost_paise: int = Field(default=0, ge=0)
    default_setup_minutes: int = Field(default=0, ge=0)
    notes: str | None = Field(default=None, max_length=2_000)
    active: bool = True


class WorkerSkillWrite(ApiModel):
    skill_id: UUID
    level: int = Field(ge=1, le=5)
    certified_until: date | None = None


class WorkerWrite(ApiModel):
    code: str = Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9._/-]*$")
    display_name: str = Field(min_length=1, max_length=120)
    calendar_id: UUID
    regular_capacity_minutes: int = Field(gt=0, le=1_440)
    max_overtime_minutes: int = Field(default=0, ge=0, le=1_440)
    hourly_cost_paise: int = Field(default=0, ge=0)
    ergonomic_exposure_limit: int = Field(gt=0)
    skills: tuple[WorkerSkillWrite, ...] = ()
    notes: str | None = Field(default=None, max_length=2_000)
    active: bool = True


class MachineOptionWrite(ApiModel):
    machine_id: UUID
    setup_minutes: int = Field(default=0, ge=0)
    run_minutes_per_unit: int = Field(gt=0)


class SkillRequirementWrite(ApiModel):
    skill_id: UUID
    minimum_level: int = Field(ge=1, le=5)


class ProductOperationWrite(ApiModel):
    operation_code: str = Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9._/-]*$")
    name: str = Field(min_length=1, max_length=160)
    ergonomic_risk_score: int = Field(ge=1, le=5)
    machine_options: tuple[MachineOptionWrite, ...] = Field(min_length=1)
    skill_requirements: tuple[SkillRequirementWrite, ...] = Field(min_length=1)
    notes: str | None = Field(default=None, max_length=2_000)


class ProductWrite(ApiModel):
    code: str = Field(min_length=1, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9._/-]*$")
    name: str = Field(min_length=1, max_length=160)
    family_code: str | None = Field(default=None, max_length=32)
    operations: tuple[ProductOperationWrite, ...] = ()
    active: bool = True


class ProductDetail(ProductWrite):
    id: UUID
    route_version: int


class OrderWrite(ApiModel):
    code: str = Field(min_length=1, max_length=40, pattern=r"^[A-Z0-9][A-Z0-9._/-]*$")
    product_id: UUID
    quantity: int = Field(gt=0)
    release_at: datetime
    material_ready_at: datetime
    due_at: datetime
    priority: int = Field(default=3, ge=1, le=5)
    late_penalty_paise_per_minute: int = Field(default=0, ge=0)
    notes: str | None = Field(default=None, max_length=2_000)

    @field_validator("due_at")
    @classmethod
    def due_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("dueAt must be timezone-aware.")
        return value


class ResourceMutationResult(ApiModel):
    id: UUID
    version: int | None = None
    active: bool = True


class OrderReleaseResult(ApiModel):
    order_id: UUID
    status: Literal["RELEASED"] = "RELEASED"
    routing_version: int
    operation_count: int


class OrderDetail(OrderWrite):
    id: UUID
    status: Literal["DRAFT", "RELEASED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]
    routing_version_snapshot: int
    routing_snapshot: dict[str, Any]


class ScheduleCreateRequest(ApiModel):
    name: str = Field(min_length=1, max_length=160)
    order_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)
    planning_start_utc: datetime
    horizon_minutes: int = Field(gt=0, le=10_080)
    algorithm: ScheduleAlgorithm
    objective: Objective = Field(default_factory=Objective)
    solver: SolverSettings = Field(default_factory=SolverSettings)

    @field_validator("order_ids")
    @classmethod
    def unique_order_ids(cls, value: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(value) != len(set(value)):
            raise ValueError("orderIds must be unique.")
        return value


class ScheduleValidationResult(ApiModel):
    normalized_request: ScheduleCreateRequest
    operation_count: int
    candidate_count: int
    warnings: list[dict[str, Any]] = Field(default_factory=list)
    diagnostics: list[dict[str, Any]] = Field(default_factory=list)
    canonical_preview_hash: str


class ScheduleCompareRequest(ApiModel):
    run_ids: tuple[UUID, ...] = Field(min_length=2, max_length=5)

    @field_validator("run_ids")
    @classmethod
    def unique_runs(cls, value: tuple[UUID, ...]) -> tuple[UUID, ...]:
        if len(value) != len(set(value)):
            raise ValueError("runIds must be unique.")
        return value


class PersistedOperation(ApiModel):
    operation_id: UUID
    order_id: UUID
    machine_id: UUID
    worker_id: UUID
    sequence_no: int
    start: int
    end: int
    setup_minutes: int
    processing_minutes: int
    risk_score: int
    machine_changed: bool = False
    worker_changed: bool = False
    start_shift_minutes: int | None = None
    reason_codes: list[str] = Field(default_factory=list)
    explanation: str | None = None


class ScheduleRunSummary(ApiModel):
    id: UUID
    name: str
    algorithm: str
    objective_mode: str
    status: str
    planning_start_at: datetime
    horizon_minutes: int
    input_hash: str
    is_published: bool
    created_at: datetime
    completed_at: datetime | None = None
    solve_time_ms: int | None = None
    source_schedule_run_id: UUID | None = None
    metrics: ScheduleMetrics | None = None


class ScheduleRunDetail(ScheduleRunSummary):
    parameters: dict[str, Any]
    objective_weights: dict[str, Any]
    solver_status_detail: str | None = None
    objective_value: int | None = None
    best_bound: float | None = None
    relative_gap: float | None = None
    solve_time_ms: int | None = None
    random_seed: int
    search_workers: int
    warnings: list[dict[str, Any]]
    diagnostics: dict[str, Any]
    operations: list[PersistedOperation]


class ImportPreviewRequest(ApiModel):
    import_type: Literal["machines", "skills", "workers", "products", "orders"]
    mode: Literal["create_only", "upsert"] = "create_only"
    csv_text: str = Field(min_length=1, max_length=5_000_000)


class ImportIssue(ApiModel):
    row: int
    column: str
    code: str
    message: str


class ImportPreviewResult(ApiModel):
    import_token: UUID
    import_type: str
    valid: bool
    rows: int
    valid_rows: int
    error_rows: int
    errors: list[ImportIssue]


class ImportCommitRequest(ApiModel):
    import_token: UUID
    confirm: Literal[True]


class ImportCommitResult(ApiModel):
    created: int
    updated: int
    unchanged: int
    skipped: int


class AuditEntry(ApiModel):
    id: UUID
    user_id: UUID | None
    action: str
    entity_type: str
    entity_id: UUID | None
    request_id: UUID | None
    summary: dict[str, Any]
    created_at: datetime


class ScheduleComparison(ApiModel):
    reference_run_id: UUID
    runs: list[ScheduleRunSummary]
    metric_deltas: dict[str, dict[str, int | float | None]]


class PublishResult(ApiModel):
    schedule_run_id: UUID
    is_published: Literal[True] = True


class ScheduleExecutionResult(ApiModel):
    run: ScheduleRunDetail
    reused_idempotency_key: bool = False
    solver_status: ScheduleStatus


class RecoveryCreateRequest(ApiModel):
    name: str = Field(min_length=1, max_length=160)
    current_minute: int = Field(ge=0)
    disruptions: tuple[Disruption, ...] = Field(min_length=1, max_length=10)
    recovery: RecoverySettings = Field(default_factory=RecoverySettings)


class RecoveryPreviewResult(ApiModel):
    preview: AffectedSetPreview
    source_schedule_run_id: UUID


class PersistedRecoveryComparison(ApiModel):
    local: ScheduleExecutionResult
    full: ScheduleExecutionResult
    recommended_mode: RepairMode
    recommendation_reason: str
    tolerance_bp: int
    comparison_coefficients: dict[str, int] = Field(default_factory=dict)
    local_comparable_objective: int | None = None
    full_comparable_objective: int | None = None


class SimulationCreateRequest(ApiModel):
    scenario_name: str = Field(min_length=1, max_length=160)
    configuration: SimulationConfiguration = Field(default_factory=SimulationConfiguration)
    include_replication_details: bool = True


class PersistedSimulation(ApiModel):
    id: UUID
    factory_id: UUID
    schedule_run_id: UUID
    scenario_name: str
    status: str
    base_seed: int
    replications: int
    started_at: datetime
    completed_at: datetime | None = None
    result: SimulationResult | None = None
    reused_idempotency_key: bool = False
