from __future__ import annotations

from datetime import UTC, datetime

import pytest
from sqlalchemy import Engine, create_engine, text

from app.db.session import unit_of_work
from app.domain.enums import ScheduleAlgorithm
from app.services.exports import neutralize_spreadsheet_formula
from app.services.imports import (
    TEMPLATE_EXAMPLES,
    TEMPLATE_HEADERS,
    ImportType,
    _reference_id,
    csv_template,
)
from app.services.problem_snapshot import _ceil_offset, _floor_offset, expand_calendar
from app.services.schedule_orchestration import (
    _api_algorithm,
    _database_algorithm,
    _metrics_from_row,
)


def test_unit_of_work_commits_and_rolls_back() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.begin() as connection:
        connection.execute(text("create table example (value integer not null)"))

    with unit_of_work(engine) as session:
        session.execute(text("insert into example (value) values (1)"))

    with pytest.raises(RuntimeError, match="rollback"), unit_of_work(engine) as session:
        session.execute(text("insert into example (value) values (2)"))
        raise RuntimeError("rollback")

    with engine.connect() as connection:
        assert connection.execute(text("select value from example")).scalars().all() == [1]
    engine.dispose()


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@", "  ="])
def test_csv_formula_prefixes_are_neutralized(prefix: str) -> None:
    assert neutralize_spreadsheet_formula(prefix + "SUM(A1)") == "'" + prefix + "SUM(A1)"


def test_csv_templates_use_bom_and_crlf() -> None:
    content = csv_template("skills")

    assert content.startswith(b"\xef\xbb\xbf")
    assert content.endswith(b"\r\n")
    assert b"code,name,description,active" in content


@pytest.mark.parametrize("import_type", list(TEMPLATE_HEADERS))
def test_csv_templates_ship_a_column_aligned_example_row(import_type: ImportType) -> None:
    content = csv_template(import_type).removeprefix(b"\xef\xbb\xbf").decode("utf-8")
    lines = content.rstrip("\r\n").split("\r\n")

    assert len(lines) == 2, "template must contain the header and exactly one example row"
    header, example = lines
    assert header == ",".join(TEMPLATE_HEADERS[import_type])
    assert len(example.split(",")) == len(TEMPLATE_HEADERS[import_type])
    assert example.split(",") == list(TEMPLATE_EXAMPLES[import_type])


def test_machines_and_workers_templates_reference_calendar_by_name() -> None:
    # The column is calendar_name (matched against the calendar's name), never a code.
    assert "calendar_name" in TEMPLATE_HEADERS["machines"]
    assert "calendar_name" in TEMPLATE_HEADERS["workers"]
    assert "calendar_code" not in TEMPLATE_HEADERS["machines"]
    assert "calendar_code" not in TEMPLATE_HEADERS["workers"]


def _calendar_probe_engine() -> Engine:
    """In-memory SQLite with a `public.resource_calendars` table, mirroring the columns
    `_reference_id` reads. StaticPool keeps a single connection so the ATTACHed schema and rows
    persist across the helper's own `.connect()`."""
    import sqlite3
    import uuid

    from sqlalchemy.pool import StaticPool

    sqlite3.register_adapter(uuid.UUID, str)
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as connection:
        connection.execute(text("attach database ':memory:' as public"))
        connection.execute(
            text(
                "create table public.resource_calendars "
                "(id text, factory_id text, name text, active integer)"
            )
        )
    return engine


def test_calendar_reference_lookup_is_case_insensitive() -> None:
    from uuid import uuid4

    engine = _calendar_probe_engine()
    factory_id = uuid4()
    calendar_id = uuid4()
    with engine.begin() as connection:
        connection.execute(
            text(
                "insert into public.resource_calendars (id, factory_id, name, active) "
                "values (:id, :factory_id, :name, 1)"
            ),
            {"id": str(calendar_id), "factory_id": str(factory_id), "name": "General Shift"},
        )

    with engine.connect() as connection:
        # A mixed-case name the old case-sensitive `name = UPPER(value)` match could never find.
        resolved = _reference_id(
            connection,
            factory_id,
            "resource_calendars",
            "name",
            "general shift",
            case_insensitive=True,
        )
        assert resolved == calendar_id

        with pytest.raises(LookupError):
            _reference_id(connection, factory_id, "resource_calendars", "name", "general shift")
    engine.dispose()


