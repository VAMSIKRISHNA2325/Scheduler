"""Run and report the persisted MK03 EDD and CP-SAT Tier 5 evidence."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Engine, create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.api.v1.persistence_models import ScheduleCreateRequest, ScheduleExecutionResult
from app.domain.enums import ScheduleAlgorithm, ScheduleStatus
from app.domain.models import Objective, SchedulingProblem, SolverSettings
from app.research.fjsp.human_layer import MK03_ANCHOR, MK03_FACTORY_ID
from app.scheduling.validation import validate_problem
from app.services.schedule_orchestration import get_schedule, run_persisted_schedule
from scripts.verify_mk03 import verify_mk03
from scripts.verify_schema import database_url

ACCEPTED_STATUSES = {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}


def _admin_and_orders(engine: Engine) -> tuple[UUID, tuple[UUID, ...]]:
    with engine.connect() as connection:
        admin_id = connection.execute(
            text(
                """
                select p.id
                from public.profiles p
                join public.factory_members member on member.user_id = p.id
                where member.factory_id = :factory_id and member.role = 'ADMIN'
                  and member.active and p.active
                order by p.id limit 1
                """
            ),
            {"factory_id": MK03_FACTORY_ID},
        ).scalar_one_or_none()
        order_ids = tuple(
            UUID(str(item))
            for item in connection.execute(
                text(
                    """
                    select id from public.orders
                    where factory_id = :factory_id and order_code like 'MK03-%'
                      and status = 'RELEASED'
                    order by order_code
                    """
                ),
                {"factory_id": MK03_FACTORY_ID},
            ).scalars()
        )
    if admin_id is None:
        raise RuntimeError("No active DEMO-JOBSHOP admin exists for Tier 5 audit attribution.")
    if len(order_ids) != 15:
        raise RuntimeError(f"Tier 5 requires all 15 released MK03 orders; found {len(order_ids)}.")
    return UUID(str(admin_id)), order_ids


def _persisted_candidate_count(engine: Engine, run_id: UUID) -> int:
    with engine.connect() as connection:
        snapshot = connection.execute(
            text(
                "select problem_snapshot from public.schedule_runs "
                "where factory_id = :factory_id and id = :run_id"
            ),
            {"factory_id": MK03_FACTORY_ID, "run_id": run_id},
        ).scalar_one()
    problem = SchedulingProblem.model_validate(snapshot)
    return validate_problem(problem).candidate_count


def _evidence(
    engine: Engine,
    result: ScheduleExecutionResult,
    *,
    algorithm: ScheduleAlgorithm,
    elapsed_seconds: float | None,
    reused_existing: bool,
) -> dict[str, Any]:
    if result.solver_status not in ACCEPTED_STATUSES:
        raise RuntimeError(f"{algorithm.value} returned {result.solver_status.value}.")
    metrics = result.run.metrics
    if metrics is None:
        raise RuntimeError(f"{algorithm.value} returned no persisted schedule metrics.")
    candidate_count = _persisted_candidate_count(engine, result.run.id)
    if candidate_count != 1_353:
        raise RuntimeError(
            f"{algorithm.value} persisted snapshot has {candidate_count} candidates, not 1,353."
        )
    return {
        "algorithm": algorithm.value,
        "runId": str(result.run.id),
        "status": result.solver_status.value,
        "reusedExisting": reused_existing,
        "relativeGap": result.run.relative_gap,
        "solverWallSeconds": (
            result.run.solve_time_ms / 1_000 if result.run.solve_time_ms is not None else None
        ),
        "endToEndWallSeconds": (round(elapsed_seconds, 3) if elapsed_seconds is not None else None),
        "candidateCount": candidate_count,
        "makespanMinutes": metrics.makespan_minutes,
        "totalExactOvertimeMinutes": metrics.total_exact_overtime_minutes,
        "workloadRangeBp": metrics.workload_range_bp,
        "totalTardinessMinutes": metrics.total_tardiness_minutes,
        "totalExposureIndex": metrics.total_exposure_index,
        "totalEstimatedCostPaise": metrics.total_estimated_cost_paise,
    }


def _existing_evidence(engine: Engine, algorithm: ScheduleAlgorithm) -> dict[str, Any] | None:
    with engine.connect() as connection:
        run_id = connection.execute(
            text(
                """
                select id from public.schedule_runs
                where factory_id = :factory_id and name = :name
                  and status in ('OPTIMAL', 'FEASIBLE')
                  and problem_snapshot::text like '%MK03-O%'
                order by created_at desc, id desc limit 1
                """
            ),
            {"factory_id": MK03_FACTORY_ID, "name": f"MK03 Tier 5 {algorithm.value}"},
        ).scalar_one_or_none()
    if run_id is None:
        return None
    detail = get_schedule(engine, MK03_FACTORY_ID, UUID(str(run_id)))
    result = ScheduleExecutionResult(
        run=detail,
        reused_idempotency_key=True,
        solver_status=ScheduleStatus(detail.status),
    )
    return _evidence(
        engine,
        result,
        algorithm=algorithm,
        elapsed_seconds=None,
        reused_existing=True,
    )


def _run(
    engine: Engine,
    *,
    algorithm: ScheduleAlgorithm,
    admin_id: UUID,
    order_ids: tuple[UUID, ...],
) -> dict[str, Any]:
    time_limit = 50 if algorithm == ScheduleAlgorithm.CP_SAT else 20
    request = ScheduleCreateRequest(
        name=f"MK03 Tier 5 {algorithm.value}",
        order_ids=order_ids,
        planning_start_utc=MK03_ANCHOR,
        horizon_minutes=1_440,
        algorithm=algorithm,
        objective=Objective(),
        solver=SolverSettings(
            time_limit_seconds=time_limit,
            random_seed=12_345,
            search_workers=2,
        ),
    )
    started = perf_counter()
    result: ScheduleExecutionResult = run_persisted_schedule(
        engine,
        factory_id=MK03_FACTORY_ID,
        user_id=admin_id,
        request_id=uuid4(),
        idempotency_key=f"MK03-TIER5-{algorithm.value}-{uuid4().hex[:12]}",
        request=request,
    )
    elapsed_seconds = perf_counter() - started
    return _evidence(
        engine,
        result,
        algorithm=algorithm,
        elapsed_seconds=elapsed_seconds,
        reused_existing=False,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--edd-only",
        action="store_true",
        help="Persist only the fast EDD evidence run (used for production smoke).",
    )
    parser.add_argument(
        "--reuse-existing",
        action="store_true",
        help="Reuse the latest matching feasible run instead of creating a duplicate.",
    )
    args = parser.parse_args()
    algorithms = (
        (ScheduleAlgorithm.EDD,)
        if args.edd_only
        else (ScheduleAlgorithm.EDD, ScheduleAlgorithm.CP_SAT)
    )
    engine = create_engine(database_url(), pool_pre_ping=False)
    try:
        verify_mk03(engine)
        admin_id, order_ids = _admin_and_orders(engine)
        evidence: list[dict[str, Any]] = []
        for algorithm in algorithms:
            existing = _existing_evidence(engine, algorithm) if args.reuse_existing else None
            evidence.append(
                existing
                or _run(
                    engine,
                    algorithm=algorithm,
                    admin_id=admin_id,
                    order_ids=order_ids,
                )
            )
    finally:
        engine.dispose()
    print(json.dumps({"mk03Tier5": evidence}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
