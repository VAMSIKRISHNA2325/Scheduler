"""Factory-authorized read/commit/compute/commit schedule orchestration."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Connection, Engine, text

from app.api.v1.persistence_models import (
    AuditEntry,
    PersistedOperation,
    ScheduleComparison,
    ScheduleCreateRequest,
    ScheduleExecutionResult,
    ScheduleRunDetail,
    ScheduleRunSummary,
    ScheduleValidationResult,
)
from app.core.errors import AppError
from app.domain.canonical import canonical_json, canonical_sha256
from app.domain.enums import ObjectiveMode, ScheduleAlgorithm, ScheduleStatus
from app.domain.models import ScheduleMetrics, ScheduleResult, SchedulingProblem
from app.scheduling.baselines import schedule_baseline
from app.scheduling.optimization.solver import optimize_schedule
from app.scheduling.result_validation import validate_schedule_result
from app.scheduling.validation import ProblemValidationError, validate_problem
from app.services.problem_snapshot import build_problem_snapshot

ComputeSchedule = Callable[[SchedulingProblem], ScheduleResult]
FINAL_STATUSES = {item.value for item in ScheduleStatus}
ACTIVE_SCHEDULE_STATUSES = {"CREATED", "VALIDATING", "SOLVING"}


def enforce_active_compute_limits(
    connection: Connection,
    *,
    factory_id: UUID,
    user_id: UUID,
    maximum_per_user: int,
    maximum_per_factory: int,
) -> None:
    """Serialize admission in PostgreSQL without holding the lock during compute."""

    connection.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
        {"scope": f"active-compute:{factory_id}"},
    )
    parameters = {"factory_id": factory_id, "user_id": user_id}
    active_user = connection.execute(
        text(
            """
            select
              (select count(*) from public.schedule_runs
               where factory_id = :factory_id and created_by_user_id = :user_id
                 and status in ('CREATED','VALIDATING','SOLVING'))
              +
              (select count(*) from public.simulation_runs
               where factory_id = :factory_id and created_by_user_id = :user_id
                 and status = 'RUNNING')
            """
        ),
        parameters,
    ).scalar_one()
    active_factory = connection.execute(
        text(
            """
            select
              (select count(*) from public.schedule_runs
               where factory_id = :factory_id
                 and status in ('CREATED','VALIDATING','SOLVING'))
              +
              (select count(*) from public.simulation_runs
               where factory_id = :factory_id and status = 'RUNNING')
            """
        ),
        {"factory_id": factory_id},
    ).scalar_one()
    if active_user >= maximum_per_user or active_factory >= maximum_per_factory:
        raise AppError(
            "SOLVE_CONCURRENCY_LIMIT",
            "The active compute limit has been reached. Retry after a run finishes.",
            429,
        )


def _request_hash(request: ScheduleCreateRequest) -> str:
    payload = json.dumps(
        request.model_dump(mode="json", by_alias=True),
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _database_algorithm(algorithm: ScheduleAlgorithm) -> str:
    if algorithm == ScheduleAlgorithm.CP_SAT:
        return "MACHINE_OPTIMIZED"
    return algorithm.value


def _api_algorithm(algorithm: str) -> str:
    """Translate the persistence vocabulary back to the public scheduling contract."""

    return "CP_SAT" if algorithm == "MACHINE_OPTIMIZED" else algorithm


def _database_objective(mode: ObjectiveMode) -> str:
    return {
        ObjectiveMode.DELIVERY_FIRST: "DELIVERY",
        ObjectiveMode.HUMAN_FIRST: "WORKER",
        ObjectiveMode.COST_FIRST: "COST",
    }.get(mode, mode.value)


def _compute(problem: SchedulingProblem) -> ScheduleResult:
    if problem.algorithm in {ScheduleAlgorithm.CP_SAT, ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED}:
        return optimize_schedule(problem)
    return schedule_baseline(problem, problem.algorithm)


def _mean(values: dict[str, int]) -> int:
    return round(sum(values.values()) / len(values)) if values else 0


def _persist_metrics(
    connection: Connection, run_id: UUID, factory_id: UUID, metrics: ScheduleMetrics
) -> None:
    connection.execute(
        text(
            """
            insert into public.schedule_metrics (
                schedule_run_id, factory_id, makespan_minutes, total_tardiness_minutes,
                weighted_tardiness_score, late_penalty_paise, on_time_orders, total_orders,
                on_time_rate_bp, total_setup_minutes, total_processing_minutes,
                machine_utilisation_mean_bp, machine_utilisation_max_bp,
                worker_utilisation_mean_bp, worker_utilisation_max_bp,
                worker_utilisation_range_bp, worker_utilisation_cv_bp,
                scheduled_overtime_minutes, risk_exposure_total, risk_exposure_max_worker,
                risk_exposure_excess, estimated_regular_labour_cost_paise,
                estimated_overtime_cost_paise, estimated_machine_cost_paise,
                estimated_total_cost_paise
            ) values (
                :run_id, :factory_id, :makespan, :tardiness, :weighted_tardiness,
                :delay_cost, :on_time, :orders, :on_time_rate, :setup, :processing,
                :machine_mean, :machine_max, :worker_mean, :worker_max, :worker_range,
                :worker_cv, :overtime, :risk_total, :risk_max, :risk_excess,
                :regular_cost, :overtime_cost, :machine_cost, :total_cost
            )
            """
        ),
        {
            "run_id": run_id,
            "factory_id": factory_id,
            "makespan": metrics.makespan_minutes,
            "tardiness": metrics.total_tardiness_minutes,
            "weighted_tardiness": metrics.weighted_tardiness,
            "delay_cost": metrics.delay_cost_paise,
            "on_time": metrics.on_time_orders,
            "orders": metrics.completed_orders,
            "on_time_rate": metrics.on_time_rate_bp,
            "setup": metrics.total_setup_minutes,
            "processing": metrics.total_processing_minutes,
            "machine_mean": _mean(metrics.machine_utilization_bp),
            "machine_max": max(metrics.machine_utilization_bp.values(), default=0),
            "worker_mean": _mean(metrics.worker_utilization_bp),
            "worker_max": max(metrics.worker_utilization_bp.values(), default=0),
            "worker_range": metrics.workload_range_bp,
            "worker_cv": metrics.workload_cv_bp,
            "overtime": metrics.total_exact_overtime_minutes,
            "risk_total": metrics.total_exposure_index,
            "risk_max": metrics.maximum_worker_exposure_index,
            "risk_excess": metrics.total_exposure_excess,
            "regular_cost": metrics.regular_labour_cost_paise,
            "overtime_cost": metrics.overtime_labour_cost_paise,
            "machine_cost": metrics.machine_cost_paise,
            "total_cost": metrics.total_estimated_cost_paise,
        },
    )


def _metrics_from_row(
    row: dict[str, Any] | None, breakdown: dict[str, Any] | None = None
) -> ScheduleMetrics | None:
    if row is None:
        return None
    details = breakdown or {}
    return ScheduleMetrics(
        makespan_minutes=row["makespan_minutes"],
        total_tardiness_minutes=row["total_tardiness_minutes"],
        weighted_tardiness=row["weighted_tardiness_score"],
        delay_cost_paise=row["late_penalty_paise"],
        on_time_orders=row["on_time_orders"],
        completed_orders=row["total_orders"],
        on_time_rate_bp=row["on_time_rate_bp"],
        total_setup_minutes=row["total_setup_minutes"],
        total_processing_minutes=row["total_processing_minutes"],
        workload_range_bp=row["worker_utilisation_range_bp"],
        workload_cv_bp=row["worker_utilisation_cv_bp"] or 0,
        total_exact_overtime_minutes=row["scheduled_overtime_minutes"],
        total_exposure_index=row["risk_exposure_total"],
        maximum_worker_exposure_index=row["risk_exposure_max_worker"],
        total_exposure_excess=row["risk_exposure_excess"],
        regular_labour_cost_paise=row["estimated_regular_labour_cost_paise"],
        overtime_labour_cost_paise=row["estimated_overtime_cost_paise"],
        machine_cost_paise=row["estimated_machine_cost_paise"],
        total_estimated_cost_paise=row["estimated_total_cost_paise"],
        machine_busy_minutes=details.get("machineBusyMinutes", {}),
        machine_utilization_bp=details.get("machineUtilizationBp", {}),
        order_completion_minutes=details.get("orderCompletionMinutes", {}),
        order_tardiness_minutes=details.get("orderTardinessMinutes", {}),
        worker_busy_minutes=details.get("workerBusyMinutes", {}),
        worker_exact_overtime_minutes=details.get("workerExactOvertimeMinutes", {}),
        worker_exposure_excess=details.get("workerExposureExcess", {}),
        worker_exposure_index=details.get("workerExposureIndex", {}),
        worker_overtime_proxy_minutes=details.get("workerOvertimeProxyMinutes", {}),
        worker_utilization_bp=details.get("workerUtilizationBp", {}),
    )


def _load_detail(connection: Connection, factory_id: UUID, run_id: UUID) -> ScheduleRunDetail:
    run = (
        connection.execute(
            text(
                "select * from public.schedule_runs "
                "where factory_id = :factory_id and id = :run_id and status <> 'ARCHIVED'"
            ),
            {"factory_id": factory_id, "run_id": run_id},
        )
        .mappings()
        .one_or_none()
    )
    if run is None:
        raise AppError("NOT_FOUND", "Schedule run was not found.", 404)
    metric_row = (
        connection.execute(
            text(
                "select * from public.schedule_metrics "
                "where factory_id = :factory_id and schedule_run_id = :run_id"
            ),
            {"factory_id": factory_id, "run_id": run_id},
        )
        .mappings()
        .one_or_none()
    )
    operation_rows = (
        connection.execute(
            text(
                """
            select order_operation_id, order_id, machine_id, worker_id, sequence_no,
                   planned_start_minute, planned_end_minute, setup_minutes,
                   processing_minutes, risk_score, machine_changed, worker_changed,
                   start_shift_minutes, reason_codes, explanation
            from public.scheduled_operations
            where factory_id = :factory_id and schedule_run_id = :run_id
            order by planned_start_minute, order_id, sequence_no, order_operation_id
            """
            ),
            {"factory_id": factory_id, "run_id": run_id},
        )
        .mappings()
        .all()
    )
    return ScheduleRunDetail(
        id=run["id"],
        name=run["name"],
        algorithm=_api_algorithm(str(run["algorithm"])),
        objective_mode=str(run["objective_mode"]),
        status=str(run["status"]),
        planning_start_at=run["planning_start_at"],
        horizon_minutes=run["horizon_minutes"],
        input_hash=run["input_hash"],
        is_published=run["is_published"],
        created_at=run["created_at"],
        completed_at=run["completed_at"],
        metrics=_metrics_from_row(
            dict(metric_row) if metric_row else None,
            run["diagnostics"].get("metricBreakdown")
            if isinstance(run["diagnostics"], dict)
            else None,
        ),
        source_schedule_run_id=run["source_schedule_run_id"],
        parameters=run["parameters"],
        objective_weights=run["objective_weights"],
        solver_status_detail=run["solver_status_detail"],
        objective_value=run["objective_value"],
        best_bound=float(run["best_bound"]) if run["best_bound"] is not None else None,
        relative_gap=float(run["relative_gap"]) if run["relative_gap"] is not None else None,
        solve_time_ms=run["solve_time_ms"],
        random_seed=run["random_seed"],
        search_workers=run["search_workers"],
        warnings=run["warnings"],
        diagnostics=run["diagnostics"],
        operations=[
            PersistedOperation(
                operation_id=item["order_operation_id"],
                order_id=item["order_id"],
                machine_id=item["machine_id"],
                worker_id=item["worker_id"],
                sequence_no=item["sequence_no"],
                start=item["planned_start_minute"],
                end=item["planned_end_minute"],
                setup_minutes=item["setup_minutes"],
                processing_minutes=item["processing_minutes"],
                risk_score=item["risk_score"],
                machine_changed=item["machine_changed"],
                worker_changed=item["worker_changed"],
                start_shift_minutes=item["start_shift_minutes"],
                reason_codes=item["reason_codes"],
                explanation=item["explanation"],
            )
            for item in operation_rows
        ],
    )


def get_schedule(engine: Engine, factory_id: UUID, run_id: UUID) -> ScheduleRunDetail:
    with engine.connect() as connection:
        return _load_detail(connection, factory_id, run_id)


def list_schedules(
    engine: Engine, factory_id: UUID, *, limit: int = 50
) -> list[ScheduleRunSummary]:
    with engine.connect() as connection:
        rows = (
            connection.execute(
                text(
                    """
                select * from public.schedule_runs
                where factory_id = :factory_id and status <> 'ARCHIVED'
                order by created_at desc, id desc limit :limit
                """
                ),
                {"factory_id": factory_id, "limit": limit},
            )
            .mappings()
            .all()
        )
        result: list[ScheduleRunSummary] = []
        for row in rows:
            metric_row = (
                connection.execute(
                    text("select * from public.schedule_metrics where schedule_run_id = :run_id"),
                    {"run_id": row["id"]},
                )
                .mappings()
                .one_or_none()
            )
            result.append(
                ScheduleRunSummary(
                    id=row["id"],
                    name=row["name"],
                    algorithm=_api_algorithm(str(row["algorithm"])),
                    objective_mode=str(row["objective_mode"]),
                    status=str(row["status"]),
                    planning_start_at=row["planning_start_at"],
                    horizon_minutes=row["horizon_minutes"],
                    input_hash=row["input_hash"],
                    is_published=row["is_published"],
                    created_at=row["created_at"],
                    completed_at=row["completed_at"],
                    solve_time_ms=row["solve_time_ms"],
                    source_schedule_run_id=row["source_schedule_run_id"],
                    metrics=_metrics_from_row(dict(metric_row) if metric_row else None),
                )
            )
        return result


def validate_persisted_schedule_request(
    engine: Engine,
    *,
    factory_id: UUID,
    request: ScheduleCreateRequest,
) -> ScheduleValidationResult:
    """Build and validate the canonical DB-backed snapshot without creating a run."""

    preview_id = uuid4()
    try:
        with engine.connect() as connection:
            problem = build_problem_snapshot(
                connection,
                factory_id=factory_id,
                order_ids=request.order_ids,
                planning_start=request.planning_start_utc,
                horizon_minutes=request.horizon_minutes,
                algorithm=request.algorithm,
                objective=request.objective,
                solver=request.solver,
                problem_id=str(preview_id),
            )
        validated = validate_problem(problem)
    except LookupError as exc:
        raise AppError("SCHEDULE_INPUT_NOT_FOUND", str(exc), 422) from exc
    except ProblemValidationError as exc:
        diagnostics = [item.model_dump(mode="json", by_alias=True) for item in exc.issues]
        raise AppError(
            "SCHEDULE_INPUT_INVALID",
            "The selected data cannot produce a valid scheduling problem.",
            422,
            {"diagnostics": diagnostics},
        ) from exc
    return ScheduleValidationResult(
        normalized_request=request,
        operation_count=validated.operation_count,
        candidate_count=validated.candidate_count,
        warnings=[item.model_dump(mode="json", by_alias=True) for item in validated.warnings],
        canonical_preview_hash=canonical_sha256(problem),
    )


def compare_schedules(
    engine: Engine, factory_id: UUID, run_ids: tuple[UUID, ...]
) -> ScheduleComparison:
    details = [get_schedule(engine, factory_id, run_id) for run_id in run_ids]
    reference = details[0]
    metric_deltas: dict[str, dict[str, int | float | None]] = {}
    reference_metrics = reference.metrics.model_dump() if reference.metrics else {}
    for detail in details:
        current = detail.metrics.model_dump() if detail.metrics else {}
        metric_deltas[str(detail.id)] = {
            key: (
                int(current[key]) - int(reference_metrics[key])
                if key in current
                and key in reference_metrics
                and isinstance(current[key], int | float)
                and isinstance(reference_metrics[key], int | float)
                else None
            )
            for key in sorted(set(current) | set(reference_metrics))
            if not isinstance(current.get(key), dict)
        }
    return ScheduleComparison(
        reference_run_id=reference.id,
        runs=details,
        metric_deltas=metric_deltas,
    )


def list_audit_entries(engine: Engine, factory_id: UUID, *, limit: int = 100) -> list[AuditEntry]:
    with engine.connect() as connection:
        rows = (
            connection.execute(
                text(
                    """
                select id, user_id, action, entity_type, entity_id, request_id, summary, created_at
                from public.audit_logs
                where factory_id = :factory_id
                order by created_at desc, id desc limit :limit
                """
                ),
                {"factory_id": factory_id, "limit": min(max(limit, 1), 100)},
            )
            .mappings()
            .all()
        )
    return [AuditEntry.model_validate(dict(row)) for row in rows]


def run_persisted_schedule(
    engine: Engine,
    *,
    factory_id: UUID,
    user_id: UUID,
    request_id: UUID,
    idempotency_key: str,
    request: ScheduleCreateRequest,
    compute: ComputeSchedule | None = None,
    maximum_active_per_user: int = 1,
    maximum_active_per_factory: int = 3,
) -> ScheduleExecutionResult:
    if len(idempotency_key.strip()) < 8:
        raise AppError("IDEMPOTENCY_KEY_REQUIRED", "A valid Idempotency-Key is required.", 400)
    request_hash = _request_hash(request)
    run_id = uuid4()
    reused = False
    problem: SchedulingProblem | None = None
    with engine.begin() as connection:
        existing = (
            connection.execute(
                text(
                    """
                select request_hash, status, result_id
                from public.idempotency_records
                where factory_id = :factory_id and user_id = :user_id
                  and endpoint = 'CREATE_SCHEDULE' and idempotency_key = :key
                for update
                """
                ),
                {"factory_id": factory_id, "user_id": user_id, "key": idempotency_key},
            )
            .mappings()
            .one_or_none()
        )
        if existing is not None:
            if existing["request_hash"] != request_hash:
                raise AppError(
                    "IDEMPOTENCY_KEY_REUSED",
                    "The idempotency key was already used with a different request.",
                    409,
                )
            if existing["status"] == "COMPLETE" and existing["result_id"]:
                run_id = existing["result_id"]
                reused = True
            else:
                raise AppError("SCHEDULE_ALREADY_RUNNING", "This schedule request is active.", 409)
        if not reused:
            enforce_active_compute_limits(
                connection,
                factory_id=factory_id,
                user_id=user_id,
                maximum_per_user=maximum_active_per_user,
                maximum_per_factory=maximum_active_per_factory,
            )
            problem = build_problem_snapshot(
                connection,
                factory_id=factory_id,
                order_ids=request.order_ids,
                planning_start=request.planning_start_utc,
                horizon_minutes=request.horizon_minutes,
                algorithm=request.algorithm,
                objective=request.objective,
                solver=request.solver,
                problem_id=str(run_id),
            )
            connection.execute(
                text(
                    """
                    insert into public.idempotency_records (
                        factory_id, user_id, endpoint, idempotency_key, request_hash
                    ) values (:factory_id, :user_id, 'CREATE_SCHEDULE', :key, :request_hash)
                    """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "key": idempotency_key,
                    "request_hash": request_hash,
                },
            )
            connection.execute(
                text(
                    """
                    insert into public.schedule_runs (
                        id, factory_id, created_by_user_id, name, algorithm, objective_mode,
                        status, planning_start_at, horizon_minutes, schema_version,
                        algorithm_version, objective_version, input_hash, problem_snapshot,
                        parameters, objective_weights, random_seed, search_workers
                    ) values (
                        :id, :factory_id, :user_id, :name,
                        cast(:algorithm as public.schedule_algorithm),
                        cast(:objective_mode as public.objective_mode), 'SOLVING',
                        :planning_start, :horizon, '1.0', :algorithm_version, 'objective-1.0',
                        :input_hash, cast(:snapshot as jsonb), cast(:parameters as jsonb),
                        cast(:weights as jsonb), :seed, :workers
                    )
                    """
                ),
                {
                    "id": run_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "name": request.name,
                    "algorithm": _database_algorithm(request.algorithm),
                    "objective_mode": _database_objective(request.objective.mode),
                    "planning_start": request.planning_start_utc,
                    "horizon": request.horizon_minutes,
                    "algorithm_version": "cp-sat-1.0"
                    if request.algorithm
                    in {ScheduleAlgorithm.CP_SAT, ScheduleAlgorithm.HUMAN_CENTRIC_OPTIMIZED}
                    else "baseline-1.0",
                    "input_hash": canonical_sha256(problem),
                    "snapshot": canonical_json(problem),
                    "parameters": json.dumps(
                        request.model_dump(mode="json", by_alias=True), sort_keys=True
                    ),
                    "weights": json.dumps(
                        request.objective.weights.model_dump(mode="json", by_alias=True),
                        sort_keys=True,
                    ),
                    "seed": request.solver.random_seed,
                    "workers": request.solver.search_workers,
                },
            )
    if reused:
        detail = get_schedule(engine, factory_id, run_id)
        return ScheduleExecutionResult(
            run=detail,
            reused_idempotency_key=True,
            solver_status=ScheduleStatus(detail.status),
        )

    if problem is None:
        raise RuntimeError("Schedule problem snapshot was not initialized.")
    compute_schedule = compute or _compute
    try:
        result = compute_schedule(problem)
        issues = (
            validate_schedule_result(problem, result)
            if result.status
            in {
                ScheduleStatus.OPTIMAL,
                ScheduleStatus.FEASIBLE,
            }
            else ()
        )
        final_status = ScheduleStatus.MODEL_INVALID if issues else result.status
        operation_index = {
            operation.id: (UUID(order.id), operation.sequence_no, operation.risk_score)
            for order in problem.orders
            for operation in order.operations
        }
        with engine.begin() as connection:
            if final_status in {ScheduleStatus.OPTIMAL, ScheduleStatus.FEASIBLE}:
                for assignment in result.assignments:
                    order_id, sequence_no, risk_score = operation_index[assignment.operation_id]
                    connection.execute(
                        text(
                            """
                            insert into public.scheduled_operations (
                                factory_id, schedule_run_id, order_id, order_operation_id,
                                machine_id, worker_id, sequence_no, planned_start_minute,
                                planned_end_minute, setup_minutes, processing_minutes, risk_score
                            ) values (
                                :factory_id, :run_id, :order_id, :operation_id, :machine_id,
                                :worker_id, :sequence_no, :start, :end, :setup, :processing, :risk
                            )
                            """
                        ),
                        {
                            "factory_id": factory_id,
                            "run_id": run_id,
                            "order_id": order_id,
                            "operation_id": UUID(assignment.operation_id),
                            "machine_id": UUID(assignment.machine_id),
                            "worker_id": UUID(assignment.worker_id),
                            "sequence_no": sequence_no,
                            "start": assignment.start,
                            "end": assignment.end,
                            "setup": assignment.setup_minutes,
                            "processing": assignment.processing_minutes,
                            "risk": risk_score,
                        },
                    )
                _persist_metrics(connection, run_id, factory_id, result.metrics)
            diagnostics = {
                "resultDiagnostics": [
                    item.model_dump(mode="json", by_alias=True) for item in result.diagnostics
                ],
                "validationIssues": [
                    {"code": item.code, "message": item.message, "operationId": item.operation_id}
                    for item in issues
                ],
                "objectiveProvenance": result.objective_provenance.model_dump(
                    mode="json", by_alias=True
                )
                if result.objective_provenance
                else None,
                "metricBreakdown": result.metrics.model_dump(mode="json", by_alias=True),
            }
            solver = result.solver
            connection.execute(
                text(
                    """
                    update public.schedule_runs
                    set status = cast(:status as public.schedule_status),
                        solver_service_version = :service_version,
                        ortools_version = :ortools_version,
                        solver_status_detail = :status_detail,
                        objective_value = :objective_value,
                        best_bound = :best_bound,
                        relative_gap = :relative_gap,
                        solve_time_ms = :solve_time_ms,
                        diagnostics = cast(:diagnostics as jsonb),
                        error_code = :error_code,
                        error_message = :error_message,
                        completed_at = statement_timestamp()
                    where id = :run_id and factory_id = :factory_id and status = 'SOLVING'
                    """
                ),
                {
                    "status": final_status.value,
                    "service_version": "0.1.0",
                    "ortools_version": solver.engine_version if solver else None,
                    "status_detail": solver.raw_status if solver else result.status.value,
                    "objective_value": result.objective_provenance.total_weighted_objective
                    if result.objective_provenance
                    else None,
                    "best_bound": solver.best_objective_bound if solver else None,
                    "relative_gap": solver.relative_gap if solver else None,
                    "solve_time_ms": round(solver.wall_time_seconds * 1000) if solver else 0,
                    "diagnostics": json.dumps(diagnostics, sort_keys=True),
                    "error_code": "INTERNAL_RESULT_INVALID" if issues else None,
                    "error_message": "Independent result validation failed." if issues else None,
                    "run_id": run_id,
                    "factory_id": factory_id,
                },
            )
            connection.execute(
                text(
                    """
                    update public.idempotency_records
                    set status = 'COMPLETE', result_type = 'SCHEDULE', result_id = :run_id,
                        response_snapshot = jsonb_build_object('runId', cast(:run_id as text))
                    where factory_id = :factory_id and user_id = :user_id
                      and endpoint = 'CREATE_SCHEDULE' and idempotency_key = :key
                    """
                ),
                {
                    "run_id": run_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "key": idempotency_key,
                },
            )
            connection.execute(
                text(
                    """
                    insert into public.audit_logs (
                        factory_id, user_id, action, entity_type, entity_id, request_id, summary
                    ) values (
                        :factory_id, :user_id, 'SCHEDULE_COMPLETED', 'schedule_run',
                        :run_id, :request_id,
                        jsonb_build_object('status', cast(:status as text))
                    )
                    """
                ),
                {
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "run_id": run_id,
                    "request_id": request_id,
                    "status": final_status.value,
                },
            )
    except Exception:
        with engine.begin() as connection:
            connection.execute(
                text(
                    """
                    update public.schedule_runs
                    set status = 'FAILED', error_code = 'SCHEDULE_EXECUTION_FAILED',
                        error_message = 'The schedule execution failed.',
                        completed_at = statement_timestamp()
                    where id = :run_id and status = 'SOLVING'
                    """
                ),
                {"run_id": run_id},
            )
            connection.execute(
                text(
                    """
                    update public.idempotency_records set status = 'FAILED', result_id = :run_id
                    where factory_id = :factory_id and user_id = :user_id
                      and endpoint = 'CREATE_SCHEDULE' and idempotency_key = :key
                    """
                ),
                {
                    "run_id": run_id,
                    "factory_id": factory_id,
                    "user_id": user_id,
                    "key": idempotency_key,
                },
            )
        raise
    detail = get_schedule(engine, factory_id, run_id)
    return ScheduleExecutionResult(run=detail, solver_status=ScheduleStatus(detail.status))


def publish_schedule(
    engine: Engine,
    *,
    factory_id: UUID,
    run_id: UUID,
    user_id: UUID,
    request_id: UUID,
) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("select public.publish_schedule_run(:factory_id, :run_id)"),
            {"factory_id": factory_id, "run_id": run_id},
        )
        connection.execute(
            text(
                """
                insert into public.audit_logs (
                    factory_id, user_id, action, entity_type, entity_id, request_id, summary
                ) values (:factory_id, :user_id, 'SCHEDULE_PUBLISHED', 'schedule_run',
                          :run_id, :request_id, '{}'::jsonb)
                """
            ),
            {
                "factory_id": factory_id,
                "user_id": user_id,
                "run_id": run_id,
                "request_id": request_id,
            },
        )


def archive_schedule(
    engine: Engine,
    *,
    factory_id: UUID,
    run_id: UUID,
    user_id: UUID,
    request_id: UUID,
) -> None:
    """Remove a completed run from active views without erasing immutable evidence."""

    with engine.begin() as connection:
        run = (
            connection.execute(
                text(
                    """
                    select name, status, is_published
                    from public.schedule_runs
                    where factory_id = :factory_id and id = :run_id
                    for update
                    """
                ),
                {"factory_id": factory_id, "run_id": run_id},
            )
            .mappings()
            .one_or_none()
        )
        if run is None:
            raise AppError("NOT_FOUND", "Schedule run was not found.", 404)

        previous_status = str(run["status"])
        if previous_status == "ARCHIVED":
            return
        if previous_status in ACTIVE_SCHEDULE_STATUSES:
            raise AppError(
                "SCHEDULE_ACTIVE",
                "A schedule cannot be deleted while validation or solving is in progress.",
                409,
            )

        connection.execute(
            text(
                """
                update public.schedule_runs
                set status = 'ARCHIVED', is_published = false
                where factory_id = :factory_id and id = :run_id
                """
            ),
            {"factory_id": factory_id, "run_id": run_id},
        )
        connection.execute(
            text(
                """
                insert into public.audit_logs (
                    factory_id, user_id, action, entity_type, entity_id, request_id, summary
                ) values (
                    :factory_id, :user_id, 'SCHEDULE_ARCHIVED', 'schedule_run',
                    :run_id, :request_id, cast(:summary as jsonb)
                )
                """
            ),
            {
                "factory_id": factory_id,
                "user_id": user_id,
                "run_id": run_id,
                "request_id": request_id,
                "summary": json.dumps(
                    {
                        "name": str(run["name"]),
                        "previousStatus": previous_status,
                        "wasPublished": bool(run["is_published"]),
                    },
                    sort_keys=True,
                ),
            },
        )
