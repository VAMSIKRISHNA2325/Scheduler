"""Versioned, immutable Pydantic contracts for scheduling and simulation."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Final, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

from app.domain.enums import (
    AvailabilityKind,
    DisruptionType,
    ExplanationReasonCode,
    InterruptionPolicy,
    ObjectiveMode,
    OperationExecutionStatus,
    OperationRecoveryState,
    ProcessingDistribution,
    RepairMode,
    ScheduleAlgorithm,
    ScheduleStatus,
)

SCHEMA_VERSION: Final[Literal["1.0"]] = "1.0"
Identifier = Annotated[
    str,
    Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._:-]*$",
    ),
]
Code = Annotated[
    str,
    Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$"),
]
SkillCode = Annotated[
    str,
    Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]*$"),
]


class ContractModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
        frozen=True,
    )


class AvailabilityInterval(ContractModel):
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    kind: AvailabilityKind = AvailabilityKind.REGULAR

    @model_validator(mode="after")
    def end_follows_start(self) -> AvailabilityInterval:
        if self.end <= self.start:
            raise ValueError("Availability intervals must satisfy start < end.")
        return self


class ProblemMetadata(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    problem_id: Identifier
    schedule_run_id: Identifier | None = None
    planning_start_utc: datetime
    timezone: str = "Asia/Kolkata"
    horizon_minutes: int = Field(gt=0)
    current_minute: int = Field(default=0, ge=0)

    @field_validator("planning_start_utc")
    @classmethod
    def require_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() != UTC.utcoffset(value):
            raise ValueError("planningStartUtc must be timezone-aware UTC.")
        return value

    @field_validator("timezone")
    @classmethod
    def require_iana_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a recognized IANA timezone.") from exc
        return value

    @model_validator(mode="after")
    def current_time_within_horizon(self) -> ProblemMetadata:
        if self.current_minute > self.horizon_minutes:
            raise ValueError("currentMinute must not exceed horizonMinutes.")
        return self


class Machine(ContractModel):
    id: Identifier
    code: Code
    machine_type: Annotated[str, Field(max_length=80)] | None = None
    hourly_cost_paise: int = Field(default=0, ge=0)
    availability: tuple[AvailabilityInterval, ...]


class Worker(ContractModel):
    id: Identifier
    code: Code
    skills: dict[SkillCode, Annotated[int, Field(ge=1, le=5)]]
    certifications: frozenset[Code] = frozenset()
    hourly_cost_paise: int = Field(default=0, ge=0)
    regular_capacity_minutes: int = Field(default=0, ge=0)
    max_overtime_minutes: int = Field(default=0, ge=0)
    risk_exposure_limit: int = Field(default=0, ge=0)
    availability: tuple[AvailabilityInterval, ...]


class MachineOption(ContractModel):
    machine_id: Identifier
    setup_minutes: int = Field(ge=0)
    processing_minutes: int = Field(gt=0)

    @property
    def duration_minutes(self) -> int:
        return self.setup_minutes + self.processing_minutes


class Operation(ContractModel):
    id: Identifier
    sequence_no: int = Field(gt=0)
    code: Code
    risk_score: int = Field(default=1, ge=1, le=5)
    required_skills: dict[SkillCode, Annotated[int, Field(ge=1, le=5)]] = Field(
        default_factory=dict
    )
    required_certifications: frozenset[Code] = frozenset()
    machine_options: tuple[MachineOption, ...] = ()


class Order(ContractModel):
    id: Identifier
    code: Code
    quantity: int = Field(gt=0)
    release_minute: int = Field(default=0, ge=0)
    material_ready_minute: int = Field(default=0, ge=0)
    due_minute: int = Field(ge=0)
    priority: int = Field(default=1, ge=1, le=5)
    late_penalty_paise_per_minute: int = Field(default=0, ge=0)
    operations: tuple[Operation, ...] = ()


class ObjectiveWeights(ContractModel):
    weighted_tardiness: int = Field(default=30, ge=0)
    makespan: int = Field(default=15, ge=0)
    setup: int = Field(default=10, ge=0)
    overtime: int = Field(default=15, ge=0)
    workload_imbalance: int = Field(default=10, ge=0)
    risk_exposure_excess: int = Field(default=10, ge=0)
    schedule_instability: int = Field(default=10, ge=0)

    @model_validator(mode="after")
    def weights_sum_to_100(self) -> ObjectiveWeights:
        if sum(self.model_dump().values()) != 100:
            raise ValueError("Objective weights must sum to 100.")
        return self


class StabilityPenalties(ContractModel):
    machine_change: int = Field(default=300, ge=0)
    worker_change: int = Field(default=200, ge=0)
    start_shift_per_minute: int = Field(default=1, ge=0)
    unaffected_operation_change: int = Field(default=500, ge=0)


class Objective(ContractModel):
    mode: ObjectiveMode = ObjectiveMode.BALANCED
    weights: ObjectiveWeights = Field(default_factory=ObjectiveWeights)
    priority_weights: dict[Annotated[int, Field(ge=1, le=5)], Annotated[int, Field(gt=0)]] = Field(
        default_factory=lambda: {1: 1, 2: 2, 3: 4, 4: 7, 5: 10}
    )
    stability_penalties: StabilityPenalties = Field(default_factory=StabilityPenalties)

    @model_validator(mode="before")
    @classmethod
    def defaults_for_mode(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        mode = ObjectiveMode(value.get("mode", ObjectiveMode.BALANCED))
        if mode == ObjectiveMode.CUSTOM and "weights" not in value:
            raise ValueError("CUSTOM objective mode requires explicit weights.")
        if "weights" in value:
            return value
        defaults = {
            ObjectiveMode.DELIVERY_FIRST: (45, 25, 10, 5, 5, 5, 5),
            ObjectiveMode.HUMAN_FIRST: (20, 10, 5, 25, 20, 15, 5),
            ObjectiveMode.COST_FIRST: (25, 10, 20, 20, 5, 5, 15),
            ObjectiveMode.BALANCED: (30, 15, 10, 15, 10, 10, 10),
            ObjectiveMode.RECOVERY: (25, 10, 5, 10, 5, 5, 40),
        }
        names = tuple(ObjectiveWeights.model_fields)
        resolved = dict(value)
        resolved["weights"] = dict(zip(names, defaults[mode], strict=True))
        return resolved

    @field_validator("priority_weights")
    @classmethod
    def require_all_priorities(cls, value: dict[int, int]) -> dict[int, int]:
        if set(value) != {1, 2, 3, 4, 5}:
            raise ValueError("priorityWeights must define priorities 1 through 5.")
        return value


class SolverSettings(ContractModel):
    time_limit_seconds: int = Field(default=20, ge=1, le=50)
    random_seed: int = Field(default=12345, ge=0, le=2_147_483_647)
    search_workers: int = Field(default=2, ge=1, le=8)
    log_search_progress: bool = False
    stop_after_first_feasible: bool = False


class CostSettings(ContractModel):
    regular_labour_multiplier_bp: int = Field(default=10_000, ge=0)
    overtime_labour_multiplier_bp: int = Field(default=15_000, ge=0)


class PreviousAssignment(ContractModel):
    operation_id: Identifier
    machine_id: Identifier
    worker_id: Identifier
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    setup_minutes: int = Field(ge=0)
    processing_minutes: int = Field(gt=0)
    remaining_processing_minutes: int | None = Field(default=None, gt=0)
    execution_status: OperationExecutionStatus = OperationExecutionStatus.PENDING
    frozen: bool = False

    @model_validator(mode="after")
    def validate_duration(self) -> PreviousAssignment:
        if self.end != self.start + self.setup_minutes + self.processing_minutes:
            raise ValueError("Previous assignment end must equal start plus total duration.")
        if (
            self.remaining_processing_minutes is not None
            and self.remaining_processing_minutes > self.processing_minutes
        ):
            raise ValueError("Remaining processing cannot exceed source processing minutes.")
        return self


class PreviousSchedule(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    schedule_run_id: Identifier
    assignments: tuple[PreviousAssignment, ...]


class Disruption(ContractModel):
    id: Identifier
    type: DisruptionType
    start_minute: int = Field(ge=0)
    end_minute: int | None = Field(default=None, gt=0)
    machine_id: Identifier | None = None
    worker_id: Identifier | None = None
    order_id: Identifier | None = None
    operation_id: Identifier | None = None
    new_material_ready_minute: int | None = Field(default=None, ge=0)
    interruption_policy: InterruptionPolicy | None = None

    @model_validator(mode="after")
    def required_fields_match_type(self) -> Disruption:
        if self.end_minute is not None and self.end_minute <= self.start_minute:
            raise ValueError("Disruption end must be after its start.")
        if self.type in {
            DisruptionType.MACHINE_BREAKDOWN,
            DisruptionType.PLANNED_MAINTENANCE,
        } and (self.machine_id is None or self.end_minute is None):
            raise ValueError("Machine disruption requires machineId and endMinute.")
        if self.type == DisruptionType.WORKER_ABSENCE and (
            self.worker_id is None or self.end_minute is None
        ):
            raise ValueError("Worker absence requires workerId and endMinute.")
        if self.type == DisruptionType.MATERIAL_DELAY and (
            self.order_id is None or self.new_material_ready_minute is None
        ):
            raise ValueError("Material delay requires orderId and newMaterialReadyMinute.")
        if self.type == DisruptionType.URGENT_ORDER and self.order_id is None:
            raise ValueError("Urgent-order disruption requires orderId.")
        if self.type == DisruptionType.REWORK and self.operation_id is None:
            raise ValueError("Rework disruption requires operationId.")
        return self


class SimulationConfiguration(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    processing_distribution: ProcessingDistribution = ProcessingDistribution.DETERMINISTIC
    processing_cv_bp: int = Field(default=1500, ge=0, le=10_000)
    triangular_min_factor_bp: int = Field(default=8000, gt=0)
    triangular_mode_factor_bp: int = Field(default=10_000, gt=0)
    triangular_max_factor_bp: int = Field(default=13_000, gt=0)
    rework_probability_bp: int = Field(default=0, ge=0, le=10_000)
    rework_duration_factor_bp: int = Field(default=5000, gt=0)
    replications: int = Field(default=1, ge=1, le=10)
    base_seed: int = Field(default=12345, ge=0, le=4_294_967_295)
    fixed_disruptions: tuple[Disruption, ...] = ()
    execution_policy: Literal["FOLLOW_PLANNED_RESOURCE_ASSIGNMENT"] = (
        "FOLLOW_PLANNED_RESOURCE_ASSIGNMENT"
    )

    @model_validator(mode="after")
    def triangular_factors_are_ordered(self) -> SimulationConfiguration:
        if not (
            self.triangular_min_factor_bp
            <= self.triangular_mode_factor_bp
            <= self.triangular_max_factor_bp
        ):
            raise ValueError("Triangular factors must satisfy minimum <= mode <= maximum.")
        return self


class SchedulingProblem(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    metadata: ProblemMetadata
    algorithm: ScheduleAlgorithm = ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED
    machines: tuple[Machine, ...] = Field(min_length=1)
    workers: tuple[Worker, ...] = Field(min_length=1)
    orders: tuple[Order, ...] = Field(min_length=1)
    objective: Objective = Field(default_factory=Objective)
    solver: SolverSettings = Field(default_factory=SolverSettings)
    costs: CostSettings = Field(default_factory=CostSettings)
    previous_schedule: PreviousSchedule | None = None
    disruptions: tuple[Disruption, ...] = ()
    simulation: SimulationConfiguration | None = None
    diagnostic_relaxation: bool = False

    @model_validator(mode="after")
    def schema_versions_match(self) -> SchedulingProblem:
        if self.metadata.schema_version != self.schema_version:
            raise ValueError("metadata.schemaVersion must match schemaVersion.")
        return self


class ScheduledAssignment(ContractModel):
    operation_id: Identifier
    machine_id: Identifier
    worker_id: Identifier
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    setup_minutes: int = Field(ge=0)
    processing_minutes: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_interval(self) -> ScheduledAssignment:
        if self.end <= self.start:
            raise ValueError("Scheduled assignments must satisfy start < end.")
        return self


class ScheduleMetrics(ContractModel):
    makespan_minutes: int = Field(default=0, ge=0)
    total_setup_minutes: int = Field(default=0, ge=0)
    total_processing_minutes: int = Field(default=0, ge=0)
    total_tardiness_minutes: int = Field(default=0, ge=0)
    weighted_tardiness: int = Field(default=0, ge=0)
    completed_orders: int = Field(default=0, ge=0)
    on_time_orders: int = Field(default=0, ge=0)
    on_time_rate_bp: int = Field(default=0, ge=0, le=10_000)
    order_completion_minutes: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    order_tardiness_minutes: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    machine_busy_minutes: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    worker_busy_minutes: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(default_factory=dict)
    machine_utilization_bp: dict[Identifier, Annotated[int, Field(ge=0, le=10_000)]] = Field(
        default_factory=dict
    )
    worker_utilization_bp: dict[Identifier, Annotated[int, Field(ge=0, le=10_000)]] = Field(
        default_factory=dict
    )
    worker_overtime_proxy_minutes: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    worker_exact_overtime_minutes: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    total_overtime_proxy_minutes: int = Field(default=0, ge=0)
    total_exact_overtime_minutes: int = Field(default=0, ge=0)
    workload_range_bp: int = Field(default=0, ge=0, le=10_000)
    workload_cv_bp: int = Field(default=0, ge=0)
    worker_exposure_index: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    worker_exposure_excess: dict[Identifier, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict
    )
    total_exposure_index: int = Field(default=0, ge=0)
    maximum_worker_exposure_index: int = Field(default=0, ge=0)
    total_exposure_excess: int = Field(default=0, ge=0)
    regular_labour_cost_paise: int = Field(default=0, ge=0)
    overtime_labour_cost_paise: int = Field(default=0, ge=0)
    machine_cost_paise: int = Field(default=0, ge=0)
    delay_cost_paise: int = Field(default=0, ge=0)
    total_estimated_cost_paise: int = Field(default=0, ge=0)


class MetricDefinition(ContractModel):
    description: str
    unit: str


class ObjectiveProvenance(ContractModel):
    mode: ObjectiveMode
    precision: int = Field(gt=0)
    scale_source: str
    effective_weights: dict[str, Annotated[int, Field(ge=0)]]
    scales: dict[str, Annotated[int, Field(gt=0)]]
    coefficients: dict[str, Annotated[int, Field(ge=0)]]
    raw_components: dict[str, Annotated[int, Field(ge=0)]]
    weighted_contributions: dict[str, Annotated[int, Field(ge=0)]]
    total_weighted_objective: int = Field(ge=0)
    metric_definitions: dict[str, MetricDefinition]


class ScheduleDiagnostic(ContractModel):
    code: str
    message: str
    details: dict[str, str | int | float | bool | list[str]] = Field(default_factory=dict)


class SolverMetadata(ContractModel):
    engine: str = "OR_TOOLS_CP_SAT"
    engine_version: str
    raw_status: str
    wall_time_seconds: float = Field(ge=0)
    objective_value: float | None = None
    best_objective_bound: float | None = None
    relative_gap: float | None = Field(default=None, ge=0)
    conflicts: int = Field(default=0, ge=0)
    branches: int = Field(default=0, ge=0)
    random_seed: int = Field(ge=0)
    search_workers: int = Field(ge=1)
    time_limit_seconds: int = Field(gt=0)
    operation_count: int = Field(ge=0)
    candidate_count: int = Field(ge=0)
    objective_upper_bound: int = Field(ge=0)


class ScheduleResult(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    status: ScheduleStatus = ScheduleStatus.FEASIBLE
    algorithm: ScheduleAlgorithm = ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED
    assignments: tuple[ScheduledAssignment, ...]
    unscheduled_operation_ids: tuple[Identifier, ...] = ()
    metrics: ScheduleMetrics = Field(default_factory=ScheduleMetrics)
    diagnostics: tuple[ScheduleDiagnostic, ...] = ()
    solver: SolverMetadata | None = None
    objective_provenance: ObjectiveProvenance | None = None


class RecoverySettings(ContractModel):
    repair_mode: RepairMode = RepairMode.LOCAL_REPAIR
    freeze_window_minutes: int = Field(default=60, ge=0, le=1_440)
    affected_resource_buffer_minutes: int = Field(default=0, ge=0, le=1_440)
    comparison_tolerance_bp: int = Field(default=1_000, ge=0, le=10_000)


class ReschedulingRequest(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    problem: SchedulingProblem
    recovery: RecoverySettings = Field(default_factory=RecoverySettings)

    @model_validator(mode="after")
    def requires_source_and_disruption(self) -> ReschedulingRequest:
        if self.problem.previous_schedule is None:
            raise ValueError("Rescheduling requires an immutable previousSchedule.")
        if not self.problem.disruptions:
            raise ValueError("Rescheduling requires at least one disruption.")
        return self


class OperationClassification(ContractModel):
    operation_id: Identifier
    state: OperationRecoveryState
    directly_affected: bool = False
    affected_reason_codes: tuple[ExplanationReasonCode, ...] = ()


class AffectedSetPreview(ContractModel):
    classifications: tuple[OperationClassification, ...]
    directly_affected_operation_ids: tuple[Identifier, ...] = ()
    affected_operation_ids: tuple[Identifier, ...] = ()
    frozen_operation_ids: tuple[Identifier, ...] = ()
    movable_operation_ids: tuple[Identifier, ...] = ()


class StabilityMetrics(ContractModel):
    changed_operation_count: int = Field(default=0, ge=0)
    machine_change_count: int = Field(default=0, ge=0)
    worker_change_count: int = Field(default=0, ge=0)
    total_start_shift_minutes: int = Field(default=0, ge=0)
    unaffected_change_count: int = Field(default=0, ge=0)
    stability_penalty: int = Field(default=0, ge=0)
    future_makespan_minutes: int = Field(default=0, ge=0)
    makespan_change_minutes: int = 0
    tardiness_change_minutes: int = 0
    exact_overtime_change_minutes: int = 0


class AssignmentChange(ContractModel):
    operation_id: Identifier
    before: PreviousAssignment | None = None
    after: ScheduledAssignment | None = None
    changed: bool
    machine_changed: bool = False
    worker_changed: bool = False
    start_shift_minutes: int = Field(default=0, ge=0)
    reason_codes: tuple[ExplanationReasonCode, ...] = ()
    explanation: str | None = None


class RescheduleResult(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    repair_mode: RepairMode
    preview: AffectedSetPreview
    schedule: ScheduleResult
    changes: tuple[AssignmentChange, ...] = ()
    stability: StabilityMetrics = Field(default_factory=StabilityMetrics)
    execution_history: tuple[PreviousAssignment, ...] = ()
    relaxation_diagnostics: tuple[ScheduleDiagnostic, ...] = ()


class RescheduleComparison(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    local: RescheduleResult
    full: RescheduleResult
    recommended_mode: RepairMode
    recommendation_reason: str
    tolerance_bp: int = Field(ge=0, le=10_000)
    comparison_coefficients: dict[str, Annotated[int, Field(ge=0)]] = Field(default_factory=dict)
    local_comparable_objective: int | None = Field(default=None, ge=0)
    full_comparable_objective: int | None = Field(default=None, ge=0)


class SimulationRequest(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    scenario_name: str = Field(min_length=1, max_length=120)
    problem: SchedulingProblem
    schedule: ScheduleResult
    configuration: SimulationConfiguration = Field(default_factory=SimulationConfiguration)
    include_replication_details: bool = True

    @model_validator(mode="after")
    def schedule_must_be_accepted(self) -> SimulationRequest:
        if self.schedule.status not in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}:
            raise ValueError("Simulation requires a feasible or optimal accepted schedule.")
        duplicate_disruptions = {item.id for item in self.problem.disruptions} & {
            item.id for item in self.configuration.fixed_disruptions
        }
        if duplicate_disruptions:
            raise ValueError("A fixed disruption must not be applied twice by ID.")
        return self


class SimulatedOperation(ContractModel):
    operation_id: Identifier
    machine_id: Identifier
    worker_id: Identifier
    planned_start: int = Field(ge=0)
    planned_end: int = Field(gt=0)
    actual_start: int = Field(ge=0)
    actual_end: int = Field(gt=0)
    resource_wait_minutes: int = Field(ge=0)
    calendar_delay_minutes: int = Field(ge=0)
    setup_minutes: int = Field(ge=0)
    sampled_processing_minutes: int = Field(gt=0)
    rework_count: int = Field(default=0, ge=0)
    rework_minutes: int = Field(default=0, ge=0)


class SimulationReplication(ContractModel):
    replication: int = Field(ge=0)
    seed: int = Field(ge=0, le=4_294_967_295)
    processing_seed: int = Field(ge=0, le=4_294_967_295)
    rework_seed: int = Field(ge=0, le=4_294_967_295)
    breakdown_seed: int = Field(ge=0, le=4_294_967_295)
    operations: tuple[SimulatedOperation, ...]
    metrics: ScheduleMetrics
    generated_disruptions: tuple[Disruption, ...] = ()
    runtime_milliseconds: int = Field(ge=0)


class StatisticalSummary(ContractModel):
    count: int = Field(gt=0)
    mean: float
    standard_deviation: float = Field(ge=0)
    minimum: float
    maximum: float
    median: float
    confidence_interval_95_low: float | None = None
    confidence_interval_95_high: float | None = None


class PlannedSimulationComparison(ContractModel):
    planned_value: float
    simulated_mean: float
    absolute_difference: float
    percentage_difference: float | None = None
    confidence_interval_95_low: float | None = None
    confidence_interval_95_high: float | None = None


class SimulationResult(ContractModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    scenario_name: str
    base_seed: int = Field(ge=0, le=4_294_967_295)
    replication_count: int = Field(gt=0, le=10)
    seed_derivation: str
    engine: str = "SIMPY"
    engine_version: str
    execution_policy: str
    assumptions: tuple[str, ...]
    planned_metrics: ScheduleMetrics
    summaries: dict[str, StatisticalSummary]
    planned_comparisons: dict[str, PlannedSimulationComparison]
    replications: tuple[SimulationReplication, ...]
    warnings: tuple[ScheduleDiagnostic, ...] = ()
