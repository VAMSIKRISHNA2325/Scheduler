"""Build a complete pure scheduling snapshot from one authorized database read."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, time, timedelta
from math import ceil
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import Connection, text

from app.domain.enums import AvailabilityKind, ScheduleAlgorithm
from app.domain.models import AvailabilityInterval, Objective, SchedulingProblem, SolverSettings
from app.scheduling.calendars import normalize_calendar, subtract_window

DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def _floor_offset(value: datetime, planning_start: datetime) -> int:
    return int((value.astimezone(UTC) - planning_start).total_seconds() // 60)


def _ceil_offset(value: datetime, planning_start: datetime) -> int:
    return ceil((value.astimezone(UTC) - planning_start).total_seconds() / 60)


def _bounded_interval(
    start: datetime, end: datetime, planning_start: datetime, horizon: int
) -> tuple[int, int] | None:
    # The discrete interval must be contained by the real interval. Rounding its start down could
    # permit work before a shift opens; rounding its end up could permit work after it closes.
    start_minute = max(0, _ceil_offset(start, planning_start))
    end_minute = min(horizon, _floor_offset(end, planning_start))
    return (start_minute, end_minute) if start_minute < end_minute else None


def expand_calendar(
    weekly_pattern: Mapping[str, Any],
    timezone: str,
    exceptions: Sequence[Mapping[str, Any]],
    planning_start: datetime,
    horizon: int,
) -> tuple[AvailabilityInterval, ...]:
    zone = ZoneInfo(timezone)
    local_start = planning_start.astimezone(zone)
    local_end = (planning_start + timedelta(minutes=horizon)).astimezone(zone)
    current: date = local_start.date() - timedelta(days=1)
    final_date = local_end.date() + timedelta(days=1)
    intervals: list[AvailabilityInterval] = []
    while current <= final_date:
        for segment in weekly_pattern.get(DAY_NAMES[current.weekday()], []):
            start_time = time.fromisoformat(str(segment["start"]))
            end_time = time.fromisoformat(str(segment["end"]))
            start = datetime.combine(current, start_time, tzinfo=zone)
            end = datetime.combine(current, end_time, tzinfo=zone)
            bounded = _bounded_interval(start, end, planning_start, horizon)
            if bounded:
                intervals.append(
                    AvailabilityInterval(
                        start=bounded[0],
                        end=bounded[1],
                        kind=AvailabilityKind(str(segment["kind"])),
                    )
                )
        current += timedelta(days=1)
    normalized = normalize_calendar(intervals)
    for exception in sorted(exceptions, key=lambda item: (item["start_at"], item["id"])):
        bounded = _bounded_interval(
            exception["start_at"], exception["end_at"], planning_start, horizon
        )
        if not bounded:
            continue
        if exception["action"] == "BLOCK":
            normalized = subtract_window(normalized, *bounded)
        else:
            kind = (
                AvailabilityKind.REGULAR
                if exception["action"] == "ADD_REGULAR"
                else AvailabilityKind.OVERTIME
            )
            normalized = normalize_calendar(
                (*normalized, AvailabilityInterval(start=bounded[0], end=bounded[1], kind=kind))
            )
    return normalized


def build_problem_snapshot(
    connection: Connection,
    *,
    factory_id: UUID,
    order_ids: Sequence[UUID],
    planning_start: datetime,
    horizon_minutes: int,
    algorithm: ScheduleAlgorithm,
    objective: Objective,
    solver: SolverSettings,
    problem_id: str,
) -> SchedulingProblem:
    if planning_start.tzinfo is None:
        raise ValueError("planning_start must be timezone-aware.")
    planning_start = planning_start.astimezone(UTC)
    factory = (
        connection.execute(
            text(
                """
            select timezone, regular_labour_multiplier_bp, overtime_labour_multiplier_bp
            from public.factories where id = :factory_id and active
            """
            ),
            {"factory_id": factory_id},
        )
        .mappings()
        .one_or_none()
    )
    if factory is None:
        raise LookupError("Factory not found.")
    calendars = (
        connection.execute(
            text(
                """
            select id, timezone, weekly_pattern
            from public.resource_calendars
            where factory_id = :factory_id and active
            """
            ),
            {"factory_id": factory_id},
        )
        .mappings()
        .all()
    )
    exceptions = (
        connection.execute(
            text(
                """
            select id, calendar_id, action::text, start_at, end_at
            from public.calendar_exceptions where factory_id = :factory_id
            """
            ),
            {"factory_id": factory_id},
        )
        .mappings()
        .all()
    )
    exceptions_by_calendar: dict[UUID, list[Mapping[str, Any]]] = defaultdict(list)
    for item in exceptions:
        exceptions_by_calendar[item["calendar_id"]].append(dict(item))
    availability_by_calendar = {
        item["id"]: expand_calendar(
            item["weekly_pattern"],
            item["timezone"],
            exceptions_by_calendar[item["id"]],
            planning_start,
            horizon_minutes,
        )
        for item in calendars
    }
    machines = (
        connection.execute(
            text(
                """
            select id, machine_code, machine_type, hourly_cost_paise, calendar_id
            from public.machines where factory_id = :factory_id and active
            order by machine_code, id
            """
            ),
            {"factory_id": factory_id},
        )
        .mappings()
        .all()
    )
    workers = (
        connection.execute(
            text(
                """
            select id, worker_code, calendar_id, regular_capacity_minutes_per_day,
                   max_overtime_minutes_per_day, hourly_cost_paise,
                   risk_exposure_limit_per_day
            from public.workers where factory_id = :factory_id and active
            order by worker_code, id
            """
            ),
            {"factory_id": factory_id},
        )
        .mappings()
        .all()
    )
    worker_skills = (
        connection.execute(
            text(
                """
            select ws.worker_id, s.code, ws.level
            from public.worker_skills ws
            join public.skills s on s.id = ws.skill_id and s.factory_id = ws.factory_id
            where ws.factory_id = :factory_id and s.active
              and (ws.certified_until is null or ws.certified_until >= cast(:planning_date as date))
            order by ws.worker_id, s.code
            """
            ),
            {"factory_id": factory_id, "planning_date": planning_start.date()},
        )
        .mappings()
        .all()
    )
    requested_ids = list(order_ids)
    order_rows = (
        connection.execute(
            text(
                """
            select id, order_code, quantity, release_at, material_ready_at, due_at,
                   priority, late_penalty_paise_per_minute
            from public.orders
            where factory_id = :factory_id and id = any(:order_ids) and status = 'RELEASED'
            order by order_code, id
            """
            ),
            {"factory_id": factory_id, "order_ids": requested_ids},
        )
        .mappings()
        .all()
    )
    if len(order_rows) != len(set(requested_ids)):
        raise LookupError("One or more released orders were not found in the authorized factory.")
    operation_rows = (
        connection.execute(
            text(
                """
            select id, order_id, sequence_no, operation_code, ergonomic_risk_score,
                   machine_options_snapshot, skill_requirements_snapshot
            from public.order_operations
            where factory_id = :factory_id and order_id = any(:order_ids)
              and execution_status not in ('COMPLETED','CANCELLED')
            order by order_id, sequence_no, id
            """
            ),
            {"factory_id": factory_id, "order_ids": requested_ids},
        )
        .mappings()
        .all()
    )

    skills_by_worker: dict[UUID, dict[str, int]] = defaultdict(dict)
    for item in worker_skills:
        skills_by_worker[item["worker_id"]][item["code"]] = item["level"]
    operations_by_order: dict[UUID, list[Mapping[str, Any]]] = defaultdict(list)
    for item in operation_rows:
        operations_by_order[item["order_id"]].append(dict(item))
    planning_days = max(1, ceil(horizon_minutes / 1440))
    payload = {
        "schemaVersion": "1.0",
        "metadata": {
            "schemaVersion": "1.0",
            "problemId": problem_id,
            "planningStartUtc": planning_start,
            "timezone": factory["timezone"],
            "horizonMinutes": horizon_minutes,
            "currentMinute": 0,
        },
        "algorithm": algorithm.value,
        "machines": [
            {
                "id": str(item["id"]),
                "code": item["machine_code"],
                "machineType": item["machine_type"],
                "hourlyCostPaise": item["hourly_cost_paise"],
                "availability": availability_by_calendar[item["calendar_id"]],
            }
            for item in machines
        ],
        "workers": [
            {
                "id": str(item["id"]),
                "code": item["worker_code"],
                "skills": skills_by_worker[item["id"]],
                "hourlyCostPaise": item["hourly_cost_paise"],
                "regularCapacityMinutes": item["regular_capacity_minutes_per_day"] * planning_days,
                "maxOvertimeMinutes": item["max_overtime_minutes_per_day"] * planning_days,
                "riskExposureLimit": item["risk_exposure_limit_per_day"] * planning_days,
                "availability": availability_by_calendar[item["calendar_id"]],
            }
            for item in workers
        ],
        "orders": [
            {
                "id": str(order["id"]),
                "code": order["order_code"],
                "quantity": order["quantity"],
                "releaseMinute": max(0, _ceil_offset(order["release_at"], planning_start)),
                "materialReadyMinute": max(
                    0, _ceil_offset(order["material_ready_at"], planning_start)
                ),
                "dueMinute": max(0, _floor_offset(order["due_at"], planning_start)),
                "priority": order["priority"],
                "latePenaltyPaisePerMinute": order["late_penalty_paise_per_minute"],
                "operations": [
                    {
                        "id": str(operation["id"]),
                        "sequenceNo": operation["sequence_no"],
                        "code": operation["operation_code"],
                        "riskScore": operation["ergonomic_risk_score"],
                        "requiredSkills": {
                            requirement["skillCode"]: requirement["minimumLevel"]
                            for requirement in operation["skill_requirements_snapshot"]
                        },
                        "machineOptions": [
                            {
                                "machineId": option["machineId"],
                                "setupMinutes": option["setupMinutes"],
                                "processingMinutes": option["runMinutesPerUnit"]
                                * order["quantity"],
                            }
                            for option in operation["machine_options_snapshot"]
                        ],
                    }
                    for operation in operations_by_order[order["id"]]
                ],
            }
            for order in order_rows
        ],
        "objective": objective.model_dump(mode="json", by_alias=True),
        "solver": solver.model_dump(mode="json", by_alias=True),
        "costs": {
            "regularLabourMultiplierBp": factory["regular_labour_multiplier_bp"],
            "overtimeLabourMultiplierBp": factory["overtime_labour_multiplier_bp"],
        },
    }
    return SchedulingProblem.model_validate(payload)