def test_calendar_expansion_applies_half_open_block_and_add_exceptions() -> None:
    pattern = {
        "monday": [{"start": "08:00", "end": "12:00", "kind": "REGULAR"}],
        "tuesday": [],
        "wednesday": [],
        "thursday": [],
        "friday": [],
        "saturday": [],
        "sunday": [],
    }
    planning_start = datetime(2026, 8, 10, 0, 0, tzinfo=UTC)
    exceptions = [
        {
            "id": "block",
            "action": "BLOCK",
            "start_at": datetime(2026, 8, 10, 4, 0, tzinfo=UTC),
            "end_at": datetime(2026, 8, 10, 5, 0, tzinfo=UTC),
        },
        {
            "id": "add",
            "action": "ADD",
            "start_at": datetime(2026, 8, 10, 7, 0, tzinfo=UTC),
            "end_at": datetime(2026, 8, 10, 8, 0, tzinfo=UTC),
        },
    ]

    result = expand_calendar(
        pattern,
        "Asia/Kolkata",
        exceptions,
        planning_start,
        24 * 60,
    )

    assert [(item.start, item.end, item.kind.value) for item in result] == [
        (150, 240, "REGULAR"),
        (300, 390, "REGULAR"),
        (420, 480, "OVERTIME"),
    ]


def test_snapshot_offsets_never_round_release_or_availability_early() -> None:
    planning_start = datetime(2026, 8, 10, 0, 0, 30, tzinfo=UTC)
    release_at = datetime(2026, 8, 10, 0, 1, 31, tzinfo=UTC)

    assert _ceil_offset(release_at, planning_start) == 2
    assert _floor_offset(release_at, planning_start) == 1

    pattern = {
        "monday": [{"start": "00:01", "end": "00:03", "kind": "REGULAR"}],
        "tuesday": [],
        "wednesday": [],
        "thursday": [],
        "friday": [],
        "saturday": [],
        "sunday": [],
    }
    result = expand_calendar(pattern, "UTC", [], planning_start, 10)

    assert [(item.start, item.end) for item in result] == [(1, 2)]


def test_persisted_cp_sat_vocabulary_round_trips_without_becoming_human_centric() -> None:
    assert _database_algorithm(ScheduleAlgorithm.CP_SAT) == "MACHINE_OPTIMIZED"
    assert _api_algorithm("MACHINE_OPTIMIZED") == "CP_SAT"
    assert _database_algorithm(ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED) == (
        "HUMAN_CENTRIC_OPTIMIZED"
    )


def test_persisted_metric_breakdown_restores_worker_and_order_evidence() -> None:
    row = {
        "makespan_minutes": 60,
        "total_tardiness_minutes": 4,
        "weighted_tardiness_score": 12,
        "late_penalty_paise": 80,
        "on_time_orders": 1,
        "total_orders": 2,
        "on_time_rate_bp": 5000,
        "total_setup_minutes": 5,
        "total_processing_minutes": 55,
        "worker_utilisation_range_bp": 100,
        "worker_utilisation_cv_bp": 20,
        "scheduled_overtime_minutes": 3,
        "risk_exposure_total": 18,
        "risk_exposure_max_worker": 11,
        "risk_exposure_excess": 2,
        "estimated_regular_labour_cost_paise": 1000,
        "estimated_overtime_cost_paise": 200,
        "estimated_machine_cost_paise": 300,
        "estimated_total_cost_paise": 1580,
    }
    metrics = _metrics_from_row(
        row,
        {
            "orderCompletionMinutes": {"order-1": 42},
            "orderTardinessMinutes": {"order-1": 4},
            "workerBusyMinutes": {"worker-1": 55},
            "workerExactOvertimeMinutes": {"worker-1": 3},
            "workerExposureIndex": {"worker-1": 11},
            "workerExposureExcess": {"worker-1": 2},
            "workerUtilizationBp": {"worker-1": 9100},
        },
    )

    assert metrics is not None
    assert metrics.order_completion_minutes == {"order-1": 42}
    assert metrics.worker_exact_overtime_minutes == {"worker-1": 3}
    assert metrics.worker_exposure_index == {"worker-1": 11}
