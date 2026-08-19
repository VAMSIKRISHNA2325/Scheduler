"""Fail closed when the local/target database drifts from the M8 schema contract."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.models import metadata

EXPECTED_COLUMNS: dict[str, set[str]] = {
    "profiles": {"id", "email", "display_name", "active", "last_seen_at"},
    "factories": {
        "id",
        "code",
        "timezone",
        "regular_labour_multiplier_bp",
        "overtime_labour_multiplier_bp",
    },
    "factory_members": {"factory_id", "user_id", "role", "active"},
    "membership_invites": {"factory_id", "email", "role", "status", "auth_user_id"},
    "skills": {"id", "factory_id", "code"},
    "resource_calendars": {"id", "factory_id", "weekly_pattern", "timezone"},
    "calendar_exceptions": {"id", "factory_id", "calendar_id", "action", "start_at", "end_at"},
    "machines": {"id", "factory_id", "machine_code", "calendar_id", "hourly_cost_paise"},
    "workers": {
        "id",
        "factory_id",
        "worker_code",
        "calendar_id",
        "regular_capacity_minutes_per_day",
        "risk_exposure_limit_per_day",
    },
    "worker_skills": {"factory_id", "worker_id", "skill_id", "level"},
    "products": {"id", "factory_id", "product_code", "route_version"},
    "product_operations": {"id", "factory_id", "product_id", "sequence_no"},
    "operation_machine_options": {
        "id",
        "factory_id",
        "product_operation_id",
        "machine_id",
        "run_minutes_per_unit",
    },
    "operation_skill_requirements": {
        "factory_id",
        "product_operation_id",
        "skill_id",
        "minimum_level",
    },
    "orders": {"id", "factory_id", "order_code", "routing_snapshot", "status"},
    "order_operations": {
        "id",
        "factory_id",
        "order_id",
        "machine_options_snapshot",
        "skill_requirements_snapshot",
        "remaining_minutes",
    },
    "schedule_runs": {
        "id",
        "factory_id",
        "problem_snapshot",
        "input_hash",
        "parameters",
        "is_published",
    },
    "scheduled_operations": {
        "id",
        "factory_id",
        "schedule_run_id",
        "order_operation_id",
        "planned_start_minute",
        "planned_end_minute",
        "reason_codes",
    },
    "schedule_metrics": {"schedule_run_id", "factory_id", "makespan_minutes", "on_time_rate_bp"},
    "disruptions": {"id", "factory_id", "source_schedule_run_id", "type", "payload"},
    "simulation_runs": {"id", "factory_id", "schedule_run_id", "base_seed", "replications"},
    "audit_logs": {"id", "factory_id", "user_id", "action", "summary"},
    "idempotency_records": {"id", "factory_id", "user_id", "idempotency_key", "request_hash"},
    "import_previews": {"id", "factory_id", "user_id", "file_hash", "normalized_rows"},
}

EXPECTED_SEED_COUNTS = {
    "factories": 1,
    "resource_calendars": 3,
    "calendar_exceptions": 1,
    "skills": 6,
    "machines": 6,
    "workers": 10,
    "worker_skills": 18,
    "products": 5,
    "product_operations": 22,
    "operation_machine_options": 26,
    "operation_skill_requirements": 22,
    "orders": 30,
    "order_operations": 132,
}

REQUIRED_INDEXES = {
    "membership_invites_pending_email_uidx",
    "schedule_runs_one_published_factory_uidx",
    "schedule_runs_factory_created_idx",
    "scheduled_operations_machine_start_idx",
    "scheduled_operations_worker_start_idx",
    "idempotency_records_expiry_idx",
    "import_previews_factory_expiry_idx",
}

SeedCountMode = Literal["exact", "at_least", "skip"]


def database_url() -> str:
    configured = os.environ.get("DATABASE_URL") or os.environ.get("LOCAL_SUPABASE_DB_URL")
    if not configured:
        if os.environ.get("APP_ENV", "development").lower() not in {"local", "development", "test"}:
            raise RuntimeError("DATABASE_URL is required outside a local/test environment.")
        configured = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
    if configured.startswith("postgresql://"):
        return configured.replace("postgresql://", "postgresql+psycopg://", 1)
    return configured


def _scalar(engine: Engine, statement: str, parameters: dict[str, Any] | None = None) -> Any:
    with engine.connect() as connection:
        return connection.execute(text(statement), parameters or {}).scalar_one()


def verify(engine: Engine, *, seed_count_mode: SeedCountMode = "exact") -> dict[str, Any]:
    inspector = inspect(engine)
    actual_tables = set(inspector.get_table_names(schema="public"))
    missing_tables = set(EXPECTED_COLUMNS) - actual_tables
    if missing_tables:
        raise RuntimeError(f"Missing public tables: {sorted(missing_tables)}")

    for table, expected in EXPECTED_COLUMNS.items():
        actual = {column["name"] for column in inspector.get_columns(table, schema="public")}
        missing = expected - actual
        if missing:
            raise RuntimeError(f"{table} is missing columns: {sorted(missing)}")

    model_columns = {table.name: set(table.columns.keys()) for table in metadata.tables.values()}
    actual_application_columns = {
        table: {column["name"] for column in inspector.get_columns(table, schema="public")}
        for table in model_columns
    }
    if model_columns != actual_application_columns:
        drift = {
            table: {
                "modelOnly": sorted(model_columns[table] - actual_application_columns[table]),
                "databaseOnly": sorted(actual_application_columns[table] - model_columns[table]),
            }
            for table in model_columns
            if model_columns[table] != actual_application_columns[table]
        }
        raise RuntimeError(f"SQLAlchemy metadata column drift: {drift}")

    rls_count = int(
        _scalar(
            engine,
            """
            select count(*)
            from pg_class c
            join pg_namespace n on n.oid = c.relnamespace
            where n.nspname = 'public' and c.relname = any(:tables) and c.relrowsecurity
            """,
            {"tables": list(EXPECTED_COLUMNS)},
        )
    )
    if rls_count != len(EXPECTED_COLUMNS):
        raise RuntimeError(f"RLS enabled on {rls_count}/{len(EXPECTED_COLUMNS)} expected tables.")

    browser_privilege_count = int(
        _scalar(
            engine,
            """
            select count(*)
            from unnest(cast(:tables as text[])) as table_name
            cross join unnest(array['anon', 'authenticated']) as role_name
            where has_table_privilege(
                role_name,
                format('public.%I', table_name),
                'SELECT,INSERT,UPDATE,DELETE'
            )
            """,
            {"tables": list(EXPECTED_COLUMNS)},
        )
    )
    if browser_privilege_count:
        raise RuntimeError("anon/authenticated retains an operational table privilege.")

    unsafe_columns = int(
        _scalar(
            engine,
            """
            select count(*) from information_schema.columns
            where table_schema = 'public'
              and column_name ~ '(password|refresh_token|access_token|secret_key|invite_token)'
            """,
        )
    )
    if unsafe_columns:
        raise RuntimeError("Credential-shaped columns exist in the public application schema.")

    with engine.connect() as connection:
        actual_indexes = {
            row[0]
            for row in connection.execute(
                text("select indexname from pg_indexes where schemaname = 'public'")
            )
        }
    missing_indexes = REQUIRED_INDEXES - actual_indexes
    if missing_indexes:
        raise RuntimeError(f"Missing critical indexes: {sorted(missing_indexes)}")

    seed_counts: dict[str, int] = {}
    factory_id = "3cc30b88-9bee-0897-fefc-3c6567c12786"
    for table, expected_count in EXPECTED_SEED_COUNTS.items():
        scope_column = "id" if table == "factories" else "factory_id"
        count = int(
            _scalar(
                engine,
                f'select count(*) from public."{table}" where {scope_column} = :factory_id',
                {"factory_id": factory_id},
            )
        )
        count_is_invalid = (seed_count_mode == "exact" and count != expected_count) or (
            seed_count_mode == "at_least" and count < expected_count
        )
        if count_is_invalid:
            expectation = "exactly" if seed_count_mode == "exact" else "at least"
            raise RuntimeError(
                f"Seed count drift for {table}: expected {expectation} {expected_count}, "
                f"found {count}."
            )
        seed_counts[table] = count

    latest_migration = str(
        _scalar(engine, "select max(version) from supabase_migrations.schema_migrations")
    )
    if latest_migration != "20260810070000":
        raise RuntimeError(f"Unexpected latest migration: {latest_migration}")

    return {
        "latestMigration": latest_migration,
        "rlsTables": rls_count,
        "seedCounts": seed_counts,
        "tableCount": len(EXPECTED_COLUMNS),
    }


def main() -> int:
    engine = create_engine(database_url(), pool_pre_ping=False)
    try:
        result = verify(engine)
    finally:
        engine.dispose()
    counts = result["seedCounts"]
    print(
        "Schema verified: "
        f"migration {result['latestMigration']}, {result['tableCount']} tables/RLS, "
        f"{counts['machines']} machines, {counts['workers']} workers, "
        f"{counts['products']} products, {counts['orders']} orders."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
