"""Authorized spreadsheet-safe schedule exports."""

from __future__ import annotations

import csv
import io
from datetime import timedelta
from uuid import UUID

from sqlalchemy import Engine, text

from app.core.errors import AppError


def neutralize_spreadsheet_formula(value: object) -> object:
    if not isinstance(value, str):
        return value
    stripped = value.lstrip()
    if stripped.startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def export_schedule_operations(engine: Engine, factory_id: UUID, run_id: UUID) -> bytes:
    with engine.connect() as connection:
        run = (
            connection.execute(
                text(
                    "select name, status, planning_start_at from public.schedule_runs "
                    "where factory_id = :factory_id and id = :run_id "
                    "and status <> 'ARCHIVED'"
                ),
                {"factory_id": factory_id, "run_id": run_id},
            )
            .mappings()
            .one_or_none()
        )
        if run is None:
            raise AppError("NOT_FOUND", "Schedule run was not found.", 404)
        rows = (
            connection.execute(
                text(
                    """
                select o.order_code, oo.sequence_no, oo.operation_code,
                       m.machine_code, w.worker_code, so.planned_start_minute,
                       so.planned_end_minute, so.setup_minutes, so.processing_minutes,
                       so.risk_score, so.is_frozen, so.machine_changed, so.worker_changed,
                       so.start_shift_minutes, so.reason_codes
                from public.scheduled_operations so
                join public.orders o on o.id = so.order_id and o.factory_id = so.factory_id
                join public.order_operations oo
                  on oo.id = so.order_operation_id and oo.factory_id = so.factory_id
                join public.machines m on m.id = so.machine_id and m.factory_id = so.factory_id
                join public.workers w on w.id = so.worker_id and w.factory_id = so.factory_id
                where so.factory_id = :factory_id and so.schedule_run_id = :run_id
                order by m.machine_code, so.planned_start_minute, o.order_code, oo.sequence_no
                """
                ),
                {"factory_id": factory_id, "run_id": run_id},
            )
            .mappings()
            .all()
        )
    output = io.StringIO(newline="")
    fields = (
        "schedule_name",
        "status",
        "order_code",
        "operation_sequence",
        "operation_code",
        "machine_code",
        "worker_code",
        "planned_start",
        "planned_end",
        "setup_minutes",
        "processing_minutes",
        "risk_score",
        "frozen",
        "machine_changed",
        "worker_changed",
        "start_shift_minutes",
        "reason_codes",
    )
    writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\r\n")
    writer.writeheader()
    for row in rows:
        values = {
            "schedule_name": run["name"],
            "status": str(run["status"]),
            "order_code": row["order_code"],
            "operation_sequence": row["sequence_no"],
            "operation_code": row["operation_code"],
            "machine_code": row["machine_code"],
            "worker_code": row["worker_code"],
            "planned_start": (
                run["planning_start_at"] + timedelta(minutes=row["planned_start_minute"])
            ).isoformat(),
            "planned_end": (
                run["planning_start_at"] + timedelta(minutes=row["planned_end_minute"])
            ).isoformat(),
            "setup_minutes": row["setup_minutes"],
            "processing_minutes": row["processing_minutes"],
            "risk_score": row["risk_score"],
            "frozen": row["is_frozen"],
            "machine_changed": row["machine_changed"],
            "worker_changed": row["worker_changed"],
            "start_shift_minutes": row["start_shift_minutes"],
            "reason_codes": "|".join(row["reason_codes"]),
        }
        writer.writerow(
            {key: neutralize_spreadsheet_formula(value) for key, value in values.items()}
        )
    return b"\xef\xbb\xbf" + output.getvalue().encode("utf-8")
