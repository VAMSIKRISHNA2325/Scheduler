"""Explicit SQLAlchemy metadata mirror; migrations remain the schema authority."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

metadata = MetaData(schema="public")

BOOLEAN_COLUMNS = {
    "active",
    "is_frozen",
    "machine_changed",
    "worker_changed",
    "is_published",
}
JSON_COLUMNS = {
    "weekly_pattern",
    "routing_snapshot",
    "machine_options_snapshot",
    "skill_requirements_snapshot",
    "problem_snapshot",
    "parameters",
    "objective_weights",
    "warnings",
    "diagnostics",
    "reason_codes",
    "payload",
    "config",
    "summary_metrics",
    "replication_details",
    "summary",
    "response_snapshot",
    "normalized_rows",
    "validation_errors",
}
BIGINT_COLUMNS = {
    "objective_value",
    "random_seed",
    "base_seed",
    "total_tardiness_minutes",
    "weighted_tardiness_score",
    "late_penalty_paise",
    "total_setup_minutes",
    "total_processing_minutes",
    "scheduled_overtime_minutes",
    "risk_exposure_total",
    "risk_exposure_max_worker",
    "risk_exposure_excess",
    "total_abs_start_shift_minutes",
    "estimated_regular_labour_cost_paise",
    "estimated_overtime_cost_paise",
    "estimated_machine_cost_paise",
    "estimated_total_cost_paise",
}
NUMERIC_COLUMNS = {"best_bound", "relative_gap"}
TEXT_COLUMNS = {
    "description",
    "notes",
    "note",
    "explanation",
    "error_message",
    "raw_result_location",
}
DATE_COLUMNS = {"certified_until"}


def _column_type(name: str) -> Any:
    if name == "id" or name.endswith("_id"):
        return UUID(as_uuid=True)
    if name in BOOLEAN_COLUMNS:
        return Boolean()
    if name in JSON_COLUMNS:
        return JSONB()
    if name.endswith("_at") or name in {"created_at", "updated_at"}:
        return DateTime(timezone=True)
    if name in DATE_COLUMNS:
        return Date()
    if name in BIGINT_COLUMNS:
        return BigInteger()
    if name in NUMERIC_COLUMNS:
        return Numeric()
    if name in TEXT_COLUMNS:
        return Text()
    if name.endswith(("_minutes", "_paise", "_bp", "_count", "_level")) or name in {
        "quantity",
        "priority",
        "sequence_no",
        "route_version",
        "routing_version_snapshot",
        "run_minutes_per_unit",
        "ergonomic_risk_score",
        "risk_score",
        "replications",
        "search_workers",
        "solve_time_ms",
        "planned_start_minute",
        "planned_end_minute",
        "previous_start_minute",
        "start_shift_minutes",
        "on_time_orders",
        "total_orders",
        "machine_changes",
        "worker_changes",
        "start_time_changes",
        "unaffected_operations_changed",
    }:
        return Integer()
    return String()


def _table(name: str, column_names: Iterable[str], primary_keys: set[str]) -> Table:
    return Table(
        name,
        metadata,
        *(
            Column(column, _column_type(column), primary_key=column in primary_keys)
            for column in column_names
        ),
    )


profiles = _table(
    "profiles",
    ("id", "email", "display_name", "active", "last_seen_at", "created_at", "updated_at"),
    {"id"},
)
factories = _table(
    "factories",
    (
        "id",
        "code",
        "name",
        "timezone",
        "currency_code",
        "default_horizon_minutes",
        "default_solver_limit_seconds",
        "regular_labour_multiplier_bp",
        "overtime_labour_multiplier_bp",
        "active",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
factory_members = _table(
    "factory_members",
    ("factory_id", "user_id", "role", "active", "created_at", "updated_at"),
    {"factory_id", "user_id"},
)
membership_invites = _table(
    "membership_invites",
    (
        "id",
        "factory_id",
        "email",
        "role",
        "status",
        "invited_by_user_id",
        "auth_user_id",
        "expires_at",
        "accepted_at",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
skills = _table(
    "skills",
    ("id", "factory_id", "code", "name", "description", "active", "created_at", "updated_at"),
    {"id"},
)
resource_calendars = _table(
    "resource_calendars",
    (
        "id",
        "factory_id",
        "name",
        "timezone",
        "weekly_pattern",
        "active",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
calendar_exceptions = _table(
    "calendar_exceptions",
    (
        "id",
        "factory_id",
        "calendar_id",
        "action",
        "start_at",
        "end_at",
        "reason_code",
        "note",
        "created_at",
    ),
    {"id"},
)
machines = _table(
    "machines",
    (
        "id",
        "factory_id",
        "machine_code",
        "name",
        "machine_type",
        "calendar_id",
        "hourly_cost_paise",
        "default_setup_minutes",
        "active",
        "notes",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
workers = _table(
    "workers",
    (
        "id",
        "factory_id",
        "worker_code",
        "display_name",
        "calendar_id",
        "regular_capacity_minutes_per_day",
        "max_overtime_minutes_per_day",
        "hourly_cost_paise",
        "risk_exposure_limit_per_day",
        "active",
        "notes",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
worker_skills = _table(
    "worker_skills",
    ("factory_id", "worker_id", "skill_id", "level", "certified_until", "created_at", "updated_at"),
    {"worker_id", "skill_id"},
)
products = _table(
    "products",
    (
        "id",
        "factory_id",
        "product_code",
        "name",
        "family_code",
        "route_version",
        "active",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
product_operations = _table(
    "product_operations",
    (
        "id",
        "factory_id",
        "product_id",
        "sequence_no",
        "operation_code",
        "name",
        "ergonomic_risk_score",
        "notes",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
operation_machine_options = _table(
    "operation_machine_options",
    (
        "id",
        "factory_id",
        "product_operation_id",
        "machine_id",
        "setup_minutes",
        "run_minutes_per_unit",
        "active",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
operation_skill_requirements = _table(
    "operation_skill_requirements",
    ("factory_id", "product_operation_id", "skill_id", "minimum_level"),
    {"product_operation_id", "skill_id"},
)
orders = _table(
    "orders",
    (
        "id",
        "factory_id",
        "order_code",
        "product_id",
        "quantity",
        "release_at",
        "material_ready_at",
        "due_at",
        "priority",
        "late_penalty_paise_per_minute",
        "status",
        "routing_version_snapshot",
        "routing_snapshot",
        "notes",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
order_operations = _table(
    "order_operations",
    (
        "id",
        "factory_id",
        "order_id",
        "sequence_no",
        "operation_code",
        "operation_name",
        "ergonomic_risk_score",
        "machine_options_snapshot",
        "skill_requirements_snapshot",
        "execution_status",
        "actual_machine_id",
        "actual_worker_id",
        "actual_start_at",
        "actual_end_at",
        "remaining_minutes",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
schedule_runs = _table(
    "schedule_runs",
    (
        "id",
        "factory_id",
        "created_by_user_id",
        "source_schedule_run_id",
        "name",
        "algorithm",
        "objective_mode",
        "status",
        "planning_start_at",
        "horizon_minutes",
        "schema_version",
        "algorithm_version",
        "objective_version",
        "solver_service_version",
        "ortools_version",
        "input_hash",
        "problem_snapshot",
        "parameters",
        "objective_weights",
        "solver_status_detail",
        "objective_value",
        "best_bound",
        "relative_gap",
        "solve_time_ms",
        "random_seed",
        "search_workers",
        "warnings",
        "diagnostics",
        "error_code",
        "error_message",
        "is_published",
        "created_at",
        "completed_at",
    ),
    {"id"},
)
scheduled_operations = _table(
    "scheduled_operations",
    (
        "id",
        "factory_id",
        "schedule_run_id",
        "order_id",
        "order_operation_id",
        "machine_id",
        "worker_id",
        "sequence_no",
        "planned_start_minute",
        "planned_end_minute",
        "setup_minutes",
        "processing_minutes",
        "risk_score",
        "is_frozen",
        "previous_machine_id",
        "previous_worker_id",
        "previous_start_minute",
        "machine_changed",
        "worker_changed",
        "start_shift_minutes",
        "reason_codes",
        "explanation",
        "created_at",
    ),
    {"id"},
)
schedule_metrics = _table(
    "schedule_metrics",
    (
        "schedule_run_id",
        "factory_id",
        "makespan_minutes",
        "total_tardiness_minutes",
        "weighted_tardiness_score",
        "late_penalty_paise",
        "on_time_orders",
        "total_orders",
        "on_time_rate_bp",
        "total_setup_minutes",
        "total_processing_minutes",
        "machine_utilisation_mean_bp",
        "machine_utilisation_max_bp",
        "worker_utilisation_mean_bp",
        "worker_utilisation_max_bp",
        "worker_utilisation_range_bp",
        "worker_utilisation_cv_bp",
        "scheduled_overtime_minutes",
        "risk_exposure_total",
        "risk_exposure_max_worker",
        "risk_exposure_excess",
        "machine_changes",
        "worker_changes",
        "start_time_changes",
        "total_abs_start_shift_minutes",
        "unaffected_operations_changed",
        "estimated_regular_labour_cost_paise",
        "estimated_overtime_cost_paise",
        "estimated_machine_cost_paise",
        "estimated_total_cost_paise",
        "created_at",
    ),
    {"schedule_run_id"},
)
disruptions = _table(
    "disruptions",
    (
        "id",
        "factory_id",
        "source_schedule_run_id",
        "created_by_user_id",
        "type",
        "effective_start_at",
        "effective_end_at",
        "machine_id",
        "worker_id",
        "order_id",
        "order_operation_id",
        "payload",
        "interruption_policy",
        "note",
        "created_at",
    ),
    {"id"},
)
simulation_runs = _table(
    "simulation_runs",
    (
        "id",
        "factory_id",
        "schedule_run_id",
        "created_by_user_id",
        "scenario_name",
        "config",
        "base_seed",
        "replications",
        "status",
        "summary_metrics",
        "replication_details",
        "raw_result_location",
        "started_at",
        "completed_at",
        "error_message",
    ),
    {"id"},
)
audit_logs = _table(
    "audit_logs",
    (
        "id",
        "factory_id",
        "user_id",
        "action",
        "entity_type",
        "entity_id",
        "request_id",
        "summary",
        "created_at",
    ),
    {"id"},
)
idempotency_records = _table(
    "idempotency_records",
    (
        "id",
        "factory_id",
        "user_id",
        "endpoint",
        "idempotency_key",
        "request_hash",
        "status",
        "result_type",
        "result_id",
        "response_snapshot",
        "expires_at",
        "created_at",
        "updated_at",
    ),
    {"id"},
)
import_previews = _table(
    "import_previews",
    (
        "id",
        "factory_id",
        "user_id",
        "import_type",
        "mode",
        "file_hash",
        "normalized_rows",
        "validation_errors",
        "consumed_at",
        "expires_at",
        "created_at",
    ),
    {"id"},
)

APPLICATION_TABLES = frozenset(metadata.tables)
